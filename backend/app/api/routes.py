"""REST endpoints: static catalogs, lobby/room listing, and dev tooling.

The WebSocket game endpoint lives in main.py, since it's the app's actual
transport entrypoint rather than a lobby-layer concern.
"""

import asyncio
import base64
from collections import deque
import html
import json
import logging
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.api.connection_manager import (
    PRIVATE_ROOM_MAX_PLAYERS,
    PUBLIC_ROOM_ID,
    RoomMeta,
    manager,
)
from app.api.room_snapshot import extract_saved_heroes, room_max_depth
from app.engine.game.constants import DEFAULT_TURN_TIMER_SECONDS

logger = logging.getLogger(__name__)
router = APIRouter()

_CLIENT_ERROR_DEDUP_WINDOW_SEC = 60.0
_CLIENT_ERROR_GLOBAL_WINDOW_SEC = 60.0
_CLIENT_ERROR_GLOBAL_MAX = 20
_TELEGRAM_MAX_MESSAGE_LEN = 4000

_client_error_seen: dict[tuple[str, str], float] = {}
_client_error_global_timestamps: deque[float] = deque()


def _reset_client_error_rate_limits() -> None:
    _client_error_seen.clear()
    _client_error_global_timestamps.clear()


class FeedbackRequest(BaseModel):
    feedback_type: str  # "good" | "bad" | "general"
    message: str
    contact: Optional[str] = None
    context: Optional[str] = None
    screenshot: Optional[str] = None  # data URL e.g. "data:image/png;base64,..."


@router.post("/api/feedback")
async def send_feedback(body: FeedbackRequest):
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not bot_token or not chat_id:
        raise HTTPException(status_code=503, detail="Telegram bot feedback is not configured on the server")

    message_text = (body.message or "").strip()
    if not message_text:
        raise HTTPException(status_code=400, detail="Message content cannot be empty")

    emoji = "💬"
    if body.feedback_type == "good":
        emoji = "🟢"
    elif body.feedback_type == "bad":
        emoji = "🔴"

    caption_lines = [
        f"<b>Feedback Submission</b> {emoji}",
        f"<b>Type:</b> {body.feedback_type.capitalize()}",
    ]
    if body.contact:
        caption_lines.append(f"<b>Contact:</b> {body.contact.strip()}")
    if body.context:
        caption_lines.append(f"<b>Context:</b> {body.context.strip()}")

    caption_lines.append("\n<b>Message:</b>")
    caption_lines.append(message_text)

    caption = "\n".join(caption_lines)

    # If screenshot is attached and valid
    screenshot_str = body.screenshot or ""
    if screenshot_str.startswith("data:image/") and ";base64," in screenshot_str:
        try:
            _, encoded = screenshot_str.split(";base64,", 1)
            img_bytes = base64.b64decode(encoded)

            boundary = "----WebKitFormBoundary7MA4YWxkTrZu0gW"
            body_parts = []

            # chat_id field
            body_parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat_id}\r\n".encode("utf-8"))

            # caption field
            body_parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\n{caption}\r\n".encode("utf-8"))

            # parse_mode field
            body_parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"parse_mode\"\r\n\r\nHTML\r\n".encode("utf-8"))

            # photo field
            body_parts.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"screenshot.png\"\r\nContent-Type: image/png\r\n\r\n".encode("utf-8")
                + img_bytes
                + b"\r\n"
            )

            body_parts.append(f"--{boundary}--\r\n".encode("utf-8"))
            payload = b"".join(body_parts)

            url = f"https://api.telegram.org/bot{bot_token}/sendPhoto"
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status == 200:
                    return {"success": True}
        except urllib.error.HTTPError as http_err:
            error_body = http_err.read().decode('utf-8', errors='ignore')
            raise HTTPException(status_code=502, detail=f"Telegram API HTTP error {http_err.code}: {error_body}")
        except Exception as e:
            # Fall back to text sendMessage if photo upload fails
            pass

    # Send text message
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload_dict = {
        "chat_id": chat_id,
        "text": caption,
        "parse_mode": "HTML",
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload_dict).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status == 200:
                return {"success": True}
            raise HTTPException(status_code=502, detail="Telegram API error")
    except urllib.error.HTTPError as http_err:
        error_body = http_err.read().decode('utf-8', errors='ignore')
        raise HTTPException(status_code=502, detail=f"Telegram API HTTP error {http_err.code}: {error_body}")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to send telegram message: {str(e)}")


