import type { Ref } from '../net/types';
import type { GameMode } from '../types/contract';

/** The shape `resolveTapAction` returns, narrowed to what a tap can send. */
export interface TapAction {
  type: string;
  direction?: string;
  x?: number;
  y?: number;
  npc_id?: string;
  ally_id?: string;
  mineTarget?: { x: number; y: number };
}

/**
 * Whether the room runs on the turn scheduler rather than the 40Hz loop.
 */
export function isTurnRoom(gameModeRef?: Ref<GameMode> | null): boolean {
  return gameModeRef?.current === 'turnbased';
}

/**
 * Sends one canvas tap in a turn-based room, where one tap is one turn.
 *
 * A turn room reads no continuous input, so the paced, seq-acked movement
 * plumbing a real-time tap relies on is dropped by its dispatcher: an adjacent
 * tap has to go out as a plain `MOVE`, and it is the server's bump into the
 * occupied tile that resolves as the attack. `WAIT` and `NPC_INTERACT` are
 * single messages a turn room understands, so they pass through unchanged.
 *
 * A far tap sends the tapped cell as `TAP_CELL`; the server plans the walk (or
 * the NPC / attack / alchemy interaction) and takes it one turn at a time.
 */
export function sendTurnRoomTap(socket: WebSocket, action: TapAction): void {
  if (action.type === 'MOVE' && action.direction) {
    socket.send(JSON.stringify({ type: 'MOVE', direction: action.direction }));
    return;
  }
  if (action.type === 'TAP_CELL' && action.x !== undefined && action.y !== undefined) {
    socket.send(JSON.stringify({ type: 'TAP_CELL', x: action.x, y: action.y }));
    return;
  }
  if (action.type === 'WAIT' || action.type === 'NPC_INTERACT' || action.type === 'ALLY_INTERACT') {
    socket.send(JSON.stringify(action));
  }
}
