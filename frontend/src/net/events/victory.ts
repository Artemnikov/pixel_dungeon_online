import { addGameLog } from '../../ui/gameLogHelpers';
import i18n from '../../i18n';
import type { GameEvent } from '../../types/contract';
import type { GameEventContext, IGameEventHandler } from './IGameEventHandler';

export function createVictoryEventHandlers(): IGameEventHandler[] {
  return [
    {
      eventType: 'VICTORY',
      handle(event: Extract<GameEvent, { type: 'VICTORY' }>, ctx: GameEventContext) {
        if (event.data.target === ctx.myPlayerId) ctx.ui.runVictory(event.data);
        return true;
      },
    },
    {
      eventType: 'RUN_ENDED',
      handle(event: Extract<GameEvent, { type: 'RUN_ENDED' }>, ctx: GameEventContext) {
        if (event.data.target === ctx.myPlayerId) {
          addGameLog(i18n.t('game.runEndedBy', { name: event.data.holder_name }), 'warning');
          ctx.ui.runEnded(event.data);
        }
        return true;
      },
    },
    {
      eventType: 'AMULET_SCENE',
      handle(event: Extract<GameEvent, { type: 'AMULET_SCENE' }>, ctx: GameEventContext) {
        ctx.ui.amuletScene(event.data);
        return true;
      },
    },
    {
      eventType: 'ASCEND_PROMPT',
      handle(_event: Extract<GameEvent, { type: 'ASCEND_PROMPT' }>, ctx: GameEventContext) {
        ctx.ui.ascendPrompt();
        return true;
      },
    },
    {
      eventType: 'BADGE_UNLOCKED',
      handle(event: Extract<GameEvent, { type: 'BADGE_UNLOCKED' }>, ctx: GameEventContext) {
        ctx.ui.badgeUnlocked(event.data);
        return true;
      },
    },
  ];
}
