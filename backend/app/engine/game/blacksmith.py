# Copyright (C) 2026 ArtemNikov
#
"""Troll Blacksmith quest NPC dialogue, group MiningLevel entry/exit, and
forge services (actors/mobs/npcs/Blacksmith.java, windows/WndBlacksmith.java,
levels/MiningLevel.java)."""

from __future__ import annotations

import uuid
from typing import List, Optional, Tuple

from app.engine.dungeon.constants import TileType
from app.engine.dungeon.spd_levelgen.run_state import BlacksmithQuestState, SmithReward
from app.engine.entities.base import Position, chebyshev_distance
from app.engine.entities.blacksmith_quest import Blacksmith
from app.engine.entities.items.broken_seal import BrokenSeal
from app.engine.entities.items.consumables import DarkGold, LostBackpack
from app.engine.entities.items.equip import (
    Armor,
    ArmorEnchantment,
    Artifact,
    ClothArmor,
    KindOfWeapon,
    LeatherArmor,
    MailArmor,
    MeleeWeapon,
    MissileWeapon,
    PlateArmor,
    Ring,
    ScaleArmor,
    SpiritBow,
    make_named_melee_weapon,
)
from app.engine.entities.scroll_actions import upgrade_item
from app.engine.entities.wands import Wand
from app.engine.game.constants import (
    BLACKSMITH_UPGRADE_MAX_LEVEL,
    DARK_GOLD_QUEST_TARGET,
    is_mining_floor,
    mining_floor_id,
)
from app.engine.game.mining import is_pickaxe
from app.engine.game.run_score import QUEST_BLACKSMITH

_BLACKSMITH_INTRO_BY_CLASS = {
    "warrior": "Hey Human! You look like a tough one.",
    "mage": "Hey Human! You look like a smart one.",
    "rogue": "Hey Human! You look like a sneaky one.",
    "huntress": "Hey Human! You look like a quick one.",
    "duelist": "Hey Human! You look like a brave one.",
    "cleric": "Hey Human! You look like an important one.",
}

_BLACKSMITH_INTRO_START = (
    "Wanna be useful, eh? Yeah I got something you could do. I built dis workshop ontop of an "
    "old mine, it's just down dat ladder. Take dis pickaxe and mine me some dark gold ore. "
    f"{DARK_GOLD_QUEST_TARGET} pieces should be enough. The rock down der is nice and soft so you'll be able to mine "
    "through the walls with some effort.\n\n"
    "What do you mean, how am I gonna pay? You greedy...\n\n"
    "Ok, ok, I can do some smithin' for you. Consider yourself lucky, I'm the only blacksmith "
    "around."
)

_BLACKSMITH_INTRO_BY_TYPE = {
    BlacksmithQuestState.CRYSTAL: (
        "Careful though, the mine's dangerous for a little human like you. It's been abandoned "
        "for a while, and bunch of crystals have started growing. They're shiny, but too fragile "
        "to be worth anythin', and they've got some magic things protecting 'em. They're pretty "
        "strong, so be careful where you mine or you'll get their attention.\n\n"
        "There's a giant crystal somewhere too. It's a lot tougher, so be prepared for a fight if "
        "you start breakin' it. I'll bet smashing it will slow all the crystal growth down "
        "though, so I'll pay extra if you can do it."
    ),
    BlacksmithQuestState.GNOLL: (
        "Careful though, the mine's dangerous for a little human like you. Some gnolls want the "
        "gold too and now they're wreckin' the place. They're stupid things, so their mining has "
        "caused all sorts of collapses and cave-ins. You'll have to mine through it, so look for "
        "recently disturbed rock.\n\n"
        "I think one of the gnolls is causing most of the trouble, probably a geomancer shaman or "
        "somethin'. I'll pay extra, if you can find and kill it, but I'm sure it'll fight back."
    ),
}

_BLACKSMITH_REMINDER = "You done wastin' my time? The mine entrance is over there."

_BLACKSMITH_REMINDER_BY_TYPE = {
    BlacksmithQuestState.CRYSTAL: (
        "Bring me as much gold as you can, and try to break the big crystal too."
    ),
    BlacksmithQuestState.GNOLL: (
        "Bring me as much gold as you can, and try to kill the gnoll geomancer too."
    ),
}

