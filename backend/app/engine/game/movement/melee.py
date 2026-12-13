# Copyright (C) 2026 ArtemNikov
#
"""Melee combat for GameInstance (part of MovementCombatMixin).

Bump-into-occupied-cell resolution (sheep/NPC/ally bumps, revive, parry,
melee attack roll) plus shared post-kill handling.
"""

import random
import time

from app.engine.entities.base import Faction, Position
from app.engine.entities.blacksmith_quest import CrystalSpire, GnollGeomancer
from app.engine.entities.buffs import get_buff
from app.engine.entities.items.consumables import Gold
from app.engine.entities.items.potions import RevivingPotion
from app.engine.entities.mobs import DM300, Goo, Shopkeeper
from app.engine.entities.player import Mob as MobEntity, Player, hurt_warning_sound
from app.engine.entities.quest_bosses import Ghost
from app.engine.entities.rings import furor_multiplier
from app.engine.game.ai_goo import _goo_add_locked_floor_time
from app.engine.game.ai_mining import _maybe_flush_geomancer_dash
from app.engine.game.ally_warp import interact_reach
from app.engine.game.ai_spd_common import mob_attack_cooldown
from app.engine.game.ai_pylon import _activate_pylon
from app.engine.systems.combat import resolve_melee_attack
from app.engine.systems.loot import roll_drops


def is_npc_target(target) -> bool:
    """A mob the hero talks to on bump (SPD `Mob.heroShouldInteract` for NPCs)."""
    return isinstance(target, (Shopkeeper, Ghost)) or getattr(target, "type", "") == "npc"


def is_ally_bump(entity, target) -> bool:
    """A bump into a friendly mob swaps places or interacts instead of attacking."""
    return (
        isinstance(entity, Player)
        and isinstance(target, MobEntity)
        and entity.faction == target.faction
        and (entity.faction == Faction.DUNGEON or getattr(target, "owner_id", None) == entity.id)
    )


def hero_bump_attacks(hero, target) -> bool:
    """Whether the hero walking into this living mob melees it (the last branch of `_resolve_bump`)."""
    return (
        getattr(target, "name", "") != "Sheep"
        and not is_npc_target(target)
        and not is_ally_bump(hero, target)
        and hero.faction != target.faction
    )