class ClientErrorRequest(BaseModel):
    source: str = "unknown"
    message: str
    stack: Optional[str] = None
    component_stack: Optional[str] = None
    url: Optional[str] = None
    user_agent: Optional[str] = None
    version: Optional[str] = None
    context: Optional[str] = None


def _escape_fit(text: str, max_len: int) -> str:
    if max_len <= 0:
        return ""
    escaped = html.escape(text)
    if len(escaped) <= max_len:
        return escaped
    suffix = "..."
    if max_len <= len(suffix):
        return suffix[:max_len]
    lo, hi = 0, min(len(text), max_len)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if len(html.escape(text[:mid])) + len(suffix) <= max_len:
            lo = mid
        else:
            hi = mid - 1
    return html.escape(text[:lo]) + suffix


def _format_client_error_message(
    body: ClientErrorRequest,
    source: str,
    message_text: str,
    max_len: int = _TELEGRAM_MAX_MESSAGE_LEN,
) -> str:
    lines = [
        "<b>Client Error</b> 🚨",
        f"<b>Source:</b> {_escape_fit(source, 100)}",
    ]
    if body.version and body.version.strip():
        lines.append(f"<b>Version:</b> {_escape_fit(body.version.strip(), 64)}")
    if body.url and body.url.strip():
        lines.append(f"<b>URL:</b> {_escape_fit(body.url.strip(), 300)}")
    if body.context and body.context.strip():
        lines.append(f"<b>Context:</b> {_escape_fit(body.context.strip(), 300)}")
    if body.user_agent and body.user_agent.strip():
        lines.append(f"<b>User-Agent:</b> {_escape_fit(body.user_agent.strip(), 300)}")

    result = "\n".join(lines)

    msg_prefix = "\n\n<b>Message:</b>\n<pre>"
    pre_suffix = "</pre>"
    msg_available = max_len - len(result) - len(msg_prefix) - len(pre_suffix)
    if msg_available > 0:
        msg_budget = min(1000, msg_available)
        result += f"{msg_prefix}{_escape_fit(message_text, msg_budget)}{pre_suffix}"

    stack_text = (body.stack or "").strip()
    comp_stack_text = (body.component_stack or "").strip()

    sections: list[tuple[str, str]] = []
    if stack_text:
        sections.append(("\n\n<b>Stack:</b>\n<pre>", stack_text))
    if comp_stack_text:
        sections.append(("\n\n<b>Component Stack:</b>\n<pre>", comp_stack_text))

    if len(sections) == 2:
        remaining = max_len - len(result)
        stack_prefix, s_text = sections[0]
        comp_prefix, c_text = sections[1]
        overhead = len(stack_prefix) + len(pre_suffix) + len(comp_prefix) + len(pre_suffix)
        content_budget = remaining - overhead
        if content_budget > 0:
            s_escaped_len = len(html.escape(s_text))
            c_escaped_len = len(html.escape(c_text))
            if s_escaped_len + c_escaped_len <= content_budget:
                s_budget = s_escaped_len
                c_budget = c_escaped_len
            else:
                s_share = int(content_budget * 0.65)
                c_share = content_budget - s_share
                if s_escaped_len < s_share:
                    s_budget = s_escaped_len
                    c_budget = content_budget - s_budget
                elif c_escaped_len < c_share:
                    c_budget = c_escaped_len
                    s_budget = content_budget - c_budget
                else:
                    s_budget = s_share
                    c_budget = c_share
            if s_budget > 0:
                result += f"{stack_prefix}{_escape_fit(s_text, s_budget)}{pre_suffix}"
            if c_budget > 0:
                result += f"{comp_prefix}{_escape_fit(c_text, c_budget)}{pre_suffix}"
    elif len(sections) == 1:
        sec_prefix, sec_text = sections[0]
        sec_available = max_len - len(result) - len(sec_prefix) - len(pre_suffix)
        if sec_available > 0:
            result += f"{sec_prefix}{_escape_fit(sec_text, sec_available)}{pre_suffix}"

    return result