_BLACKSMITH_ENTER_PROMPT = (
    "You ready to go down? Make sure you've got some free space for the gold.\n\n"
    "I'm only lettin' you down der once!"
)

_BLACKSMITH_EXIT_WARN_NONE = (
    "You done already? You've hardly got any gold at all! You should be able to get "
    f"{DARK_GOLD_QUEST_TARGET} pieces.\n\nRemember, I'm not lettin' you back in once you come up."
)
_BLACKSMITH_EXIT_WARN_LOW = (
    "You done already? Doesn't look like you've got a lot of gold. You should be able to get "
    f"{DARK_GOLD_QUEST_TARGET} pieces.\n\nRemember, I'm not lettin' you back in once you come up."
)
_BLACKSMITH_EXIT_WARN_MED = (
    "You done? You've got some gold at least, but there's definitely more in the mine. You "
    f"should be able to get {DARK_GOLD_QUEST_TARGET} pieces.\n\nRemember, I'm not lettin' you back in once you come up."
)
_BLACKSMITH_EXIT_WARN_HIGH = (
    "You done? Looks like you've got a good amount of gold, but I could use a bit more. You "
    f"should be able to get {DARK_GOLD_QUEST_TARGET} pieces.\n\nRemember, I'm not lettin' you back in once you come up."
)
_BLACKSMITH_EXIT_WARN_FULL = (
    "You done? You've got lots of gold, but make sure you haven't left any of your gear behind."
    "\n\nRemember, I'm not lettin' you back in once you come up."
)

_BLACKSMITH_EXIT_BOSS_WARN = {
    BlacksmithQuestState.CRYSTAL: (
        "That giant crystal's still down there too. I'll pay extra if you destroy it."
    ),
    BlacksmithQuestState.GNOLL: (
        "That gnoll geomancer's still down there too. I'll pay extra if you kill it."
    ),
}

_BLACKSMITH_SERVICES_PROMPT = (
    "Okay, a deal's a deal. Here's what I can do for you. I only work with identified and "
    "uncursed items.\n\nCurrent Favor: {favor}"
)
_BLACKSMITH_SMITH_PROMPT = (
    "Okay, here's what I can make. I've already got the forge fired up so choose quickly."
)
_BLACKSMITH_DONE_TEXT = "I'm busy. Get lost!"

_ARMOR_BY_TIER = {
    1: ClothArmor,
    2: LeatherArmor,
    3: MailArmor,
    4: ScaleArmor,
    5: PlateArmor,
}

_MISSILE_HIT_META = {
    "Javelin": ("HIT_STAB", 1.0),
    "Tomahawk": ("HIT_SLASH", 0.9),
    "Heavy Boomerang": ("HIT_CRUSH", 1.0),
}

_NEIGHBOURS8 = (
    (-1, -1), (0, -1), (1, -1),
    (-1, 0),           (1, 0),
    (-1, 1),  (0, 1),  (1, 1),
)


def _make_pickaxe() -> MeleeWeapon:
    return make_named_melee_weapon(
        "Pickaxe",
        id=str(uuid.uuid4()),
        level=0,
        level_known=True,
        cursed=False,
        cursed_known=True,
    )


def _is_blacksmith_upgradable(item) -> bool:
    if isinstance(item, (Artifact, SpiritBow)):
        return False
    if hasattr(item, "is_upgradable") and not item.is_upgradable():
        return False
    return isinstance(item, (KindOfWeapon, Armor, Wand, Ring, BrokenSeal))


def _is_smith_eligible(item) -> bool:
    return item.is_identified() and not item.cursed and _is_blacksmith_upgradable(item)


def _can_reforge_pair(item1, item2) -> bool:
    return (
        item1 is not item2
        and _is_smith_eligible(item1)
        and _is_smith_eligible(item2)
        and type(item1) is type(item2)
        and item1.name == item2.name
    )


def _can_harden(item) -> bool:
    if not _is_smith_eligible(item):
        return False
    if isinstance(item, KindOfWeapon):
        return not item.enchant_hardened
    if isinstance(item, Armor):
        return not item.glyph_hardened
    return False


