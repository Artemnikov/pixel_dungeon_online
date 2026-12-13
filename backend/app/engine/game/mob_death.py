# Copyright (C) 2026 ArtemNikov
#
"""Mob-death handling for GameInstance: boss-specific on-death drops and
SacrificialFire feeding, called at every mob-death site.

Split out of world.py, which used to bundle this with unrelated trap/search/
door and NPC shop/quest concerns.
"""

import random
import uuid

from app.engine.entities.base import Faction, Position, chebyshev_distance
from app.engine.entities.items.consumables import Key
from app.engine.entities.player import Player
from app.engine.game.buff_types.mage import soul_mark_died
from app.engine.game.floor_state import FloorState
from app.engine.game.run_score import QUEST_GHOST, QUEST_WANDMAKER
from app.engine.game.ai_goo import _goo_unseal_entrance
from app.engine.game.public_room import PUBLIC_ROOM_BOSS_TYPES, _purge_dead_bosses
from app.engine.game.constants import PUBLIC_ROOM_ID

def _sacrifice_exp_value(mob) -> int:
    """Port of SacrificialFire.sacrifice()'s per-type exp lookup (same rates
    as Wand of Corruption, except Swarms)."""
    from app.engine.entities.mobs import (
        Bee, Mimic, GoldenMimic, EbonyMimic, CrystalMimic,
        Piranha, PhantomPiranha, Statue, ArmoredStatue, Swarm, TormentedSpirit, Wraith,
    )
    depth = getattr(mob, "floor_level", 1)
    if isinstance(mob, (Statue, ArmoredStatue, Mimic, GoldenMimic, EbonyMimic, CrystalMimic)):
        return 1 + depth
    if isinstance(mob, (Piranha, PhantomPiranha, Bee)):
        return 1 + depth // 2
    if isinstance(mob, (Wraith, TormentedSpirit)):
        return 1 + depth // 3
    if isinstance(mob, Swarm) and mob.exp == 0:
        return 1
    if mob.exp > 0:
        return 1 + mob.exp
    return 0