def _send_telegram_text(bot_token: str, chat_id: str, text: str) -> None:
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload_dict = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload_dict).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        if resp.status != 200:
            raise HTTPException(status_code=502, detail="Telegram API error")


@router.post("/api/client-error")
async def report_client_error(body: ClientErrorRequest):
    message_text = (body.message or "").strip()
    if not message_text:
        raise HTTPException(status_code=400, detail="Message content cannot be empty")

    source = (body.source or "unknown").strip() or "unknown"
    logger.error(
        "Client error [%s] %s (version=%s, url=%s, context=%s)",
        source,
        message_text,
        body.version,
        body.url,
        body.context,
    )

    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if not bot_token or not chat_id:
        return {"success": False, "detail": "Telegram bot is not configured on the server"}

    now = time.monotonic()
    expired_sigs = [
        sig for sig, ts in _client_error_seen.items()
        if now - ts >= _CLIENT_ERROR_DEDUP_WINDOW_SEC
    ]
    for sig in expired_sigs:
        del _client_error_seen[sig]
    while (
        _client_error_global_timestamps
        and now - _client_error_global_timestamps[0] >= _CLIENT_ERROR_GLOBAL_WINDOW_SEC
    ):
        _client_error_global_timestamps.popleft()

    signature = (source, message_text[:120])
    if signature in _client_error_seen or len(_client_error_global_timestamps) >= _CLIENT_ERROR_GLOBAL_MAX:
        return {"success": True, "deduplicated": True}

    _client_error_seen[signature] = now
    _client_error_global_timestamps.append(now)

    text = _format_client_error_message(body, source, message_text)
    try:
        await asyncio.to_thread(_send_telegram_text, bot_token, chat_id, text)
        return {"success": True}
    except urllib.error.HTTPError as http_err:
        error_body = http_err.read().decode("utf-8", errors="ignore")
        logger.warning("Failed to send client error to Telegram (HTTP %s): %s", http_err.code, error_body)
        raise HTTPException(status_code=502, detail=f"Telegram API HTTP error {http_err.code}: {error_body}")
    except HTTPException as http_exc:
        logger.warning("Failed to send client error to Telegram: %s", http_exc.detail)
        raise
    except Exception as e:
        logger.warning("Failed to send client error to Telegram: %s", e)
        raise HTTPException(status_code=502, detail=f"Failed to send telegram message: {str(e)}")


@router.get("/")
async def root():
    return {"message": "Online Pixel Dungeon Server is running"}


@router.get("/api/leaderboard")
async def get_leaderboard(
    period: Literal["all", "week"] = "all",
    difficulty: Literal["all", "easy", "normal", "hard"] = "all",
    limit: int = Query(50, ge=1, le=100),
):
    from app.api.leaderboard import get_leaderboard_store

    store = get_leaderboard_store()
    entries = await store.query(period=period, difficulty=difficulty, limit=limit)
    return {
        "period": period,
        "difficulty": difficulty,
        "entries": [e.model_dump() for e in entries],
    }


@router.get("/api/items/catalog")
async def get_items_catalog():
    from app.engine.entities.items.catalog import get_item_catalog

    return get_item_catalog()