class MeleeCombatMixin:
    def _resolve_bump(self, entity, target_entity, floor, floor_id: int) -> bool:
        """Handle stepping into an occupied cell: sheep/NPC bump, ally revive,
        or melee combat (invoked from move_entity when the destination tile
        is occupied). Returns True if a position swap occurred, False otherwise."""
        # Sheep interaction: player bump → baa message, 1s action cost, sound
        if isinstance(entity, Player) and getattr(target_entity, "name", "") == "Sheep":
            entity.action_until = time.time() + 1.0
            baa = random.choice(["Baa!", "Baa?", "Baa.", "Baa..."])
            self.add_event("MESSAGE", {"text": baa}, floor_id=floor_id, player_id=entity.id)
            self.add_event("PLAY_SOUND", {"sound": "SHEEP",
                                           "rate": random.uniform(0.91, 1.1)},
                           floor_id=floor_id)
            sheep_buff = get_buff(target_entity.buffs, "sheep_timer")
            if sheep_buff and sheep_buff.remaining >= 20:
                sheep_buff.remaining = 0
            return False

        if isinstance(entity, Player) and is_npc_target(target_entity):
            self.npc_interact(entity.id, target_entity.id)
            return False

        if isinstance(entity, Player) and (
            isinstance(target_entity, CrystalSpire)
            or (isinstance(target_entity, GnollGeomancer) and target_entity.rock_armor > 0)
        ):
            self._strike_mine_boss_with_pickaxe(entity, target_entity, floor)
            return False

        if is_ally_bump(entity, target_entity):
            if "IMMOVABLE" in getattr(target_entity, "properties", []):
                return False
            if interact_reach(entity, target_entity) > 0:
                self.ally_interact(entity.id, target_entity.id)
                self.refund_hero_turn(entity)
                return False
            entity.pos, target_entity.pos = target_entity.pos, entity.pos
            self.add_event("MOVE", {"entity": entity.id, "x": entity.pos.x, "y": entity.pos.y}, floor_id=floor_id)
            self.add_event("MOVE", {"entity": target_entity.id, "x": target_entity.pos.x, "y": target_entity.pos.y}, floor_id=floor_id)
            return True

        # Mirrors SPD's enemyInFOV check (Mob.java:252): a mob cannot
        # perceive an invisible player, so it treats the tile as blocked
        # rather than attacking.
        if isinstance(entity, MobEntity) and isinstance(target_entity, Player) and target_entity.invisible > 0:
            return False

        if (
            isinstance(entity, Player)
            and isinstance(target_entity, Player)
            and target_entity.is_downed
            and entity.faction == target_entity.faction
        ):
            revive_potion_idx = next(
                (i for i, item in enumerate(entity.inventory) if isinstance(item, RevivingPotion)),
                -1,
            )
            if revive_potion_idx != -1:
                entity.inventory.pop(revive_potion_idx)
                target_entity.is_downed = False
                target_entity.hp = target_entity.get_total_max_hp() // 2
                self.add_event("REVIVE", {"target": target_entity.id, "source": entity.id}, floor_id=floor_id)
                return False

        if entity.faction != target_entity.faction:
            if isinstance(entity, Player) and entity.is_downed:
                return False
            # SPD Char.isCharmedBy: a character never attacks its charmer.
            from app.engine.game.charm import is_charmed_by
            if is_charmed_by(entity, target_entity):
                return False

            current_time = time.time()
            if isinstance(entity, Player):
                cooldown = entity.get_attack_delay()
            else:
                cooldown = mob_attack_cooldown(entity)

            if not self.attack_ready(entity, cooldown):
                return False

            entity.last_attack_time = current_time

            # Parry (warrior combo move): a riposte-primed defender
            # counter-strikes the attacker before damage resolves.
            if isinstance(target_entity, Player) and target_entity.has_buff("combo_parry_tracker"):
                self._riposte_counter(target_entity, entity, floor, floor_id)

            if isinstance(entity, Player):
                entity._last_action = ""
                entity.talents.fire("on_attack_started", self, target_entity)
            next_attack_in_ms = round(max(0.0, entity.last_attack_time + cooldown - time.time()) * 1000)
            result = resolve_melee_attack(
                entity, target_entity,
                floor.mobs, entity.pos.x, entity.pos.y,
                is_in_los=lambda a, b: self._is_in_los(a, b, floor_id=floor_id),
                floor=floor,
                add_event=lambda type, data, **kw: self.add_event(type, data, **{
                    "floor_id": floor_id,
                    "source_player_id": entity.id if isinstance(entity, Player) else None,
                    "echo_to_source": True,
                    **kw,
                }),
                game=self,
            )
            if result["missed"]:
                self.add_event("MISS", {"source": entity.id, "target": target_entity.id, "defense_verb": result.get("defense_verb", "dodged")}, floor_id=floor_id)
                self.add_event("ATTACK", {
                    "source": entity.id,
                    "target": target_entity.id,
                    "damage": 0,
                    "surprise": False,
                    "next_attack_in_ms": next_attack_in_ms,
                }, floor_id=floor_id)
                return False
            dmg = result["damage"]
            self.add_event("ATTACK", {
                "source": entity.id,
                "target": target_entity.id,
                "damage": dmg,
                "surprise": result["surprise"],
                "crit": result.get("crit", False),
                "grim_proc": result.get("grim_proc", False),
                "next_attack_in_ms": next_attack_in_ms,
            }, floor_id=floor_id)
            if isinstance(entity, Player):
                self._emit_player_melee_hit_sound(entity, result, floor_id)
            else:
                # SPD Char.java:509 hitSound(Random.Float(0.87f, 1.15f)); mobs
                # use the default HIT_BODY. Broadcast from the mob's position so
                # every player who can see it hears the hit.
                self.add_event("PLAY_SOUND", {"sound": "HIT_BODY", "rate": random.uniform(0.87, 1.15), "x": entity.pos.x, "y": entity.pos.y}, floor_id=floor_id)
            if dmg > 0:
                self.add_event("DAMAGE", {
                    "target": target_entity.id,
                    "amount": dmg,
                    "grim_proc": result.get("grim_proc", False),
                }, floor_id=floor_id)
                if isinstance(target_entity, Player) and isinstance(entity, Player):
                    # Friendly-fire only: mob-on-player hits are already
                    # covered by the broadcast HIT_BODY above.
                    self.add_event("PLAY_SOUND", {"sound": "HIT_BODY"}, floor_id=floor_id, source_player_id=target_entity.id)
                if isinstance(target_entity, Player):
                    warn_sound = hurt_warning_sound(dmg, target_entity.hp, target_entity.get_total_max_hp())
                    if warn_sound:
                        self.add_event("PLAY_SOUND", {"sound": warn_sound}, player_id=target_entity.id)
                if isinstance(target_entity, Goo) and isinstance(entity, Player):
                    _goo_add_locked_floor_time(self, floor_id, entity, dmg)

            self._maybe_trigger_dm300_supercharge(target_entity, floor, floor_id, entity.pos)
            _maybe_flush_geomancer_dash(self, target_entity, floor, floor_id)

            if isinstance(entity, Player):
                self.on_duelist_hit(entity)

            if not target_entity.is_alive:
                self._finish_kill(entity, target_entity, floor, floor_id)
            if isinstance(entity, Player):
                self.hero_attack_done(entity, target_entity, True)
        return False

    def _emit_player_melee_hit_sound(self, player: Player, result: dict, floor_id: int) -> None:
        """The hero's landed melee hit, as SPD plays it.

        Char.attack (Char.java:509) plays hitSound(Random.Float(0.87f, 1.15f)),
        which KindOfWeapon scales by hitSoundPitch; a surprise hit additionally
        plays HIT_STRONG (Mob.defenseProc, Mob.java:716). The server is the only
        source of these sounds, so they are echoed to the attacker as well."""
        weapon = getattr(getattr(player, "belongings", None), "weapon", None)
        rate = random.uniform(0.87, 1.15)
        if weapon and getattr(weapon, "hit_sound", None):
            sound = weapon.hit_sound
            rate *= getattr(weapon, "hit_sound_pitch", 1.0)
        else:
            sound = "HIT_SLASH"
        self.add_event("PLAY_SOUND", {"sound": sound, "rate": rate}, floor_id=floor_id, source_player_id=player.id, echo_to_source=True)
        if result.get("crit"):
            self.add_event("PLAY_SOUND", {"sound": "HIT_STRONG"}, floor_id=floor_id, source_player_id=player.id, echo_to_source=True)

    def _finish_kill(self, attacker, target_entity, floor, floor_id: int) -> None:
        """Shared post-death handling for a combat kill (melee bump or
        ranged/thrown attack), once the killing blow has already brought
        target_entity.is_alive to False: boss/quest death hooks, mob.die(),
        kill talents, and loot/gold drops."""
        target_is_mob = isinstance(target_entity, MobEntity)
        attacker_is_player = isinstance(attacker, Player)
        if attacker_is_player:
            self.on_kill(attacker, target_entity, floor.mobs, floor_id)
            if target_is_mob:
                self.on_monk_kill(attacker, target_entity)
        self.add_event("DEATH", {"target": target_entity.id}, floor_id=floor_id)
        if target_is_mob:
            # die() must run before handle_mob_death(): some death hooks
            # (e.g. Necromancer's linked-skeleton kill) depend on die()'s
            # side effects having already landed.
            target_entity.die(
                attacker=attacker,
                floor_mobs=floor.mobs,
                tile_x=target_entity.pos.x,
                tile_y=target_entity.pos.y,
                players=list(self._players_on_floor(floor_id)),
            )
            self.handle_mob_death(target_entity, floor, floor_id)
        killer = self.kill_credit(attacker)
        if target_is_mob and killer is not None:
            if attacker_is_player:
                self._award_kill_xp(attacker, target_entity, floor_id)
            drops = roll_drops(target_entity, self.drop_counters, target_entity.pos.x, target_entity.pos.y, players=list(self._players_on_floor(floor_id)), run_state=self.run_state, killer=killer)
            for item in drops:
                floor.items[item.id] = item
            if any(isinstance(d, Gold) for d in drops):
                self.add_event("GOLD_DROP", {"x": target_entity.pos.x, "y": target_entity.pos.y}, floor_id=floor_id)
        elif attacker_is_player and isinstance(target_entity, Player):
            attacker.kills_count += 1
            attacker.earn_exp(max(10, getattr(target_entity, "level", 1) * 10))
            self.add_event("MESSAGE", {"text": f"{attacker.name} defeated {target_entity.name}!"}, floor_id=floor_id)

    def _maybe_trigger_dm300_supercharge(self, target: "MobEntity", floor, floor_id: int, near_pos: Position):
        """Trigger DM300 pylon activation if target is DM300 with pending activation."""
        if isinstance(target, DM300):
            if getattr(target, "pending_invuln_hint", False):
                target.pending_invuln_hint = False
                self.add_event("MESSAGE", {
                    "text": "DM-300 is invulnerable while it is being energized by a pylon!",
                }, floor_id=floor_id)
            if target.pending_pylon_activation:
                target.pending_pylon_activation = False
                is_stronger = "stronger_bosses" in getattr(self, "challenges", set())
                stagger_dur = 1.0 if is_stronger else 1.5
                self.add_event("DM300_SUPERCHARGE", {
                    "mob": target.id,
                    "x": target.pos.x,
                    "y": target.pos.y,
                    "duration_ms": int(stagger_dur * 1000),
                }, floor_id=floor_id)
                _activate_pylon(self, floor, floor_id, near_pos=near_pos)
                target.add_buff("stagger", duration=stagger_dur)
                self.add_event("BOSS_YELL", {"mob": target.id, "text": "SUSTAINING DAMAGE! ACTIVATING POWER PYLON!",
                                             "x": target.pos.x, "y": target.pos.y}, floor_id=floor_id)
