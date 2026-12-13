import type { StateUpdateMessage } from '../../types/contract';
import type { RenderMob } from '../types';
import type { IStateSynchronizer, StateSyncContext } from './IStateSynchronizer';
import { INVIS_ALPHA, MOVE_DURATION } from '../../constants';
import { applyInvisFade, glideDuration } from './syncUtils';

export class MobsSynchronizer implements IStateSynchronizer {
  public sync(data: StateUpdateMessage, ctx: StateSyncContext): void {
    const mobsState = ctx.entities.getMobs();

    if (data.events) {
      data.events.forEach(ev => {
        if (ev.type !== 'DEATH') return;
        const id = ev.data.target;
        const mob = mobsState[id];
        if (mob) {
          ctx.entities.recordDyingMob(id, mob);
        }
      });
    }

    const currentServerMobIds = new Set((data.mobs || []).map(m => m.id));
    Object.keys(mobsState).forEach(id => {
      if (!currentServerMobIds.has(id)) delete mobsState[id];
    });

    (data.mobs || []).forEach(m => {
      if (!mobsState[m.id]) {
        mobsState[m.id] = {
          ...m,
          renderPos: { x: m.pos.x, y: m.pos.y },
          animStartPos: { x: m.pos.x, y: m.pos.y },
          animStartTime: null,
          facing: 'RIGHT',
          fadeAlpha: (m.invisible || 0) > 0 ? INVIS_ALPHA : 1,
          fadeStartTime: null,
        } as RenderMob;
      } else {
        const existing = mobsState[m.id];
        const moved = !existing.targetPos
          || existing.targetPos.x !== m.pos.x || existing.targetPos.y !== m.pos.y;
        if (moved) {
          const currentTarget = existing.targetPos || existing.renderPos;
          if (m.pos.x > currentTarget.x) existing.facing = 'RIGHT';
          else if (m.pos.x < currentTarget.x) existing.facing = 'LEFT';
          existing.animStartPos = { x: existing.renderPos.x, y: existing.renderPos.y };
          existing.animStartTime = performance.now();
          existing.targetPos = m.pos;
          const isTurnMode = ctx.turnState.getGameMode() === 'turnbased' || data.turn?.game_mode === 'turnbased';
          const stepDur = isTurnMode ? MOVE_DURATION * 0.5 : MOVE_DURATION;
          existing.moveDuration = glideDuration(existing.renderPos.x, existing.renderPos.y, m.pos.x, m.pos.y, stepDur);
        }
        existing.hp = m.hp;
        existing.max_hp = m.max_hp;
        existing.shields = m.shields;
        existing.buffs = m.buffs;
        existing.effects = m.effects;
        existing.ai_state = m.ai_state;
        existing.faction = m.faction;
        if ('activated' in m) (existing as RenderMob & { activated?: boolean }).activated = (m as { activated?: boolean }).activated;
        if ('supercharged' in m) (existing as RenderMob & { supercharged?: boolean }).supercharged = (m as { supercharged?: boolean }).supercharged;
        if ('pylons_activated' in m) (existing as RenderMob & { pylons_activated?: number }).pylons_activated = (m as { pylons_activated?: number }).pylons_activated;
        if ('fight_started' in m) (existing as RenderMob & { fight_started?: boolean }).fight_started = (m as { fight_started?: boolean }).fight_started;
        if ('pending_summons' in m) (existing as RenderMob & { pending_summons?: unknown }).pending_summons = (m as { pending_summons?: unknown }).pending_summons;
        if ('color_variant' in m) (existing as RenderMob & { color_variant?: number }).color_variant = (m as { color_variant?: number }).color_variant;
        if ('recovering' in m) (existing as RenderMob & { recovering?: boolean }).recovering = (m as { recovering?: boolean }).recovering;
        if ('rock_armor' in m) (existing as RenderMob & { rock_armor?: number }).rock_armor = (m as { rock_armor?: number }).rock_armor;
        applyInvisFade(existing, m.invisible || 0);
      }
    });
  }
}