def _can_upgrade(item) -> bool:
    return _is_smith_eligible(item) and item.level < BLACKSMITH_UPGRADE_MAX_LEVEL


def _materialize_smith_reward(
    entry: SmithReward,
    *,
    enchant: Optional[str] = None,
    glyph: Optional[str] = None,
):
    category = entry.category
    name = entry.name
    tier = int(entry.tier)
    level = int(entry.level)
    item_id = str(uuid.uuid4())

    if category == "weapon":
        item = make_named_melee_weapon(
            name,
            id=item_id,
            level=level,
            level_known=True,
            cursed=False,
            cursed_known=True,
        )
        if enchant:
            item.enchantment = enchant
        return item

    if category == "missile":
        hit_sound, hit_pitch = _MISSILE_HIT_META.get(name, ("HIT_STAB", 1.0))
        item = MissileWeapon(
            id=item_id,
            name=name,
            tier=tier,
            level=level,
            quantity=3,
            strength_requirement=max(10, 8 + 2 * tier - 1),
            hit_sound=hit_sound,
            hit_sound_pitch=hit_pitch,
            level_known=True,
            cursed=False,
            cursed_known=True,
        )
        if enchant:
            item.enchantment = enchant
        return item

    armor_cls = _ARMOR_BY_TIER.get(tier, ScaleArmor)
    item = armor_cls(
        id=item_id,
        level=level,
        level_known=True,
        cursed=False,
        cursed_known=True,
    )
    if glyph:
        item.enchantment = ArmorEnchantment(type=glyph)
    return item


def _build_exit_warning(total_gold: int, quest: BlacksmithQuestState) -> str:
    if total_gold < 10:
        text = _BLACKSMITH_EXIT_WARN_NONE
    elif total_gold < 20:
        text = _BLACKSMITH_EXIT_WARN_LOW
    elif total_gold < 30:
        text = _BLACKSMITH_EXIT_WARN_MED
    elif total_gold < DARK_GOLD_QUEST_TARGET:
        text = _BLACKSMITH_EXIT_WARN_HIGH
    else:
        text = _BLACKSMITH_EXIT_WARN_FULL

    if not quest.boss_beaten:
        boss_warn = _BLACKSMITH_EXIT_BOSS_WARN.get(quest.quest_type)
        if boss_warn:
            text += "\n\n" + boss_warn
    return text


