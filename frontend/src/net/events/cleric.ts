import { addGameLog } from '../../ui/gameLogHelpers';
import type { GameEvent } from '../../types/contract';
import type { GameEventContext, IGameEventHandler } from './IGameEventHandler';

export function createClericEventHandlers(): IGameEventHandler[] {
  return [
    {
      eventType: 'TRINITY_USE',
      handle(event: Extract<GameEvent, { type: 'TRINITY_USE' }>, ctx: GameEventContext) {
        if (event.data.player === ctx.myPlayerId) ctx.ui.trinityUse(event.data);
        return true;
      },
    },
    {
      eventType: 'TRINITY_SELECT',
      handle(event: Extract<GameEvent, { type: 'TRINITY_SELECT' }>, ctx: GameEventContext) {
        if (event.data.player === ctx.myPlayerId) ctx.ui.trinitySelect(event.data);
        return true;
      },
    },
    {
      eventType: 'TRINITY_FORM',
      handle(event: Extract<GameEvent, { type: 'TRINITY_FORM' }>, ctx: GameEventContext) {
        if (event.data.player === ctx.myPlayerId) addGameLog(`${event.data.form}: ${event.data.name}`, 'positive');
        return true;
      },
    },
  ];
}