class MobDeathMixin:
    def kill_credit(self, attacker):
        """The hero credited with a kill: the attacker, or the owner of an allied summon; None otherwise."""
        if isinstance(attacker, Player):
            return attacker
        return self.players.get(getattr(attacker, "owner_id", None) or "")

    def _handle_kill_event(self, player, mob, floor) -> None:
        """Shared kill post-processing for effects that can kill a mob
        outright (duelist finishers, blast/retribution scrolls, runestones):
        die(), the DEATH event, boss/quest death hooks, and loot drops."""
        from app.engine.systems.loot import roll_drops
        mob.die(floor_mobs=floor.mobs, tile_x=mob.pos.x, tile_y=mob.pos.y,
                players=list(self._players_on_floor(player.floor_id)))
        self.add_event("DEATH", {"target": mob.id}, floor_id=player.floor_id)
        self.handle_mob_death(mob, floor, player.floor_id)
        for drop in roll_drops(mob, self.drop_counters, mob.pos.x, mob.pos.y,
                               players=list(self._players_on_floor(player.floor_id)), run_state=self.run_state,
                               killer=player):
            floor.items[drop.id] = drop

    def _process_sacrifice_fire_death(self, mob, floor: FloorState, floor_id: int) -> None:
        """Port of SacrificialFire.sacrifice(): a mob that dies within the
        fire's blast radius (its 3x3 EMBERS block plus one ring of
        NEIGHBOURS9 marking) feeds the room's reward pool; once the pool is
        exhausted the pre-rolled prize drops. Simplified from SPD's
        continuous per-turn Marked-buff tracking to a proximity check taken
        at the moment of death (the fire only marks/consumes on death
        either way, so the outcome matches for the common case of a mob
        dying to a hit landed while adjacent to the fire)."""
        fires = floor.generation_meta.get("sacrifice_fires")
        if not fires:
            return
        for fire in fires:
            if fire["volume"] <= 0:
                continue
            fx, fy = fire["pos"]
            if chebyshev_distance(mob.pos.x, mob.pos.y, fx, fy) > 2:
                continue
            exp_value = _sacrifice_exp_value(mob) * random.randint(2, 3)
            if exp_value <= 0:
                self.add_event("SACRIFICE_UNWORTHY", {"x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)
                return
            fire["volume"] -= exp_value
            if fire["volume"] > 0:
                self.add_event("SACRIFICE_FEED", {"x": fx, "y": fy}, floor_id=floor_id)
                return
            from app.engine.game.spd_adapter import _descriptor_to_item
            prize_item = _descriptor_to_item(fire["prize"], fx, fy)
            floor.items[prize_item.id] = prize_item
            self.add_event("SACRIFICE_REWARD", {"x": fx, "y": fy}, floor_id=floor_id)
            self.add_event("PLAY_SOUND", {"sound": "BURNING"}, floor_id=floor_id)
            return

    def _award_kill_xp(self, killer, mob, floor_id: int) -> None:
        """Party-shared XP on a direct-attack kill: the killer earns the mob's
        full exp, every other alive player on the same floor earns half
        (rounded up). Dead players and players on other floors get nothing;
        solo play is unchanged."""
        exp = mob.exp
        if exp <= 0:
            return
        share = (exp + 1) // 2
        for p in self._players_on_floor(floor_id):
            if not p.is_alive:
                continue
            amount = exp if p.id == killer.id else share
            if p.earn_exp(amount):
                self.on_talent_level_up(p)

    def handle_mob_death(self, mob, floor: FloorState, floor_id: int) -> None:
        """Boss-specific on-death drops, called at every mob-death site.

        The Goo drops the key that unlocks the sealed arena exit (SPD Goo.die
        drops a WornKey). Regular loot (goo blobs) is handled by roll_drops; the
        key is dropped here because it needs the floor-specific lock id, and it
        must drop no matter how Goo died (melee or bleed) so progression can't
        soft-lock."""
        from app.engine.entities.items.consumables import DwarfToken, KingsCrown
        from app.engine.entities.blacksmith_quest import (
            CrystalGuardian, CrystalSpire, CrystalWisp, GnollGeomancer, GnollSapper,
        )
        from app.engine.entities.mobs import DM300, DKGhoul, DKGolem, DKMonk, DKWarlock, DwarfKing, Golem, Goo, Monk, Necromancer, Pylon, Skeleton, Tengu, YogDzewa
        from app.engine.entities.wandmaker_quest import NewbornFireElemental, RotHeart
        from app.engine.entities.wands.wandmaker_quest_items import Embers, RotberrySeed

        from app.engine.game.buff_types.duelist_armor import end_duel_of_dead_foe
        end_duel_of_dead_foe(self, mob)
        self._process_sacrifice_fire_death(mob, floor, floor_id)
        self.process_ascension_enemy_kill(mob, floor_id)
        soul_mark_died(self, mob, floor, floor_id)

        # PinCushion.detach: weapons stuck in the mob drop where it died.
        if mob.pin_cushion:
            from app.engine.game.pin_cushion import drop_stuck_items
            drop_stuck_items(mob, floor)

        # Char.die: charms held by the dead character end.
        from app.engine.game.charm import release_charms_of
        release_charms_of(mob.id, list(self.players.values()) + list(floor.mobs.values()))
        for p in self.players.values():
            mark = p.get_buff("snipers_mark")
            if mark is not None and mark.source_id == mob.id:
                p.remove_buff("snipers_mark")

        # Dwarf King Phase 2 minion death breaking the King's barrier
        from app.engine.game.ai_dwarf_king import handle_dwarf_king_minion_death
        handle_dwarf_king_minion_death(self, mob, floor, floor_id)

        # YogFist.die(): Bright/Dark death effects, then Yog's processFistDeath.
        if getattr(mob, "fist_kind", ""):
            from app.engine.game.ai_yog_dzewa import process_fist_death
            from app.engine.game.ai_yog_fists import on_fist_death
            on_fist_death(self, mob, floor, floor_id)
            process_fist_death(self, mob, floor, floor_id)

        # Public room: start boss respawn timer when any boss dies.
        if self._is_public_room() and isinstance(mob, PUBLIC_ROOM_BOSS_TYPES):
            floor.boss_dead_ticks = 0
            _purge_dead_bosses(floor)

        # Mimic/GoldenMimic/EbonyMimic die(): drop all carried items at the
        # mob's death position (SPD Mimic.die drops the `items` LinkedList).
        from app.engine.entities.mobs import EbonyMimic, GoldenMimic, Mimic as MimicCls
        if isinstance(mob, (MimicCls, GoldenMimic, EbonyMimic)) and mob.carried_items:
            for item in mob.carried_items:
                drop = item.model_copy(deep=True)
                drop.id = str(uuid.uuid4())
                drop.pos = Position(x=mob.pos.x, y=mob.pos.y)
                floor.items[drop.id] = drop
            mob.carried_items = []

        # Imp.Quest.process(): once the quest is given (and not yet
        # completed), killing a Monk (alternative) or Golem (!alternative)
        # anywhere in the dungeon (except floor 20) drops a DwarfToken.
        quest = self.run_state.imp_quest
        if quest.given and not quest.completed and floor_id != 20:
            wanted = Monk if quest.alternative else Golem
            if isinstance(mob, wanted):
                token = DwarfToken(id=str(uuid.uuid4()), pos=Position(x=mob.pos.x, y=mob.pos.y))
                floor.items[token.id] = token

        # RotHeart.die(): always drops the Rotberry seed, regardless of how
        # the Wandmaker quest's Rotberry variant is currently tracked.
        if isinstance(mob, RotHeart):
            self.add_quest_score(QUEST_WANDMAKER, 2000)
            seed = RotberrySeed(id=str(uuid.uuid4()), pos=Position(x=mob.pos.x, y=mob.pos.y))
            floor.items[seed.id] = seed

        # Elemental.NewbornFireElemental.die(): always drops embers.
        if isinstance(mob, NewbornFireElemental):
            if mob.faction == Faction.DUNGEON:
                self.add_quest_score(QUEST_WANDMAKER, 2000)
            embers = Embers(id=str(uuid.uuid4()), pos=Position(x=mob.pos.x, y=mob.pos.y))
            floor.items[embers.id] = embers

        # Troll Blacksmith MiningLevel quest deaths (CrystalSpire, GnollGeomancer, GnollSapper)
        if isinstance(mob, CrystalSpire):
            import math
            from app.engine.dungeon.constants import TileType
            from app.engine.game.ai_mining import _kill_guardian_from_spire

            self.run_state.blacksmith_quest.boss_beaten = True
            self.add_event("PLAY_SOUND", {"sound": "SHATTER", "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)
            self.add_event("PLAY_SOUND", {"sound": "ROCKS", "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)
            self.add_event("SCREEN_SHAKE", {"intensity": 3, "duration_ms": 700}, floor_id=floor_id)

            spire_fov = set(self.get_visible_tiles(mob.pos, radius=self._view_distance(mob), floor_id=floor_id))
            patches = []
            for cx, cy in spire_fov:
                if 0 <= cx < floor.width and 0 <= cy < floor.height and floor.grid[cy][cx] == TileType.MINE_CRYSTAL:
                    floor.grid[cy][cx] = TileType.FLOOR
                    patches.append({"x": cx, "y": cy, "tile": TileType.FLOOR})
            if patches:
                floor.rebuild_flags()
                self._invalidate_fov_cache()
                self.add_event("MAP_PATCH", {"tiles": patches}, floor_id=floor_id)

            for other in list(floor.mobs.values()):
                if not other.is_alive or other.id == mob.id:
                    continue
                if (other.pos.x, other.pos.y) in spire_fov:
                    if isinstance(other, CrystalGuardian):
                        _kill_guardian_from_spire(self, other, floor, floor_id)
                    elif isinstance(other, CrystalWisp):
                        other.add_buff("blindness", duration=5.0, level=1, stack_mode="extend")

        if isinstance(mob, GnollGeomancer):
            import math
            from app.engine.dungeon.constants import TileType

            self.run_state.blacksmith_quest.boss_beaten = True
            self.add_event("PLAY_SOUND", {"sound": "ROCKS", "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)
            self.add_event("SCREEN_SHAKE", {"intensity": 3, "duration_ms": 700}, floor_id=floor_id)

            patches = []
            for y in range(floor.height):
                for x in range(floor.width):
                    if floor.grid[y][x] == TileType.MINE_BOULDER and math.hypot(x - mob.pos.x, y - mob.pos.y) <= 6.0:
                        floor.grid[y][x] = TileType.EMPTY_DECO
                        patches.append({"x": x, "y": y, "tile": TileType.EMPTY_DECO})
            if patches:
                floor.rebuild_flags()
                self._invalidate_fov_cache()
                self.add_event("MAP_PATCH", {"tiles": patches}, floor_id=floor_id)

        if isinstance(mob, GnollSapper):
            if mob.partner_id:
                partner = floor.mobs.get(mob.partner_id)
                if partner is not None and getattr(partner, "partner_id", None) == mob.id:
                    partner.partner_id = None
            for other in floor.mobs.values():
                if getattr(other, "partner_id", None) == mob.id:
                    other.partner_id = None
            mob.partner_id = None

        # Ghost.Quest.process(): called directly from each quest-boss's
        # die() override in the original (FetidRat/GnollTrickster/GreatCrab),
        # gated by depth == the floor the quest was given on.
        ghost_quest = self.run_state.ghost_quest
        if ghost_quest.boss_id and mob.id == ghost_quest.boss_id and ghost_quest.process(floor_id):
            self.add_quest_score(QUEST_GHOST, 1000)
            self.add_event("MESSAGE", {"text": "Thank you... come find me..."}, floor_id=floor_id)
            self.add_event("PLAY_SOUND", {"sound": "GHOST"}, floor_id=floor_id)
            # Quest.active() just went false -- tell clients on this floor to
            # drop the sewers_tense track back to ambient (see SewerLevel.
            # playLevelMusic()'s fadeOut->replay in the original).
            self.add_event("GHOST_QUEST_PROCESSED", {}, floor_id=floor_id)

        # CavesBossLevel.eliminatePylon -> DM300.loseSupercharge: when an
        # activated Pylon dies, DM300 becomes vulnerable again. No
        # chain-activation of another pylon.
        if isinstance(mob, Pylon):
            # Port of CavesBossLevel.ArenaVisuals: update pylon cell to broken base (tile 38)
            custom_tile_patches = []
            for layer in floor.custom_tiles:
                if layer.get("texture") == "caves_boss" and layer.get("y") == 12:
                    prow = mob.pos.y - layer["y"]
                    pcol = mob.pos.x - layer["x"]
                    if 0 <= prow < layer["h"] and 0 <= pcol < layer["w"]:
                        layer["tiles"][prow][pcol] = 38
                        custom_tile_patches.append({
                            "texture": "caves_boss",
                            "layer_y": 12,
                            "row": prow,
                            "col": pcol,
                            "tile": 38,
                        })
                        break
            if custom_tile_patches:
                self.add_event("MAP_PATCH", {
                    "tiles": [],
                    "custom_tiles": custom_tile_patches,
                }, floor_id=floor_id)

            pylons_remaining = sum(1 for m in floor.mobs.values() if isinstance(m, Pylon) and m.is_alive)
            for other in floor.mobs.values():
                if isinstance(other, DM300):
                    other.lose_supercharge()
                    if other.pylons_activated < other.total_pylons_to_activate():
                        self.add_event("BOSS_YELL", {"mob": other.id, "text": "PYLON DESTROYED! REVERTING TO LOCAL POWER!",
                                                     "x": other.pos.x, "y": other.pos.y}, floor_id=floor_id)
                    else:
                        self.add_event("BOSS_YELL", {"mob": other.id, "text": "ALERT! INSTABILITY DETECTED IN POWER GRID!",
                                                     "x": other.pos.x, "y": other.pos.y}, floor_id=floor_id)
                    break
            # Port of CavesBossLevel.eliminatePylon(): clear the energy blob
            # if more than finalPylonsRemaining (1 with stronger_bosses, else 2) remain alive.
            is_stronger = "stronger_bosses" in getattr(self, "challenges", set())
            final_pylons_remaining = 1 if is_stronger else 2
            if pylons_remaining > final_pylons_remaining:
                for bid in list(floor.blob_areas.keys()):
                    if floor.blob_areas[bid].get("type") == "pylon_energy":
                        del floor.blob_areas[bid]
                        self.add_event("BLOB_DEPLETED", {"id": bid}, floor_id=floor_id)

        # Skeleton explosion: play bones sound on death (SPD Skeleton.die)
        if isinstance(mob, Skeleton):
            self.add_event("PLAY_SOUND", {"sound": "BONES"}, floor_id=floor_id)

        # GhostHeroMob death: clear ghost_id on the owner's DriedRose so
        # the rose can be recharged and re-summoned.
        from app.engine.entities.items.artifacts import DriedRose
        from app.engine.entities.mobs import GhostHeroMob
        if isinstance(mob, GhostHeroMob) and mob.owner_id:
            owner = self.players.get(mob.owner_id)
            if owner:
                for item in owner.belongings.all_items():
                    if isinstance(item, DriedRose) and item.ghost_id == mob.id:
                        item.ghost_id = None
                        break

        # Necromancer.die(): kill the linked NecroSkeleton (mob.die already
        # zeroed its HP); emit DEATH so the frontend plays its death animation.
        if isinstance(mob, Necromancer) and mob.my_skeleton_id:
            skeleton = floor.mobs.get(mob.my_skeleton_id)
            if skeleton and not skeleton.is_alive:
                self.add_event("DEATH", {"target": skeleton.id}, floor_id=floor_id)

        # Tengu (floor 10): award base score + check badge qualification
        if isinstance(mob, Tengu):
            self.boss_scores[1] += 2000
            if self.qualified_for_boss_challenge:
                self.add_event("TENGU_BADGE_QUALIFIED", {}, floor_id=floor_id)
            self.add_event("BOSS_SLAIN", {"mob": mob.id, "depth": floor_id, "badge_image": 48}, floor_id=floor_id)
            self.add_event("BOSS_YELL", {"mob": mob.id, "text": "Free at last...",
                                         "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)
            if self.game_id == PUBLIC_ROOM_ID:
                self.add_event("MESSAGE", {"text": f"{mob.name} has been slain!"})
            return

        if isinstance(mob, YogDzewa):
            from app.engine.game.yog_arena import on_yog_death
            on_yog_death(self, mob, floor, floor_id)
            self.add_event("PLAY_SOUND", {"sound": "BOSS"}, floor_id=floor_id)
            if self.game_id == PUBLIC_ROOM_ID:
                self.add_event("MESSAGE", {"text": f"{mob.name} has been slain!"})
            return

        if isinstance(mob, DM300):
            self.boss_scores[2] += 3000
            if self.qualified_for_boss_challenge:
                self.add_event("DM300_BADGE_QUALIFIED", {}, floor_id=floor_id)
            self.add_event("BOSS_SLAIN", {"mob": mob.id, "depth": floor_id, "badge_image": 16}, floor_id=floor_id)
            self.add_event("BOSS_YELL", {"mob": mob.id, "text": "CRITICAL DAMAGE! ATTEMPTING SHUTDO-",
                                         "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)
            from app.engine.game.ai_dm300 import _dm300_unseal_arena
            _dm300_unseal_arena(self, floor, floor_id)
            if self.game_id == PUBLIC_ROOM_ID:
                self.add_event("MESSAGE", {"text": f"{mob.name} has been slain!"})
            return

        if isinstance(mob, DwarfKing):
            self.boss_scores[3] += 4000
            if self.qualified_for_boss_challenge:
                self.add_event("DWARF_KING_BADGE_QUALIFIED", {}, floor_id=floor_id)
            self.add_event("BOSS_SLAIN", {"mob": mob.id, "depth": floor_id, "badge_image": 17}, floor_id=floor_id)
            self.add_event("BOSS_YELL", {"mob": mob.id, "text": "You've... Doomed us all...",
                                         "x": mob.pos.x, "y": mob.pos.y}, floor_id=floor_id)

            # Drop King's Crown (push items off throne (7, 31) to (7, 32) if needed)
            drop_x, drop_y = (7, 32) if (mob.pos.x, mob.pos.y) == (7, 31) else (mob.pos.x, mob.pos.y)
            for item in list(floor.items.values()):
                if item.pos and (item.pos.x, item.pos.y) == (7, 31):
                    item.pos = Position(x=7, y=32)

            if not any(isinstance(i, KingsCrown) for i in floor.items.values()):
                crown = KingsCrown(
                    id=str(uuid.uuid4()),
                    name="King's Crown",
                    pos=Position(x=drop_x, y=drop_y),
                )
                floor.items[crown.id] = crown

            # Unseal arena doors (7, 37) and (7, 25)
            from app.engine.game.ai_dwarf_king import _dwarf_king_unseal_arena
            _dwarf_king_unseal_arena(self, floor, floor_id)

            # Kill any remaining minions on floor 20
            for m in list(floor.mobs.values()):
                if m.is_alive and isinstance(m, (DKGhoul, DKMonk, DKWarlock, DKGolem)):
                    m.is_alive = False
                    self.add_event("DEATH", {"target": m.id}, floor_id=floor_id)

            # Lloyd's Beacon upgrade & cleanse degrade debuff on players
            for player in self._players_on_floor(floor_id):
                player.remove_buff("degrade")
                for inv_item in player.inventory:
                    if getattr(inv_item, "kind", "") == "lloyds_beacon":
                        inv_item.level = getattr(inv_item, "level", 0) + 1

            if self.game_id == PUBLIC_ROOM_ID:
                self.add_event("MESSAGE", {"text": f"{mob.name} has been slain!"})
            return

        if not isinstance(mob, Goo):
            return
        key_id = next(iter(floor.locked_doors.values()), "goo_door")
        # Don't double-drop if the boss death is processed from two sites.
        if any(isinstance(i, Key) and getattr(i, "key_id", None) == key_id
               for i in floor.items.values()):
            return
        key = Key(
            id=str(uuid.uuid4()),
            name="Worn Key",
            pos=Position(x=mob.pos.x, y=mob.pos.y),
            key_id=key_id,
        )
        floor.items[key.id] = key
        self.add_event("PLAY_SOUND", {"sound": "BOSS"}, floor_id=floor_id)
        self.add_event("BOSS_SLAIN", {"mob": mob.id, "depth": floor_id, "badge_image": 15}, floor_id=floor_id)
        _goo_unseal_entrance(self, floor, floor_id)
        self.boss_scores[0] += 1000
        if self.qualified_for_boss_challenge:
            self.add_event("GOO_BADGE_QUALIFIED", {}, floor_id=floor_id)
        if self.game_id == PUBLIC_ROOM_ID:
            self.add_event("MESSAGE", {"text": f"{mob.name} has been slain!"})
