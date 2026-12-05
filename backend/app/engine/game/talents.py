import random
from typing import List, Optional

from app.engine.game.barkskin import apply_barkskin
from app.engine.entities.player import Player
from app.engine.entities.buffs import add_buff, fold_buffs, get_buff, remove_buff
from app.engine.entities.items.consumables import KingsCrown
from app.engine.entities.subclasses import (
    Talent,
    TALENT_DEFS,
    TALENT_CLASS_REQ,
    CLASS_SUBCLASSES,
    CLASS_TALENT_BASE,
)
from app.engine.entities.talent_data.tree import TIER_MAX_POINTS, TIER_THRESHOLDS
from app.engine.game.buff_types.warrior import (
    berserk_buff,
    warrior_shield_buff,
    can_use_combo_move,
    combo_buff,
    combo_hit,
    combo_reach,
    distance_to,
    java_round,
    lethal_defense,
    start_berserking,
)
from app.engine.game.constants import (
    COMBO_MIN_TIME, COMBO_MOVE_COUNTS, NOURISHED_DURATION_PER_ENERGY, POTION_TALENT_CHANCE, POTION_TALENT_FACTOR_DOUBLE,
    TIME_TO_ABILITY,
)
from app.engine.systems.combat import _dispel_stealth

class TalentsMixin:

    MILESTONE_LEVELS: List[int] = [2, 7, 13, 21]

    def talent_points_available(self, player: Player, tier: int) -> int:
        """SPD Hero.talentPointsAvailable: one point per level inside the
        tier's level range (5/6/8/10 once the next tier begins)."""
        lvl = player.level
        info = player.subclass_info
        if (lvl < TIER_THRESHOLDS[tier] - 1
                or (tier == 3 and info.subclass is None)
                or (tier == 4 and not player.armor_ability)):
            return 0
        if lvl >= TIER_THRESHOLDS[tier + 1]:
            earned = TIER_THRESHOLDS[tier + 1] - TIER_THRESHOLDS[tier]
        else:
            earned = 1 + lvl - TIER_THRESHOLDS[tier]
        bonus = info.bonus_talent_points.get(tier, 0)
        return earned - player.talents.points_spent(tier) + bonus

    def _recompute_talent_points(self, player: Player) -> None:
        info = player.subclass_info
        info.talent_points = {t: self.talent_points_available(player, t) for t in (1, 2, 3, 4)}

    def on_talent_level_up(self, player: Player) -> None:
        self._recompute_talent_points(player)
        emitted = player.subclass_info.emitted_milestones

        tier_unlocked = None

        for mlvl in self.MILESTONE_LEVELS:
            if player.level < mlvl or mlvl in emitted:
                continue
            emitted.add(mlvl)

            if mlvl == 2:
                tier_unlocked = 1

            elif mlvl == 7:
                tier_unlocked = 2

            elif mlvl == 13:
                tier_unlocked = 3

            elif mlvl == 21:
                tier_unlocked = 4

        self.add_event("LEVEL_UP", {
            "player": player.id, "level": player.level,
            "tier_unlocked": tier_unlocked,
            "talent_points": dict(player.subclass_info.talent_points),
            "can_choose_armor_ability": False,
            "can_choose_subclass": False,
        }, player_id=player.id)

    def choose_subclass(self, player_id: str, subclass: str) -> bool:
        player = self.players.get(player_id)
        if not player:
            return False
        if not player._tengu_mask_worn:
            return False  # SPD: only Tengu's Mask grants the subclass choice
        if player.subclass_info.subclass is not None:
            return False
        base_class = CLASS_TALENT_BASE.get(player.class_type, player.class_type)
        if subclass not in CLASS_SUBCLASSES.get(base_class, ()):
            return False
        player.subclass_info.subclass = subclass
        player._tengu_mask_worn = False
        # The mask is consumed by the pick, not by wearing it (SPD
        # TengusMask.choose). Best-effort: if the mask was thrown away the
        # pending choice still stands.
        mask = next((it for it in player.belongings.all_items()
                     if getattr(it, "kind", "") == "tengu_mask"), None)
        if mask is not None:
            from app.engine.entities.base import consume_backpack_item
            consume_backpack_item(player, mask)
        self._recompute_talent_points(player)
        self.add_event("SUBCLASS_CHOSEN", {"player": player.id, "subclass": subclass}, floor_id=player.floor_id)
        return True

    def choose_armor_ability(self, player_id: str, ability: str) -> bool:
        player = self.players.get(player_id)
        if not player:
            return False
        if not player._kings_crown_worn:
            return False  # SPD: only Kings Crown grants the armor ability choice
        if player.armor_ability:
            return False
        if ability not in self.armor_ability_options(player):
            return False
        # The crown is consumed by the pick, not by wearing it (SPD
        # KingsCrown.upgradeArmor). Best-effort: if the crown was thrown away
        # the pending choice still stands.
        crown = next((it for it in player.belongings.all_items()
                      if isinstance(it, KingsCrown)), None)
        (crown or KingsCrown()).upgrade_armor(self, player, ability)
        return True

    def reemit_pending_choices(self, player_id: str) -> None:
        """Re-open pending subclass / armor-ability choice windows for a
        reconnected player (the one-shot event was already consumed, but the
        choice itself is not -- the item persists until the pick)."""
        player = self.players.get(player_id)
        if not player or not player.is_alive:
            return
        base_class = CLASS_TALENT_BASE.get(player.class_type, player.class_type)
        if player._tengu_mask_worn and player.subclass_info.subclass is None:
            options = list(CLASS_SUBCLASSES.get(base_class, ()))
            if options:
                self.add_event("SUBCLASS_CHOICE_AVAILABLE", {
                    "player": player.id, "options": options,
                }, floor_id=player.floor_id, player_id=player.id)
        if player._kings_crown_worn and not player.armor_ability:
            options = self.armor_ability_options(player)
            if options:
                self.add_event("ARMOR_ABILITY_CHOICE_AVAILABLE", {
                    "player": player.id, "options": options,
                }, floor_id=player.floor_id, player_id=player.id)

    def upgrade_talent(self, player_id: str, talent_name: str) -> bool:
        player = self.players.get(player_id)
        if not player:
            return False
        info = player.subclass_info
        # SPD Hero.upgradeTalent / TalentButton: only a talent in the hero's
        # tree, below its max, with a point free in that tier.
        tier = player.talents.tier_of(talent_name)
        if tier == 0:
            return False
        current = info.talent_info.get(talent_name)
        if current >= TIER_MAX_POINTS[tier]:
            return False
        if self.talent_points_available(player, tier) <= 0:
            return False

        info.talent_info.talents[talent_name] = current + 1
        self._recompute_talent_points(player)
        player.talents.impl(talent_name).on_upgraded(player, current + 1, self)

        self.add_event("TALENT_UPGRADED", {"player": player.id, "talent": talent_name, "level": current + 1}, player_id=player.id)
        return True

    def trigger_berserk(self, player_id: str) -> bool:
        """SPD `Berserk.doAction`: full rage and a seal shield start berserking."""
        player = self.players.get(player_id)
        if not player or not player.is_alive:
            return False
        buff = berserk_buff(player)
        if buff is None or buff.state.mode != "normal" or buff.state.power < 1.0:
            return False
        if warrior_shield_buff(player) is None or player.get_broken_seal_max_shield() <= 0:
            return False
        start_berserking(player, buff)
        self.add_event("BERSERK_ACTIVATED", {"player": player.id}, floor_id=player.floor_id, source_player_id=player.id)
        return True

    def use_combo_move(self, player_id: str, move: str, target_x: Optional[int] = None, target_y: Optional[int] = None) -> bool:
        """SPD `Combo.useMove` / `doAttack`."""
        player = self.players.get(player_id)
        if not player or not player.is_alive:
            return False
        buff = combo_buff(player)
        if buff is None or move not in COMBO_MOVE_COUNTS or not can_use_combo_move(buff, move):
            return False
        st = buff.state
        floor_id = player.floor_id
        floor = self._get_or_create_floor(floor_id)

        if move == "parry":
            st.parry_used = True
            st.combo_time = COMBO_MIN_TIME
            _dispel_stealth(player)
            add_buff(player.buffs, "combo_parry_tracker", duration=TIME_TO_ABILITY, level=1)
            self.add_event("COMBO_MOVE_USED", {"player": player.id, "move": move}, floor_id=floor_id, source_player_id=player.id)
            return True

        if target_x is None or target_y is None:
            return False
        target = self._entity_at(floor, floor_id, target_x, target_y, exclude_id=player.id, active_players_only=True)
        if target is None or target.faction == player.faction:
            return False
        if distance_to(player, target) > 1:
            if distance_to(player, target) > combo_reach(player, st.count):
                return False
            self._combo_leap_to_target(player, target, floor)
            if distance_to(player, target) > 1:
                return False

        is_in_los = lambda a, b: self._is_in_los(a, b, floor_id=floor_id)
        count = st.count
        if move == "clobber":
            st.clobber_used = True
            self._combo_strike(player, target, floor, floor_id, move, dmg_multi=0.0, is_in_los=is_in_los)
            combo_hit(self, player, target)
            self._combo_knockback(player, target, floor, count)
        elif move == "slam":
            self._combo_strike(player, target, floor, floor_id, move, dmg_bonus=java_round(player.dr_roll() * count / 5.0), is_in_los=is_in_los)
            remove_buff(player.buffs, "combo")
        elif move == "crush":
            self._combo_strike(player, target, floor, floor_id, move, dmg_multi=0.25 * count, is_in_los=is_in_los)
            self._combo_crush_aoe(player, target, floor, floor_id, count)
            remove_buff(player.buffs, "combo")
        elif move == "fury":
            remove_buff(player.buffs, "combo")
            for _ in range(count):
                if not target.is_alive or not player.is_alive:
                    break
                self._combo_strike(player, target, floor, floor_id, move, dmg_multi=0.6, is_in_los=is_in_los)
        if not target.is_alive or target.faction == player.faction:
            lethal_defense(player)
        return True

    def _combo_knockback(self, player: Player, target, floor, count: int) -> None:
        """Clobber's throw: 2 tiles (3 and Vertigo with Enhanced Combo)."""
        enhanced = player.talents.points(Talent.ENHANCED_COMBO) >= 1 and count >= 7
        dx = (target.pos.x > player.pos.x) - (target.pos.x < player.pos.x)
        dy = (target.pos.y > player.pos.y) - (target.pos.y < player.pos.y)
        for _ in range(3 if enhanced else 2):
            nx, ny = target.pos.x + dx, target.pos.y + dy
            if not (0 <= nx < floor.width and 0 <= ny < floor.height):
                break
            if floor.flags and not floor.flags.passable[ny][nx]:
                break
            if any(m.is_alive and m.pos.x == nx and m.pos.y == ny for m in floor.mobs.values()):
                break
            target.pos.x, target.pos.y = nx, ny
        if enhanced and target.is_alive:
            add_buff(target.buffs, "vertigo", duration=3.0, level=1)

    def _combo_crush_aoe(self, player: Player, target, floor, floor_id: int, count: int) -> None:
        """Crush: every other enemy within 3 tiles of the hero takes half a hit."""
        for mob in list(floor.mobs.values()):
            if not mob.is_alive or mob.faction == player.faction or mob.id == target.id:
                continue
            if distance_to(player, mob) > 3:
                continue
            dmg = random.randint(player.get_damage_min(), player.get_damage_max())
            dmg = java_round(dmg * 0.25 * count) // 2 - mob.dr_roll()
            dmg = fold_buffs(mob, "post_armor_mult", dmg)
            dmg = max(0, dmg)
            mob.take_damage(dmg)
            self.add_event("DAMAGE", {"target": mob.id, "amount": dmg}, floor_id=floor_id)
            if not mob.is_alive:
                self.on_kill(player, mob, floor.mobs, floor_id)
                lethal_defense(player)
                self.add_event("DEATH", {"target": mob.id}, floor_id=floor_id)
                self.handle_mob_death(mob, floor, floor_id)

    def _combo_strike(self, player: Player, target, floor, floor_id: int, move: str,
                       dmg_multi: float = 1.0, dmg_bonus: int = 0, is_in_los=None) -> None:
        from app.engine.systems.combat import resolve_melee_attack

        result = resolve_melee_attack(
            player, target, floor.mobs, player.pos.x, player.pos.y,
            is_in_los=is_in_los, dmg_multi=dmg_multi, dmg_bonus=dmg_bonus, guaranteed_hit=True,
            add_event=lambda t, d: self.add_event(t, d, floor_id=floor_id, source_player_id=player.id, echo_to_source=True),
            floor=floor, game=self,
        )
        dmg = result["damage"]
        self.add_event("ATTACK", {
            "source": player.id, "target": target.id, "damage": dmg,
            "surprise": result["surprise"], "crit": result.get("crit", False),
            "grim_proc": result.get("grim_proc", False),
        }, floor_id=floor_id)
        self._emit_player_melee_hit_sound(player, result, floor_id)
        self.add_event("COMBO_MOVE_USED", {"player": player.id, "move": move, "target": target.id}, floor_id=floor_id, source_player_id=player.id)
        if dmg > 0:
            self.add_event("DAMAGE", {"target": target.id, "amount": dmg, "grim_proc": result.get("grim_proc", False)}, floor_id=floor_id)
        if not target.is_alive:
            self._finish_kill(player, target, floor, floor_id)

    def _combo_leap_to_target(self, player: Player, target, floor) -> None:
        """Enhanced Combo +3: the move leaps to a target out of reach, landing
        beside it."""
        dx = (target.pos.x > player.pos.x) - (target.pos.x < player.pos.x)
        dy = (target.pos.y > player.pos.y) - (target.pos.y < player.pos.y)
        x, y = player.pos.x, player.pos.y
        for _ in range(distance_to(player, target) - 1):
            nx, ny = x + dx, y + dy
            if not (0 <= nx < floor.width and 0 <= ny < floor.height):
                break
            if not floor.flags or not floor.flags.passable[ny][nx]:
                break
            if any(m.is_alive and m.pos.x == nx and m.pos.y == ny for m in floor.mobs.values()):
                break
            x, y = nx, ny
        player.pos.x, player.pos.y = x, y

    def _riposte_counter(self, player: Player, attacker, floor, floor_id: int) -> None:
        """A parried attack is answered with a free hit that extends the combo."""
        if not attacker.is_alive or not player.is_alive or combo_buff(player) is None:
            return
        is_in_los = lambda a, b: self._is_in_los(a, b, floor_id=floor_id)
        self._combo_strike(player, attacker, floor, floor_id, "parry", is_in_los=is_in_los)
        combo_hit(self, player, attacker)

    # ------------------------------------------------------------------
    # Metamorphosis (Scroll of Metamorphosis)
    # ------------------------------------------------------------------

    def _eligible_replacements(self, player, old_talent: str) -> list:
        """Return list of talent IDs that can replace `old_talent` via metamorphosis."""
        def_ = TALENT_DEFS.get(old_talent)
        if not def_:
            return []
        _, tier, _ = def_
        owned = set(player.subclass_info.talent_info.talents.keys())
        meta_replaced = set(player.subclass_info.metamorphed_talents.values())
        player_class = CLASS_TALENT_BASE.get(player.class_type, player.class_type)

        def _belongs_to_class(tid):
            c = TALENT_CLASS_REQ.get(tid)
            return c is not None and c == player_class

        eligible = []
        for tid, (mpts, tt, sreq) in TALENT_DEFS.items():
            if tt != tier:
                continue
            if _belongs_to_class(tid):
                continue
            if tid in owned:
                continue
            if tid in meta_replaced:
                continue
            if sreq is not None and player.subclass_info.subclass != sreq:
                continue
            eligible.append(tid)
        return eligible

    def metamorph_choose(self, player_id: str, old_talent: str) -> bool:
        """Player selected a talent to replace via metamorphosis."""
        player = self.players.get(player_id)
        if not player:
            return False
        owned = player.subclass_info.talent_info.level(old_talent)
        if owned <= 0:
            return False  # player doesn't have this talent
        options = self._eligible_replacements(player, old_talent)
        if not options:
            return False
        self.add_event("METAMORPH_OPTIONS", {
            "player": player.id, "old_talent": old_talent, "options": options,
        }, player_id=player.id)
        return True

    def metamorph_replace(self, player_id: str, old_talent: str, new_talent: str) -> bool:
        """Swap old_talent for new_talent via metamorphosis."""
        player = self.players.get(player_id)
        if not player:
            return False
        info = player.subclass_info
        old_lvl = info.talent_info.level(old_talent)
        if old_lvl <= 0:
            return False
        if new_talent not in self._eligible_replacements(player, old_talent):
            return False
        new_def = TALENT_DEFS.get(new_talent)
        if not new_def:
            return False
        max_new = new_def[0]
        # Transfer points, capped at new talent's max
        transfer = min(old_lvl, max_new)
        # Remove old talent
        del info.talent_info.talents[old_talent]
        # Add new talent at transferred level
        info.talent_info.talents[new_talent] = transfer
        # Record metamorphosis
        info.metamorphed_talents[old_talent] = new_talent
        self._recompute_talent_points(player)
        self.add_event("TALENT_METAMORPHED", {
            "player": player.id, "old_talent": old_talent, "new_talent": new_talent,
        }, player_id=player.id)
        return True

    # ------------------------------------------------------------------
    # Talent effect callbacks — called from item_actions, combat, tick
    # ------------------------------------------------------------------

    _CURE_DEBUFFS = (
        "poison", "blindness", "bleeding", "weakness",
        "slow", "cripple", "burning", "chill", "frost",
    )

    def _apply_food_effects(self, player: Player, food_item) -> None:
        """Apply food-specific on-eat effects (SPD Food.satisfy overrides).

        Called from on_food_eaten after hunger satisfaction, before talent
        callbacks.  Each food kind maps to its intrinsic effect; foods with
        no special effect are no-ops.
        """
        kind = getattr(food_item, "kind", "")

        if kind == "mystery_meat":
            roll = random.randint(0, 4)
            if roll == 0:
                add_buff(player.buffs, "burning", duration=8.0, stack_mode="extend")
            elif roll == 1:
                add_buff(player.buffs, "roots", duration=10.0, stack_mode="extend")
            elif roll == 2:
                poison_dmg = max(1, player.get_total_max_hp() // 5)
                add_buff(player.buffs, "poison", duration=float(poison_dmg), level=1)
            elif roll == 3:
                add_buff(player.buffs, "slow", duration=10.0)

        elif kind == "frozen_carpaccio":
            roll = random.randint(0, 4)
            if roll == 0:
                add_buff(player.buffs, "invisibility", duration=20.0)
            elif roll == 1:
                apply_barkskin(player, player.get_total_max_hp() // 4, 1)
            elif roll == 2:
                for debuff in self._CURE_DEBUFFS:
                    remove_buff(player.buffs, debuff)
            elif roll == 3:
                heal = max(1, player.get_total_max_hp() // 4)
                player.hp = min(player.get_total_max_hp(), player.hp + heal)

        elif kind == "phantom_meat":
            # All four FrozenCarpaccio buffs simultaneously (SPD PhantomMeat.effect)
            apply_barkskin(player, player.get_total_max_hp() // 4, 1)
            add_buff(player.buffs, "invisibility", duration=20.0)
            heal = max(1, player.get_total_max_hp() // 4)
            player.hp = min(player.get_total_max_hp(), player.hp + heal)
            for debuff in self._CURE_DEBUFFS:
                remove_buff(player.buffs, debuff)

        elif kind == "meat_pie":
            # SPD WellFed.reset(): 450-turn timer (this port maps 1 turn to 1s).
            add_buff(player.buffs, "well_fed", duration=450.0, level=1)

        elif kind == "supply_ration":
            heal = min(5, player.get_total_max_hp() - player.hp)
            if heal > 0:
                player.hp += heal
            from app.engine.game.buff_types.rogue import find_cloak
            cloak = find_cloak(player)
            if cloak is not None:
                cloak.charge = min(cloak.charge_cap, cloak.charge + 1)
                # SPD SupplyRation.satisfy(): ScrollOfRecharging.charge(hero)
                # is a cosmetic-only helper (energy particle burst, no actual
                # recharge effect) played alongside the cloak charge-up.
                self.add_event("ENERGY_BURST", {"player": player.id}, floor_id=player.floor_id)

        elif kind == "berry":
            # SeedCounter: every 2 berries eaten drops a random seed on the floor
            counter = add_buff(player.buffs, "seed_counter", duration=99999.0,
                               level=1, stack_mode="stack")
            if counter.level >= 2:
                remove_buff(player.buffs, "seed_counter")
                floor = self._get_or_create_floor(player.floor_id)
                from app.engine.game.terrain_effects import _drop_seed
                _drop_seed(floor, (player.pos.x, player.pos.y))

    def on_food_eaten(self, player: Player, food_item) -> None:
        energy = getattr(food_item, "energy", 0)
        if energy > 0:
            player.hunger = max(0.0, player.hunger - energy)

        self._apply_food_effects(player, food_item)

        # Nourished (online-only): any food boosts rest healing and grants
        # healing during combat, scaled by the food's energy value.
        if energy > 0:
            duration = max(5.0, energy * NOURISHED_DURATION_PER_ENERGY)
            add_buff(player.buffs, "nourished", duration=duration, level=1, stack_mode="extend")
            player._nourished_duration = get_buff(player.buffs, "nourished").remaining

        player.talents.fire("on_food_eaten", self, food_item)

    def on_potion_drunk(self, player: Player, potion_item, cell=None) -> None:
        """SPD Potion.apply / shatter: `Talent.onPotionUsed(hero, cell, talentFactor)`."""
        effect = getattr(potion_item, "effect", "")
        if random.random() >= POTION_TALENT_CHANCE.get(effect, 1.0):
            return
        factor = 2.0 if effect in POTION_TALENT_FACTOR_DOUBLE else 1.0
        player.talents.fire("on_potion_used", self, potion_item, cell or (player.pos.x, player.pos.y), factor)

    def on_kill(self, player: Player, target, floor_mobs: dict, floor_id: int) -> None:
        player.kills_count += 1
        player.talents.fire("on_kill", self, target, floor_id)