def _talent_entry(tid: str) -> dict:
    from app.engine.entities.subclasses import TALENT_DESCRIPTIONS, TALENT_TITLES
    from app.engine.entities.talent_data.common import HEROIC_ENERGY_RAT_TITLE
    from app.engine.entities.talent_data.tree import (
        SUBCLASS_OF, TALENT_OWNER, TALENT_TIER, max_points,
    )
    from app.engine.entities.talent_enum import Talent

    entry = {
        "id": tid,
        "name": TALENT_TITLES.get(tid, tid),
        "description": TALENT_DESCRIPTIONS.get(tid, ""),
        "max_pts": max_points(tid),
        "tier": TALENT_TIER[tid],
        "owner": TALENT_OWNER[tid],
        "subclass": SUBCLASS_OF.get(tid),
    }
    if tid == Talent.HEROIC_ENERGY:
        entry["rat_title"] = HEROIC_ENERGY_RAT_TITLE
    return entry


@router.get("/api/talents")
async def get_talent_catalog():
    from app.engine.entities.talent_data.tree import SPD_ORDER, TIER_THRESHOLDS

    return {
        "talents": {tid: _talent_entry(tid) for tid in SPD_ORDER},
        "tier_unlock_levels": {t: TIER_THRESHOLDS[t] for t in (1, 2, 3, 4)},
    }


@router.get("/api/talents/{class_type}")
async def get_talents(class_type: str):
    from app.engine.entities.talent_data.tree import (
        ARMOR_ABILITY_TALENTS, CLASS_ABILITIES, CLASS_SUBCLASSES, CLASS_TALENTS,
        SUBCLASS_TALENTS, TIER_MAX_POINTS, TIER_THRESHOLDS, base_class,
    )
    from app.engine.entities.talent_enum import ArmorAbilityType

    base = base_class(class_type)
    if base not in CLASS_TALENTS:
        return {"error": f"Unknown class: {class_type}"}, 404

    abilities = (*CLASS_ABILITIES[base], ArmorAbilityType.RATMOGRIFY)
    tier_ids = [list(CLASS_TALENTS[base][0]), list(CLASS_TALENTS[base][1]), list(CLASS_TALENTS[base][2]), []]
    for sub in CLASS_SUBCLASSES[base]:
        tier_ids[2].extend(SUBCLASS_TALENTS[sub])
    ability_of: dict = {}
    for ability in abilities:
        for tid in ARMOR_ABILITY_TALENTS[ability]:
            if tid not in ability_of:
                tier_ids[3].append(tid)
                ability_of[tid] = ability
    ability_of.pop("heroic_energy", None)

    tiers = {}
    for t, ids in enumerate(tier_ids, start=1):
        tiers[str(t)] = {
            "unlock_level": TIER_THRESHOLDS[t],
            "max_total_points": TIER_MAX_POINTS[t],
            "talents": [{**_talent_entry(tid), "ability": ability_of.get(tid)} for tid in ids],
        }

    return {
        "class": class_type,
        "subclasses": list(CLASS_SUBCLASSES[base]),
        "armor_abilities": list(CLASS_ABILITIES[base]),
        "tiers": tiers,
        "ability_tier4": {a: list(ARMOR_ABILITY_TALENTS[a]) for a in abilities},
    }


