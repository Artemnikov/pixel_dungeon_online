# Copyright (C) 2026 ArtemNikov
#
"""Troll Blacksmith quest NPC dialogue, group MiningLevel entry/exit, and
forge services (actors/mobs/npcs/Blacksmith.java, windows/WndBlacksmith.java,
levels/MiningLevel.java)."""

from __future__ import annotations

import uuid
from typing import List, Optional, Tuple

from app.engine.dungeon.constants import TileType
from app.engine.dungeon.spd_levelgen.run_state import BlacksmithQuestState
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
from app.engine.entities.scroll_actions import _apply_upgrade_target
from app.engine.entities.wands import Wand
from app.engine.game.constants import floor_depth, is_mining_floor, mining_floor_id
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
    "40 pieces should be enough. The rock down der is nice and soft so you'll be able to mine "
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
    "You done already? You've hardly got any gold at all! You should be able to get 40 pieces."
    "\n\nRemember, I'm not lettin' you back in once you come up."
)
_BLACKSMITH_EXIT_WARN_LOW = (
    "You done already? Doesn't look like you've got a lot of gold. You should be able to get "
    "40 pieces.\n\nRemember, I'm not lettin' you back in once you come up."
)
_BLACKSMITH_EXIT_WARN_MED = (
    "You done? You've got some gold at least, but there's definitely more in the mine. You "
    "should be able to get 40 pieces.\n\nRemember, I'm not lettin' you back in once you come up."
)
_BLACKSMITH_EXIT_WARN_HIGH = (
    "You done? Looks like you've got a good amount of gold, but I could use a bit more. You "
    "should be able to get 40 pieces.\n\nRemember, I'm not lettin' you back in once you come up."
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


def _materialize_smith_reward(
    entry: dict,
    *,
    enchant: Optional[str] = None,
    glyph: Optional[str] = None,
):
    category = entry.get("category")
    name = entry.get("name", "")
    tier = int(entry.get("tier", 4))
    level = int(entry.get("level", 0))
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
    elif total_gold < 40:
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

    def _emit_blacksmith_dialogue(self, player, npc, *, is_intro: bool = False) -> None:
        quest = self.run_state.blacksmith_quest
        qtype = quest.quest_type or BlacksmithQuestState.CRYSTAL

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
                    "pickaxe_cost": 0 if quest.free_pickaxe else 250,
                    "pickaxe_available": quest.pickaxe_available,
                    "free_pickaxe": quest.free_pickaxe,
                    "reforge_cost": 500 + 1000 * quest.reforges,
                    "harden_cost": 500 + 1000 * quest.hardens,
                    "upgrade_cost": 1000 + 1000 * quest.upgrades,
                    "smith_cost": 2000,
                    "can_smith": bool(quest.smith_rewards) and quest.favor >= 2000,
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
            quest.given = True
            quest.completed = False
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
            target_depth = quest.floor_depth or floor_depth(floor.floor_id)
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
        if quest.floor_depth <= 0 or player.floor_id != quest.floor_depth:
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
        quest.started = True

        target_fid = mining_floor_id(quest.floor_depth)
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

        target_depth = quest.floor_depth or floor_depth(mine_fid)
        caves_floor = self._get_or_create_floor(target_depth)
        dest_pos = self._blacksmith_return_pos(target_depth)
        if dest_pos is None:
            stairs = self._get_stairs_pos(TileType.STAIRS_UP, floor_id=target_depth)
            dest_pos = (stairs.x, stairs.y)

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

        favor = min(2000, total_gold * 50) + (1000 if quest.boss_beaten else 0)
        quest.favor = favor
        quest.free_pickaxe = favor >= 2500
        quest.pickaxe_available = True
        quest.completed = True

        self.add_quest_score(QUEST_BLACKSMITH, favor)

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

        result_extra: dict = {}

        if action == "pickaxe":
            if not quest.pickaxe_available:
                self._emit_blacksmith_dialogue(player, npc, is_intro=False)
                return
            cost = 0 if quest.free_pickaxe else 250
            if quest.favor < cost:
                self._emit_blacksmith_dialogue(player, npc, is_intro=False)
                return
            quest.favor -= cost
            quest.pickaxe_available = False
            pick = _make_pickaxe()
            self._give_item_or_drop(player, floor, pick)
            self.add_event(
                "PLAY_SOUND",
                {"sound": "EVOKE", "x": player.pos.x, "y": player.pos.y},
                floor_id=floor.floor_id,
            )
            result_extra = {"item": pick.id, "cost": cost}

        elif action == "reforge":
            cost = 500 + 1000 * quest.reforges
            if quest.favor < cost:
                self._emit_blacksmith_dialogue(player, npc, is_intro=False)
                return
            if not item_id or not item_id_2 or item_id == item_id_2:
                return
            item1 = player.belongings.get_item(item_id)
            item2 = player.belongings.get_item(item_id_2)
            if item1 is None or item2 is None or item1 is item2:
                return
            if not item1.is_identified() or not item2.is_identified():
                return
            if item1.cursed or item2.cursed:
                return
            if not _is_blacksmith_upgradable(item1) or not _is_blacksmith_upgradable(item2):
                return
            if type(item1) is not type(item2) or item1.name != item2.name:
                return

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
            player.remove_buff("degrade")
            player.update_ht()

            quest.favor -= cost
            quest.reforges += 1
            self.add_event(
                "PLAY_SOUND",
                {"sound": "EVOKE", "x": player.pos.x, "y": player.pos.y},
                floor_id=floor.floor_id,
            )
            result_extra = {
                "item": first.id,
                "consumed": second.id,
                "level": first.level,
                "cost": cost,
            }

        elif action == "harden":
            cost = 500 + 1000 * quest.hardens
            if quest.favor < cost:
                self._emit_blacksmith_dialogue(player, npc, is_intro=False)
                return
            if not item_id:
                return
            item = player.belongings.get_item(item_id)
            if item is None:
                return
            if not item.is_identified() or item.cursed or not _is_blacksmith_upgradable(item):
                return
            if isinstance(item, KindOfWeapon) and not item.enchant_hardened:
                item.enchant_hardened = True
            elif isinstance(item, Armor) and not item.glyph_hardened:
                item.glyph_hardened = True
            else:
                return

            quest.favor -= cost
            quest.hardens += 1
            self.add_event(
                "PLAY_SOUND",
                {"sound": "EVOKE", "x": player.pos.x, "y": player.pos.y},
                floor_id=floor.floor_id,
            )
            result_extra = {"item": item.id, "cost": cost}

        elif action == "upgrade":
            cost = 1000 + 1000 * quest.upgrades
            if quest.favor < cost:
                self._emit_blacksmith_dialogue(player, npc, is_intro=False)
                return
            if not item_id:
                return
            item = player.belongings.get_item(item_id)
            if item is None:
                return
            if not item.is_identified() or item.cursed or not _is_blacksmith_upgradable(item):
                return
            if item.level >= 2:
                return

            _apply_upgrade_target(self, player, item)
            player.update_ht()

            quest.favor -= cost
            quest.upgrades += 1
            self.add_event(
                "PLAY_SOUND",
                {"sound": "EVOKE", "x": player.pos.x, "y": player.pos.y},
                floor_id=floor.floor_id,
            )
            result_extra = {"item": item.id, "level": item.level, "cost": cost}

        elif action == "smith":
            cost = 2000
            if quest.favor < cost or quest.smith_pending or not quest.smith_rewards:
                self._emit_blacksmith_dialogue(player, npc, is_intro=False)
                return
            quest.favor -= cost
            quest.smiths += 1
            quest.smith_pending = True
            result_extra = {"cost": cost}

        elif action == "smith_choose":
            if not quest.smith_pending or not quest.smith_rewards:
                self._emit_blacksmith_dialogue(player, npc, is_intro=False)
                return
            if choice_index is None or not (0 <= choice_index < len(quest.smith_rewards)):
                return
            entry = quest.smith_rewards[choice_index]
            item = _materialize_smith_reward(
                entry,
                enchant=quest.smith_enchant,
                glyph=quest.smith_glyph,
            )
            self._give_item_or_drop(player, floor, item)
            quest.smith_pending = False
            quest.smith_rewards = None
            self.add_event(
                "PLAY_SOUND",
                {"sound": "EVOKE", "x": player.pos.x, "y": player.pos.y},
                floor_id=floor.floor_id,
            )
            result_extra = {
                "item": item.id,
                "item_name": item.name,
                "choice_index": choice_index,
            }

        elif action == "cashout":
            if quest.favor <= 0:
                self._emit_blacksmith_dialogue(player, npc, is_intro=False)
                return
            payout = quest.favor
            player.gold += payout
            player.gold_collected += payout
            quest.favor = 0
            self.add_event(
                "PLAY_SOUND",
                {"sound": "GOLD", "x": player.pos.x, "y": player.pos.y},
                floor_id=floor.floor_id,
            )
            result_extra = {"gold": payout}

        else:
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
