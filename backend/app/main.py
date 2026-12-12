import asyncio, hmac, logging, time, os, sys
from typing import Optional

from pathlib import Path
from dotenv import load_dotenv

root_dir = Path(__file__).resolve().parent.parent.parent
backend_dir = Path(__file__).resolve().parent.parent
load_dotenv(root_dir / ".env")
load_dotenv(backend_dir / ".env")

sys.path.insert(0, str(backend_dir))

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.api.connection_manager import RoomUnavailableError, manager
from app.api.leaderboard import flush_leaderboard_writes
from app.api.room_store import flush_room_saves
from app.api.routes import router
from app.engine.game.constants import (
    ALLOWED_WS_ORIGINS,
    GAME_LOOP_HZ,
    ROOM_CLEANUP_SWEEP_INTERVAL_SECONDS,
    TARGET_TICK_INTERVAL,
)

logger = logging.getLogger(__name__)

app = FastAPI(title="Online Pixel Dungeon API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


def _is_admin(admin_secret: str) -> bool:
    expected = os.environ.get("ADMIN_SECRET", "")
    return bool(expected and admin_secret and hmac.compare_digest(admin_secret.encode(), expected.encode()))


def _join_params_valid(websocket: WebSocket, session: Optional[str], name: Optional[str]) -> bool:
    origin = (websocket.headers.get("origin") or "").rstrip("/")
    return origin in ALLOWED_WS_ORIGINS and bool(session and session.strip()) and bool(name and name.strip())


@app.websocket("/ws/game/{game_id}")
async def game_websocket(websocket: WebSocket, game_id: str, class_type: str = "warrior", name: Optional[str] = None, admin_secret: str = "", session: Optional[str] = None, seed: str = "", room_password: str = "", faction: str = "player", claim_player_id: str = ""):
    if not _join_params_valid(websocket, session, name):
        await websocket.accept()
        await websocket.close(code=4002, reason="connection refused")
        return

    session_id = session.strip()

    rejection = manager.check_room_join(game_id, session_id, room_password, faction=faction)
    if rejection is not None:
        await websocket.accept()
        close_code = 4001 if rejection == "wrong password" else (4003 if rejection == "dungeon faction disabled" else 4002)
        await websocket.close(code=close_code, reason=rejection)
        return

    try:
        player_id, is_new = await manager.connect(
            game_id,
            websocket,
            session_id,
            seed=seed,
            claim_player_id=claim_player_id,
            require_room=True,
        )
    except RoomUnavailableError as exc:
        await websocket.close(code=4002, reason=str(exc) or "room not found")
        return

    game = manager.game_instances[game_id]
    if is_new:
        is_admin = _is_admin(admin_secret)
        player_name = "admin" if is_admin else name.strip()[:20]
        game.add_player(player_id, player_name, class_type, is_admin=is_admin, faction=faction)
        if faction == "dungeon":
            game.add_event("MESSAGE", {"text": f"{player_name} joined the Dungeon faction."})
        else:
            game.add_event("MESSAGE", {"text": f"{player_name} joined the game."})
    await manager.send_player_init(game_id, websocket, player_id, is_new=is_new)

    try:
        await manager.listen_events(game_id, websocket, player_id)
    except WebSocketDisconnect:
        if player_id in game.players:
            game.add_event(
                "MESSAGE",
                {"text": f"{game.players[player_id].name} left the game."},
                source_player_id=player_id,
            )
        manager.disconnect(game_id, websocket)


async def global_game_loop():
    while True:
        start_time = time.monotonic()
        for game_id in list(manager.game_instances.keys()):
            try:
                manager.reap_expired_players(game_id)
                await manager.broadcast_state(game_id)
                manager.maybe_autosave_room(game_id)
                hibernated = manager.maybe_hibernate_room(game_id)
                if not hibernated:
                    manager.cleanup_if_empty(game_id)
            except Exception:
                # One game's bug must never freeze broadcast_state for every
                # connected player. Log and continue ticking other games.
                logger.exception("global_game_loop: error ticking game_id=%s", game_id)
        if time.monotonic() - manager._last_sweep_at >= ROOM_CLEANUP_SWEEP_INTERVAL_SECONDS:
            try:
                manager.sweep_expired_rooms()
            except Exception:
                logger.exception("global_game_loop: error sweeping expired rooms")
        elapsed = time.monotonic() - start_time
        sleep_dur = max(0.001, TARGET_TICK_INTERVAL - elapsed)
        await asyncio.sleep(sleep_dur)

@app.on_event("startup")
async def startup_event():
    await manager.load_saved_rooms()
    asyncio.create_task(global_game_loop())


@app.on_event("shutdown")
async def shutdown_event():
    await manager.save_all_eligible_rooms()
    await flush_room_saves()
    await flush_leaderboard_writes()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