@router.get("/api/rooms")
async def list_rooms():
    manager.sweep_expired_rooms()

    def _count(room_id: str) -> int:
        return len(manager.active_connections.get(room_id, {}))

    def _group_entry(room: RoomMeta) -> dict:
        game = manager.game_instances.get(room.room_id)
        if game is not None:
            max_depth = max(room.max_depth, room_max_depth(game))
            saved_hero_count = len(extract_saved_heroes(game)) if room.is_saved else 0
        else:
            max_depth = room.max_depth
            saved_hero_count = len(room.saved_heroes) if room.is_saved else 0
        return {
            "room_id": room.room_id,
            "name": room.name,
            "player_count": _count(room.room_id),
            "max_players": room.max_players,
            "has_password": room.has_password,
            "allow_dungeon": getattr(room, "allow_dungeon_faction", True),
            "game_mode": room.game_mode,
            "is_saved": room.is_saved,
            "max_depth": max_depth,
            "saved_hero_count": saved_hero_count,
            "expires_at": room.expires_at,
        }

    public_count = _count(PUBLIC_ROOM_ID)
    groups = [
        _group_entry(room)
        for room in manager.rooms.values()
        if not room.is_public
    ]
    total_players = public_count + sum(g["player_count"] for g in groups)
    return {
        "total_players": total_players,
        "public": {"room_id": PUBLIC_ROOM_ID, "player_count": public_count, "allow_dungeon": True},
        "groups": groups,
    }


class SavedHeroesRequest(BaseModel):
    password: Optional[str] = None
    session_id: Optional[str] = None


@router.post("/api/rooms/{room_id}/saved-heroes")
async def get_saved_heroes(room_id: str, body: Optional[SavedHeroesRequest] = None):
    password = (body.password or "") if body else ""
    session_id = (body.session_id or "") if body else ""
    error, heroes = manager.get_saved_heroes_for_room(
        room_id, password=password, session_id=session_id
    )
    if error == "room not found":
        raise HTTPException(status_code=404, detail="room not found")
    if error == "wrong password":
        raise HTTPException(status_code=403, detail="wrong password")
    return {"room_id": room_id, "heroes": heroes}


class CreateRoomRequest(BaseModel):
    name: str
    password: Optional[str] = None
    allow_dungeon: bool = True
    game_mode: Literal["realtime", "turnbased"] = "realtime"
    turn_timer_seconds: Optional[float] = None
    difficulty: Literal["easy", "normal", "hard"] = "normal"
    stronger_bosses: bool = False


@router.post("/api/rooms")
async def create_room(body: CreateRoomRequest):
    name = (body.name or "").strip()
    if not name:
        return {"error": "name required"}
    room_id, resolved_name = manager._unique_room(name)
    password = body.password if (body.password and body.password.strip()) else None
    manager.rooms[room_id] = RoomMeta(
        room_id, resolved_name, is_public=False,
        password=password,
        max_players=PRIVATE_ROOM_MAX_PLAYERS,
        allow_dungeon_faction=body.allow_dungeon,
        game_mode=body.game_mode,
        turn_timer_seconds=body.turn_timer_seconds or DEFAULT_TURN_TIMER_SECONDS,
        difficulty=body.difficulty,
        challenges="stronger_bosses" if body.stronger_bosses else "",
    )
    return {"room_id": room_id, "name": resolved_name, "allow_dungeon": body.allow_dungeon, "game_mode": body.game_mode}


@router.post("/dev/xp/{game_id}/{player_id}/{amount}")
async def dev_grant_xp(game_id: str, player_id: str, amount: int):
    game = manager.game_instances.get(game_id)
    if not game:
        return {"error": "game not found"}
    player = game.players.get(player_id)
    if not player:
        return {"error": "player not found"}
    leveled = player.earn_exp(amount)
    if leveled:
        game.on_talent_level_up(player)
    # Debug: check serialized state
    state = game.get_state(player_id)
    serialized_player = next((p for p in state.get("players", []) if p.get("id") == player_id), None)
    return {
        "leveled": leveled,
        "level": player.level,
        "xp": player.experience,
        "talent_points": player.subclass_info.talent_points,
        "serialized_level": serialized_player.get("level") if serialized_player else None,
        "serialized_talents": serialized_player.get("subclass_info", {}).get("talent_info", {}).get("talents") if serialized_player else None,
        "serialized_talent_points": serialized_player.get("subclass_info", {}).get("talent_points") if serialized_player else None,
    }