class BlacksmithMixin:
    def _give_item_or_drop(self, player, floor, item) -> None:
        if not player.add_to_inventory(item):
            item.pos = Position(x=player.pos.x, y=player.pos.y)
            floor.items[item.id] = item

    def _ensure_player_pickaxe(self, player, floor) -> None:
        if self.player_has_pickaxe(player) is None:
            self._give_item_or_drop(player, floor, _make_pickaxe())

    def _group_dark_gold_total(self) -> int:
        total = 0
        for p in self.players.values():
            for it in p.belongings.all_items():
                if isinstance(it, DarkGold):
                    total += it.quantity
        return total

    def _resolve_blacksmith(self, player_id: str, npc_id: str):
        player = self.players.get(player_id)
        if player is None or not player.is_alive or player.is_downed:
            return None, None, None
        floor = self._get_or_create_floor(player.floor_id)
        npc = floor.mobs.get(npc_id)
        if not isinstance(npc, Blacksmith) or not npc.is_alive:
            return None, None, None
        if chebyshev_distance(npc.pos.x, npc.pos.y, player.pos.x, player.pos.y) > 2:
            return None, None, None
        return player, floor, npc

    def _serialize_smith_rewards_preview(self, quest: BlacksmithQuestState) -> List[dict]:
        if not quest.smith_rewards:
            return []
        previews: List[dict] = []
        for idx, entry in enumerate(quest.smith_rewards):
            item = _materialize_smith_reward(entry)
            serialized = self._serialize_floor_item(item)
            serialized["choice_index"] = idx
            previews.append(serialized)
        return previews

    def _blacksmith_service_item_ids(self, player) -> dict:
        belongings = player.belongings
        eligible = [
            it for it in belongings.all_items()
            if belongings.get_item(it.id) is it and _is_smith_eligible(it)
        ]
        return {
            "reforge_item_ids": [
                a.id for a in eligible if any(_can_reforge_pair(a, b) for b in eligible)
            ],
            "harden_item_ids": [it.id for it in eligible if _can_harden(it)],
            "upgrade_item_ids": [it.id for it in eligible if _can_upgrade(it)],
        }

    def _return_player_from_completed_mine(self, player):
        quest = self.run_state.blacksmith_quest
        if not (is_mining_floor(player.floor_id) and quest.completed):
            return None
        target_depth = quest.surface_depth(player.floor_id)
        player.floor_id = target_depth
        floor = self._get_or_create_floor(target_depth)
        dest = self._blacksmith_return_pos(target_depth)
        if dest is not None:
            player.pos = Position(x=dest[0], y=dest[1])
        else:
            player.pos = self._safe_spawn_near_stairs(floor)
        player.movement.stop()
        player.reset_move_cooldown()
        self._invalidate_fov_cache()
        return floor

    def _emit_blacksmith_dialogue(self, player, npc, *, is_intro: bool = False) -> None:
        quest = self.run_state.blacksmith_quest
        qtype = quest.effective_type

        if not quest.completed:
            if is_intro:
                greeting = _BLACKSMITH_INTRO_BY_CLASS.get(
                    player.class_type,
                    _BLACKSMITH_INTRO_BY_CLASS["warrior"],
                )
                variant = _BLACKSMITH_INTRO_BY_TYPE.get(
                    qtype, _BLACKSMITH_INTRO_BY_TYPE[BlacksmithQuestState.CRYSTAL]
                )
                text = f"{greeting}\n\n{_BLACKSMITH_INTRO_START}\n\n{variant}"
                phase = "intro"
            else:
                variant_rem = _BLACKSMITH_REMINDER_BY_TYPE.get(
                    qtype, _BLACKSMITH_REMINDER_BY_TYPE[BlacksmithQuestState.CRYSTAL]
                )
                text = f"{_BLACKSMITH_REMINDER}\n\n{variant_rem}"
                phase = "active"
            self.add_event(
                "BLACKSMITH_DIALOGUE",
                {
                    "player": player.id,
                    "npc": npc.id,
                    "phase": phase,
                    "quest_type": quest.quest_type,
                    "text": text,
                    "can_enter_mine": True,
                    "favor": 0,
                },
                player_id=player.id,
            )
            return

        if quest.smith_pending and quest.smith_rewards:
            self.add_event(
                "BLACKSMITH_DIALOGUE",
                {
                    "player": player.id,
                    "npc": npc.id,
                    "phase": "smith",
                    "quest_type": quest.quest_type,
                    "text": _BLACKSMITH_SMITH_PROMPT,
                    "favor": quest.favor,
                    "smith_rewards": self._serialize_smith_rewards_preview(quest),
                },
                player_id=player.id,
            )
            return

        if quest.favor > 0 or (quest.pickaxe_available and quest.free_pickaxe):
            self.add_event(
                "BLACKSMITH_DIALOGUE",
                {
                    "player": player.id,
                    "npc": npc.id,
                    "phase": "services",
                    "quest_type": quest.quest_type,
                    "text": _BLACKSMITH_SERVICES_PROMPT.format(favor=quest.favor),
                    "favor": quest.favor,
                    "pickaxe_cost": quest.cost("pickaxe"),
                    "pickaxe_available": quest.pickaxe_available,
                    "free_pickaxe": quest.free_pickaxe,
                    "reforge_cost": quest.cost("reforge"),
                    "harden_cost": quest.cost("harden"),
                    "upgrade_cost": quest.cost("upgrade"),
                    "smith_cost": quest.cost("smith"),
                    "can_smith": bool(quest.smith_rewards) and quest.can_afford("smith"),
                    "dark_gold_max": DARK_GOLD_QUEST_TARGET,
                    **self._blacksmith_service_item_ids(player),
                },
                player_id=player.id,
            )
            return

        self.add_event(
            "BLACKSMITH_DIALOGUE",
            {
                "player": player.id,
                "npc": npc.id,
                "phase": "done",
                "quest_type": quest.quest_type,
                "text": _BLACKSMITH_DONE_TEXT,
                "favor": 0,
            },
            player_id=player.id,
        )

    def _interact_blacksmith(self, player, npc, floor) -> None:
        quest = self.run_state.blacksmith_quest
        if not quest.given and not quest.completed:
            quest.give()
            self._ensure_player_pickaxe(player, floor)
            self._emit_blacksmith_dialogue(player, npc, is_intro=True)
            return

        if quest.given and not quest.completed:
            self._ensure_player_pickaxe(player, floor)
            self._emit_blacksmith_dialogue(player, npc, is_intro=False)
            return

        self._emit_blacksmith_dialogue(player, npc, is_intro=False)

    def _handle_blacksmith_branch_exit_step(self, player, floor) -> None:
        quest = self.run_state.blacksmith_quest
        if not quest.given or quest.completed:
            self.add_event(
                "MESSAGE",
                {"text": "The way down is blocked."},
                floor_id=floor.floor_id,
                player_id=player.id,
            )
            return

        npc = next(
            (m for m in floor.mobs.values() if isinstance(m, Blacksmith) and m.is_alive),
            None,
        )
        self.add_event(
            "BLACKSMITH_MINE_PROMPT",
            {
                "player": player.id,
                "npc": npc.id if npc is not None else None,
                "quest_type": quest.quest_type,
                "text": _BLACKSMITH_ENTER_PROMPT,
            },
            floor_id=floor.floor_id,
            player_id=player.id,
        )

    def _handle_blacksmith_branch_entrance_step(self, player, floor) -> None:
        quest = self.run_state.blacksmith_quest
        if quest.completed:
            target_depth = quest.surface_depth(floor.floor_id)
            dest_pos = self._blacksmith_return_pos(target_depth)
            self._move_player_to_floor(player, target_depth, TileType.STAIRS_UP, spawn_pos=dest_pos)
            self.add_event("STAIRS_UP", {"player": player.id}, player_id=player.id)
            return

        total_gold = self._group_dark_gold_total()
        warn_text = _build_exit_warning(total_gold, quest)
        self.add_event(
            "BLACKSMITH_EXIT_PROMPT",
            {
                "player": player.id,
                "dark_gold": total_gold,
                "dark_gold_max": DARK_GOLD_QUEST_TARGET,
                "boss_beaten": quest.boss_beaten,
                "quest_type": quest.quest_type,
                "text": warn_text,
            },
            floor_id=floor.floor_id,
            player_id=player.id,
        )

    def _blacksmith_return_pos(self, target_depth: int) -> Optional[Tuple[int, int]]:
        caves_floor = self._get_or_create_floor(target_depth)
        if caves_floor.branch_exit_pos is not None:
            return caves_floor.branch_exit_pos
        npc = next(
            (m for m in caves_floor.mobs.values() if isinstance(m, Blacksmith) and m.is_alive),
            None,
        )
        if npc is not None:
            for dx, dy in _NEIGHBOURS8:
                nx, ny = npc.pos.x + dx, npc.pos.y + dy
                if (
                    0 <= nx < caves_floor.width
                    and 0 <= ny < caves_floor.height
                    and caves_floor.flags
                    and caves_floor.flags.passable[ny][nx]
                ):
                    return (nx, ny)
            return (npc.pos.x, npc.pos.y)
        return None

    def blacksmith_enter_mine(self, player_id: str, npc_id: Optional[str] = None) -> None:
        player = self.players.get(player_id)
        if player is None or not player.is_alive or player.is_downed:
            return
        quest = self.run_state.blacksmith_quest
        if not quest.given or quest.completed:
            return
        if quest.depth <= 0 or player.floor_id != quest.depth:
            return

        floor = self._get_or_create_floor(player.floor_id)
        on_ladder = (
            floor.branch_exit_pos is not None
            and (player.pos.x, player.pos.y) == floor.branch_exit_pos
        )
        near_blacksmith = any(
            isinstance(m, Blacksmith)
            and m.is_alive
            and chebyshev_distance(m.pos.x, m.pos.y, player.pos.x, player.pos.y) <= 2
            for m in floor.mobs.values()
        )
        if not on_ladder and not near_blacksmith:
            return

        self._ensure_player_pickaxe(player, floor)
        quest.mark_started()

        target_fid = mining_floor_id(quest.depth)
        self._move_player_to_floor(player, target_fid, TileType.STAIRS_UP)
        self.add_event(
            "STAIRS_DOWN",
            {"player": player.id, "first_visit": False},
            player_id=player.id,
        )

    def blacksmith_exit_mine(self, player_id: str) -> None:
        player = self.players.get(player_id)
        if player is None or not player.is_alive or player.is_downed:
            return
        if not is_mining_floor(player.floor_id):
            return
        quest = self.run_state.blacksmith_quest
        if quest.completed:
            return

        mine_fid = player.floor_id
        mine_floor = self._get_or_create_floor(mine_fid)
        if (
            mine_floor.branch_entrance_pos is None
            or chebyshev_distance(
                player.pos.x,
                player.pos.y,
                mine_floor.branch_entrance_pos[0],
                mine_floor.branch_entrance_pos[1],
            )
            > 1
        ):
            return

        target_depth = quest.surface_depth(mine_fid)
        caves_floor = self._get_or_create_floor(target_depth)
        dest_pos = self._blacksmith_return_pos(target_depth)
        if dest_pos is None:
            stairs = self._get_stairs_pos(TileType.STAIRS_UP, floor_id=target_depth)
            dest_pos = (stairs.x, stairs.y)

        total_gold = self._collect_mine_gold_and_pickaxes()
        total_gold += self._relocate_lost_backpacks(mine_floor, caves_floor, dest_pos)

        favor = quest.complete(total_gold)
        self.add_quest_score(QUEST_BLACKSMITH, favor)

        self._evacuate_mine(mine_fid, target_depth, dest_pos)

        self.add_event(
            "BLACKSMITH_RESULT",
            {
                "player": player.id,
                "action": "complete",
                "favor": favor,
                "dark_gold": total_gold,
                "boss_beaten": quest.boss_beaten,
                "free_pickaxe": quest.free_pickaxe,
            },
            floor_id=target_depth,
        )

    def _collect_mine_gold_and_pickaxes(self) -> int:
        total_gold = 0
        for p in self.players.values():
            for it in list(p.belongings.all_items()):
                if isinstance(it, DarkGold):
                    total_gold += it.quantity
                    p.belongings.backpack.detach_all(it.id)
                    p.quickslot.clear_item(it.id)

            for slot in p.belongings._EQUIP_SLOT_NAMES:
                equipped = getattr(p.belongings, slot)
                if equipped is not None and is_pickaxe(equipped):
                    was_cursed = equipped.cursed
                    equipped.cursed = False
                    equipped.on_unequip(p)
                    setattr(p.belongings, slot, None)
                    equipped.cursed = was_cursed
                    p.quickslot.clear_item(equipped.id)
                    p._drop_charged_shot_without_crossbow()
                    p.update_ht()

            for it in list(p.belongings.all_items()):
                if is_pickaxe(it):
                    p.belongings.backpack.detach_all(it.id)
                    p.quickslot.clear_item(it.id)
        return total_gold

    def _relocate_lost_backpacks(self, mine_floor, caves_floor, dest_pos) -> int:
        total_gold = 0
        relocated_owners = set()
        emptied_owners = set()
        for bp_id, bp in list(mine_floor.items.items()):
            if not isinstance(bp, LostBackpack):
                continue
            kept = []
            removed_ids = set()
            for stored in bp.stored_items:
                if isinstance(stored, DarkGold):
                    total_gold += stored.quantity
                    removed_ids.add(stored.id)
                elif is_pickaxe(stored):
                    removed_ids.add(stored.id)
                else:
                    kept.append(stored)
            bp.stored_items = kept
            for rid in removed_ids:
                bp.quickslot_map.pop(rid, None)
            del mine_floor.items[bp_id]
            if bp.stored_items:
                bp.pos = Position(x=dest_pos[0], y=dest_pos[1])
                caves_floor.items[bp_id] = bp
                if bp.owner_id:
                    relocated_owners.add(bp.owner_id)
            elif bp.owner_id:
                emptied_owners.add(bp.owner_id)

        for owner_id in emptied_owners - relocated_owners:
            owner = self.players.get(owner_id)
            if owner is not None:
                has_other_bp = any(
                    isinstance(it, LostBackpack) and it.owner_id == owner_id
                    for fl in self.floors.values()
                    for it in fl.items.values()
                )
                if not has_other_bp:
                    owner.remove_buff("lost_inventory")
        return total_gold

    def _evacuate_mine(self, mine_fid: int, target_depth: int, dest_pos) -> None:
        for p in self.players.values():
            if p.floor_id != mine_fid:
                continue
            if p.is_alive and not p.is_downed:
                self._move_player_to_floor(
                    p, target_depth, TileType.STAIRS_UP, spawn_pos=dest_pos
                )
                self.add_event("STAIRS_UP", {"player": p.id}, player_id=p.id)
            else:
                p.floor_id = target_depth
                p.pos = Position(x=dest_pos[0], y=dest_pos[1])
                p.movement.stop()
                p.reset_move_cooldown()

    def blacksmith_action(
        self,
        player_id: str,
        npc_id: str,
        action: str,
        item_id: Optional[str] = None,
        item_id_2: Optional[str] = None,
        choice_index: Optional[int] = None,
    ) -> None:
        player, floor, npc = self._resolve_blacksmith(player_id, npc_id)
        if npc is None:
            return
        quest = self.run_state.blacksmith_quest
        if not quest.completed:
            return
        if quest.smith_pending and action != "smith_choose":
            self._emit_blacksmith_dialogue(player, npc, is_intro=False)
            return

        handler = self._BLACKSMITH_ACTION_HANDLERS.get(action)
        if handler is None:
            return
        result_extra = handler(self, player, floor, npc, quest, item_id, item_id_2, choice_index)
        if result_extra is None:
            return

        self.add_event(
            "BLACKSMITH_RESULT",
            {
                "player": player.id,
                "npc": npc.id,
                "action": action,
                "favor": quest.favor,
                **result_extra,
            },
            player_id=player.id,
        )
        self._emit_blacksmith_dialogue(player, npc, is_intro=False)

    def _blacksmith_evoke_sound(self, player, floor) -> None:
        self.add_event(
            "PLAY_SOUND",
            {"sound": "EVOKE", "x": player.pos.x, "y": player.pos.y},
            floor_id=floor.floor_id,
        )

    def _require_upgradable_item(self, player, item_id: Optional[str]):
        if not item_id:
            return None
        item = player.belongings.get_item(item_id)
        if item is None or not _is_smith_eligible(item):
            return None
        return item

    def _bs_pickaxe(self, player, floor, npc, quest, item_id, item_id_2, choice_index):
        if not quest.pickaxe_available or not quest.can_afford("pickaxe"):
            self._emit_blacksmith_dialogue(player, npc, is_intro=False)
            return None
        cost = quest.spend("pickaxe")
        pick = _make_pickaxe()
        self._give_item_or_drop(player, floor, pick)
        self._blacksmith_evoke_sound(player, floor)
        return {"item": pick.id, "cost": cost}

    def _bs_reforge(self, player, floor, npc, quest, item_id, item_id_2, choice_index):
        if not quest.can_afford("reforge"):
            self._emit_blacksmith_dialogue(player, npc, is_intro=False)
            return None
        if not item_id or not item_id_2 or item_id == item_id_2:
            return None
        item1 = player.belongings.get_item(item_id)
        item2 = player.belongings.get_item(item_id_2)
        if item1 is None or item2 is None or not _can_reforge_pair(item1, item2):
            return None

        if item1.level >= item2.level:
            first, second = item1, item2
        else:
            first, second = item2, item1

        if isinstance(second, Armor):
            seal = second.check_seal()
            if seal is not None:
                second.seal = None
                seal.pos = Position(x=player.pos.x, y=player.pos.y)
                floor.items[seal.id] = seal

        eq_slot = player.belongings.find_equipped_slot(second.id)
        if eq_slot is not None:
            second.on_unequip(player)
            setattr(player.belongings, eq_slot, None)
            player._drop_charged_shot_without_crossbow()
            player.update_ht()
        else:
            player.belongings.backpack.detach_all(second.id)
        player.quickslot.clear_item(second.id)

        if isinstance(first, KindOfWeapon):
            preserve = bool(first.enchantment) and not first.has_curse_enchant()
            first.upgrade(preserve_enchant=preserve)
        elif isinstance(first, Armor):
            preserve = (
                first.enchantment.type not in ("none", "", None)
                and not first.has_curse_glyph()
            )
            first.upgrade(player, preserve_glyph=preserve)
        else:
            first.upgrade()
        first.level_known = True
        first.cursed = False
        first.cursed_known = True
        player.update_ht()

        cost = quest.spend("reforge")
        self._blacksmith_evoke_sound(player, floor)
        return {
            "item": first.id,
            "consumed": second.id,
            "level": first.level,
            "cost": cost,
        }

    def _bs_harden(self, player, floor, npc, quest, item_id, item_id_2, choice_index):
        if not quest.can_afford("harden"):
            self._emit_blacksmith_dialogue(player, npc, is_intro=False)
            return None
        item = self._require_upgradable_item(player, item_id)
        if item is None or not _can_harden(item):
            return None
        if isinstance(item, KindOfWeapon):
            item.enchant_hardened = True
        else:
            item.glyph_hardened = True

        cost = quest.spend("harden")
        self._blacksmith_evoke_sound(player, floor)
        return {"item": item.id, "cost": cost}

    def _bs_upgrade(self, player, floor, npc, quest, item_id, item_id_2, choice_index):
        if not quest.can_afford("upgrade"):
            self._emit_blacksmith_dialogue(player, npc, is_intro=False)
            return None
        item = self._require_upgradable_item(player, item_id)
        if item is None or not _can_upgrade(item):
            return None

        upgrade_item(player, item)
        player.update_ht()

        cost = quest.spend("upgrade")
        self._blacksmith_evoke_sound(player, floor)
        return {"item": item.id, "level": item.level, "cost": cost}

    def _bs_smith(self, player, floor, npc, quest, item_id, item_id_2, choice_index):
        if not quest.can_afford("smith") or quest.smith_pending or not quest.smith_rewards:
            self._emit_blacksmith_dialogue(player, npc, is_intro=False)
            return None
        return {"cost": quest.spend("smith")}

    def _bs_smith_choose(self, player, floor, npc, quest, item_id, item_id_2, choice_index):
        if not quest.smith_pending or not quest.smith_rewards:
            self._emit_blacksmith_dialogue(player, npc, is_intro=False)
            return None
        if choice_index is None or not (0 <= choice_index < len(quest.smith_rewards)):
            return None
        entry = quest.smith_rewards[choice_index]
        item = _materialize_smith_reward(
            entry,
            enchant=quest.smith_enchant,
            glyph=quest.smith_glyph,
        )
        self._give_item_or_drop(player, floor, item)
        quest.finish_smith()
        self._blacksmith_evoke_sound(player, floor)
        return {
            "item": item.id,
            "item_name": item.name,
            "choice_index": choice_index,
        }

    def _bs_cashout(self, player, floor, npc, quest, item_id, item_id_2, choice_index):
        if quest.favor <= 0:
            self._emit_blacksmith_dialogue(player, npc, is_intro=False)
            return None
        payout = quest.cash_out()
        player.gold += payout
        player.gold_collected += payout
        self.add_event(
            "PLAY_SOUND",
            {"sound": "GOLD", "x": player.pos.x, "y": player.pos.y},
            floor_id=floor.floor_id,
        )
        return {"gold": payout}

    _BLACKSMITH_ACTION_HANDLERS = {
        "pickaxe": _bs_pickaxe,
        "reforge": _bs_reforge,
        "harden": _bs_harden,
        "upgrade": _bs_upgrade,
        "smith": _bs_smith,
        "smith_choose": _bs_smith_choose,
        "cashout": _bs_cashout,
    }
