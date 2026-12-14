# Copyright (C) 2026 ArtemNikov
#
from __future__ import annotations

import math
import uuid as _uuid
import random as _random
from typing import Annotated, Any, ClassVar, Literal, Optional, List, Dict, Tuple, Union, Set, TYPE_CHECKING

if TYPE_CHECKING:
    from app.engine.game.movement.controller import PlayerMovementController

from pydantic import BaseModel, Field, PrivateAttr, computed_field, model_validator, SerializeAsAny

from app.engine.entities.buffs import Buff, add_buff, remove_buff, get_buff, is_immobilized, fold_buffs
from app.engine.game.constants import (
    BLACKSMITH_QUEST_HIT_SCORE_PENALTY,
    PERMANENT_BUFF_DURATION,
    SWORD_DANCE_SPEED_BONUS,
)
from app.engine.entities.subclasses import SubclassInfo, TalentInfo, Subclass
from app.engine.entities.talent_list import ReplacementMap, TalentList, TalentPoints
from app.engine.entities.weapons.weapon_defs import WEAPON_DEFS

from app.engine.entities.degrade import degraded_level
from app.engine.entities.base import *  # noqa: F401,F403
from app.engine.entities.items.equip import *
from app.engine.entities.wands import *
from app.engine.entities.items.potions import *
from app.engine.entities.items.scrolls import *
from app.engine.entities.items.consumables import *
from app.engine.entities.items.artifacts import *
from app.engine.entities.items.union import *


QUICKSLOT_SIZE = 6


class QuickSlotEntry(BaseModel):
    item_id: Optional[str] = None
    is_placeholder: bool = False
    placeholder_kind: Optional[str] = None  # re-bind target when a like item returns


class QuickSlot(BaseModel):
    slots: List[QuickSlotEntry] = Field(
        default_factory=lambda: [QuickSlotEntry() for _ in range(QUICKSLOT_SIZE)]
    )

    def index_of(self, item_id: str) -> int:
        return next((i for i, s in enumerate(self.slots) if s.item_id == item_id), -1)

    def clear_item(self, item_id: str) -> None:
        for s in self.slots:
            if s.item_id == item_id:
                s.item_id = None
                s.is_placeholder = False
                s.placeholder_kind = None

    def set_slot(self, index: int, item: "ItemBase") -> None:
        if not (0 <= index < len(self.slots)):
            return
        self.clear_item(item.id)
        self.slots[index] = QuickSlotEntry(item_id=item.id)

    def convert_to_placeholder(self, item: "ItemBase") -> None:
        # Stackable depleted: keep the slot reserved by kind (SPD placeholders).
        for s in self.slots:
            if s.item_id == item.id:
                s.item_id = None
                s.is_placeholder = True
                s.placeholder_kind = item.kind

    def replace_placeholder(self, item: "ItemBase") -> None:
        for s in self.slots:
            if s.is_placeholder and s.placeholder_kind == item.kind:
                s.item_id = item.id
                s.is_placeholder = False
                s.placeholder_kind = None
                return

    def fill_empty(self, item: "ItemBase") -> bool:
        """Assign item to the first empty quickslot. Returns True if assigned."""
        for i, s in enumerate(self.slots):
            if s.item_id is None and not s.is_placeholder:
                self.slots[i] = QuickSlotEntry(item_id=item.id)
                return True
        return False


# --- belongings ------------------------------------------------------------
class WarpBeaconPlacement(BaseModel):
    """SPD `WarpBeacon.WarpBeaconTracker`: where a Mage's beacon stands."""

    x: int
    y: int
    floor_id: int


class Belongings(BaseModel):
    backpack: Bag = Field(default_factory=lambda: Bag(id="backpack", name="Backpack"))
    weapon: Optional[AnyItem] = None
    armor: Optional[AnyItem] = None
    artifact: Optional[AnyItem] = None
    misc: Optional[AnyItem] = None
    ring: Optional[AnyItem] = None
    secondary_weapon: Optional[AnyItem] = None

    _EQUIP_SLOT_NAMES = ("weapon", "armor", "artifact", "misc", "ring", "secondary_weapon")
    _ability_weapon: Optional[Any] = PrivateAttr(default=None)
    _borrowed_id: Optional[str] = PrivateAttr(default=None)

    def attacking_weapon(self) -> Optional["ItemBase"]:
        """SPD `Belongings.attackingWeapon`: the weapon whose ability is in use, else the wielded one."""
        return self._ability_weapon if self._ability_weapon is not None else self.weapon

    def equipped_slots(self) -> List[Optional["ItemBase"]]:
        return [self.weapon, self.armor, self.artifact, self.misc, self.ring, self.secondary_weapon]

    def is_equipped(self, item_id: str) -> bool:
        """Whether `item_id` is worn; the artifact Trinity's Spirit Form borrows counts as worn while it acts."""
        return item_id == self._borrowed_id or any(s is not None and s.id == item_id for s in self.equipped_slots())

    def find_equipped_slot(self, item_id: str) -> Optional[str]:
        """Name of whichever equip slot holds `item_id`, or None."""
        for slot in self._EQUIP_SLOT_NAMES:
            cur = getattr(self, slot)
            if cur is not None and cur.id == item_id:
                return slot
        return None

    def all_items(self):
        for s in self.equipped_slots():
            if s is not None:
                yield s
        if isinstance(self.weapon, Staff) and self.weapon.imbued_wand is not None:
            yield self.weapon.imbued_wand
        yield from self._iter_bag(self.backpack)

    def _iter_bag(self, bag: "Bag"):
        for it in bag.items:
            yield it
            if isinstance(it, Bag):
                yield from self._iter_bag(it)

    def get_item(self, item_id: str) -> Optional["ItemBase"]:
        for s in self.equipped_slots():
            if s is not None and s.id == item_id:
                return s
        return self.backpack.find(item_id)

    def slot_name_for(self, item: "ItemBase") -> Optional[str]:
        if isinstance(item, KindOfWeapon):
            return "weapon"
        if isinstance(item, Armor):
            return "armor"
        if isinstance(item, Ring):
            return "ring"
        if isinstance(item, Artifact):
            return "artifact"
        if isinstance(item, KindofMisc):
            return "misc"
        return None


Bag.model_rebuild()
Belongings.model_rebuild()


class Difficulty:
    # Internal ids are unchanged from their original meaning, but the UI now
    # displays NORMAL as "Medium" and HARD as "Normal" -- only the label
    # moved, not the difficulty progression (easy < normal < hard) or the
    # mob-AI aggression tiers keyed off these same values.
    EASY = "easy"
    NORMAL = "normal"
    HARD = "hard"


class CharacterClass:
    WARRIOR = "warrior"
    MAGE = "mage"
    ROGUE = "rogue"
    HUNTRESS = "huntress"
    DUELIST = "duelist"
    CLERIC = "cleric"
    GNOLL = "gnoll"
    SKELETON = "skeleton"
    THIEF = "thief"
    RAT = "rat"
    NECROMANCER = "necromancer"


class IconTint(BaseModel):
    # noosa Visual colour transform applied to a buff icon: out = tex*m + a
    # (SPD Buff.tintIcon -> hardlight / brightness / tint / invert).
    rm: float = 1.0
    gm: float = 1.0
    bm: float = 1.0
    ra: float = 0.0
    ga: float = 0.0
    ba: float = 0.0


class EffectDescPart(BaseModel):
    # One Messages.get(this, key, args...) piece of a SPD Buff.desc(), joined
    # to the previous piece with `sep`.
    key: str = "desc"
    args: List[Union[str, int, float]] = Field(default_factory=list)
    sep: str = ""


class Effect(BaseModel):
    # A generic active buff/debuff, mirroring SPD's Buff + BuffIndicator. `icon`
    # is the index into the buffs.png icon sheet (see BuffIndicator constants).
    key: str
    name: str
    icon: int
    remaining: float = 0.0
    duration: float = 0.0
    level: Optional[int] = None
    # SPD Buff.iconFadePercent (0..1), iconTextDisplay, tintIcon and buffType.
    fade: float = 0.0
    text: str = ""
    tint: Optional[IconTint] = None
    kind: str = "neutral"
    # SPD message namespace, the name() message key, and the desc() pieces.
    msg: str = ""
    name_key: str = "name"
    desc: List[EffectDescPart] = Field(default_factory=list)

class DropEntry(BaseModel):
    item_kind: str
    chance: float
    max_global: int = 0
    decay_key: Optional[str] = None  # SPD Dungeon.LimitedDrops: each drop makes the next 3x rarer

class WeightedCountDrop(BaseModel):
    # Mirrors SPD's Random.chances({...}) weighted pick: weights[i] is the
    # relative weight of dropping (base_count + i) copies of item_kind.
    item_kind: str
    weights: List[float]
    base_count: int = 0
    max_global: int = 0

class Mob(Entity):
    type: str = EntityType.MOB
    faction: str = Faction.DUNGEON
    mob_type: Optional[str] = None

    # Demon/undead keywords used to flag unholy mobs (Cleric holy spells deal
    # max damage against them). Matched against mob_type and name (each mob
    # class sets `name`; generic `Mob(...)` holders may set either).
    UNHOLY_KEYWORDS: ClassVar[frozenset] = frozenset({
        "skeleton", "wraith", "succubus", "demon", "eye", "scorpio",
        "ghoul", "zombie", "necromancer", "vampire", "ghost",
    })

    @property
    def is_unholy(self) -> bool:
        mob_kind = (self.mob_type or "").lower()
        mob_name = (self.name or "").lower()
        return any(k in mob_kind or k in mob_name for k in self.UNHOLY_KEYWORDS)
    ai_state: str = "idle"
    target_id: Optional[str] = None
    split_death: bool = Field(default=False, exclude=True)
    difficulty: str = Difficulty.NORMAL
    exp: int = 1
    loot_table: List[DropEntry] = Field(default_factory=list)
    weighted_drops: List[WeightedCountDrop] = Field(default_factory=list)
    flying: bool = False
    properties: List[str] = Field(default_factory=list)
    attack_range: int = 1
    # Generic-AI attack rules (game/mob_ai_movement.py): melee reach in
    # tiles (SPD Mob.canAttack is adjacent-only), whether a ranged mob stands
    # its ground while its ability has a target, and whether a ported act()
    # performs every attack itself so the generic AI only moves the mob.
    melee_reach: ClassVar[int] = 1
    holds_at_range: ClassVar[bool] = False
    owns_attacks: ClassVar[bool] = False
    # Attack speed is an independent property from movement `speed` (mirrors SPD,
    # where a mob's attackDelay and moveSpeed are separate). Baselined to the
    # player's standard weapon cadence so a basic mob trades blow-for-blow rather
    # than landing several hits between player swings. Faster movers (e.g. Crab,
    # speed=2.0) still chase quicker but attack at this normal rate.
    attack_cooldown: float = 3.0
    # Delay before a mob's FIRST strike after reaching its target, so the player
    # gets a beat to react on contact rather than being hit instantly. `engaged`
    # is runtime state tracking whether the mob is currently in attack range (used
    # to arm the windup once per engagement); see GameInstance.update_tick.
    aggro_windup: float = 1.0
    engaged: bool = False
    # Last known position of the mob's target. When the target goes invisible,
    # the mob moves toward this position before degrading to wandering (mirrors
    # SPD's HUNTING state where the mob paths to the last-seen cell).
    last_known_target_pos: Optional[Position] = None
    # Summoned ally (e.g. Rogue's Shadow Clone): the owning player's id and the
    # remaining real-time lifespan in seconds (0 = permanent until killed).
    owner_id: Optional[str] = None
    summon_lifespan: float = 0.0
    # SPD Mob.aggro(Char): when set, the mob prioritises chasing this specific
    # entity over scanning for the nearest player. Cleared when the target dies
    # or leaves the floor.
    aggro_target_id: Optional[str] = None
    # Surprise-attack windows per player id (real-time timestamps). When the
    # mob loses LOS on a player and that player reappears in its FOV, the
    # player's attacks surprise the mob for SURPRISE_WINDOW_SECONDS. Server-
    # internal: excluded from client serialization.
    surprise_windows: Dict[str, float] = Field(default_factory=dict, exclude=True)
    # Last tick's per-player LOS state, used to detect the lost→reacquired
    # transition that arms the surprise window above.
    los_prev_seen: Dict[str, bool] = Field(default_factory=dict, exclude=True)
    # SPD Mob.enemySeen: whether this mob has seen the player on its turn.
    # In turn-based mode, surprise attacks succeed whenever enemy_seen is False.
    enemy_seen: Dict[str, bool] = Field(default_factory=dict, exclude=True)
    # SPD Actor time for mobs whose act() is ported once per SPD turn (see
    # game/spd_act_clock.py): turns until the next act, whether the last act
    # spent its time on an attack/ability (blocking the generic movement AI),
    # the delay SPD's GameScene.add(mob, delay) imposes before the first act,
    # and the time the last act spent, for the turn-room scheduler.
    act_cooldown: float = Field(default=0.0, exclude=True)
    act_blocking: bool = Field(default=False, exclude=True)
    spawn_delay: float = Field(default=0.0, exclude=True)
    act_spent: Optional[float] = Field(default=None, exclude=True)
    # SPD AscensionChallenge on mobs: `asc_seen` latches on the first tick
    # (Mob.onAdd firstAdded), `asc_mod` caches statModifier once the curse is
    # active, `asc_haste` is enemySpeedModifier's stack condition.
    asc_seen: bool = Field(default=False, exclude=True)
    asc_applied: bool = Field(default=False, exclude=True)
    asc_mod: float = Field(default=1.0, exclude=True)
    asc_haste: bool = Field(default=False, exclude=True)

    def die(self, attacker=None, floor_mobs=None, tile_x=0, tile_y=0, players=None):
        pass

    pickaxe_only: ClassVar[bool] = False
    custom_ai: ClassVar[bool] = False
    surprisable: ClassVar[bool] = True
    passable_tiles: ClassVar[frozenset] = frozenset()

    def run_ai(self, game, floor, floor_id: int) -> None:
        pass

    def on_enter_tile(self, game, floor, floor_id: int) -> None:
        pass

    def on_crystal_shatter(self, game, x: int, y: int) -> None:
        pass

    def on_death_world(self, game, floor, floor_id: int) -> None:
        pass

    def on_spire_roused(self, game, spire_cell, dist_map, player) -> None:
        pass

    def on_spire_death(self, game, floor, floor_id: int) -> None:
        pass

    def delegated_weapon(self):
        """The owner's weapon whose enchantment procs through this ally's
        hits (SPD `MirrorImage.attackProc`)."""
        return getattr(self, "_owner_weapon", None)

def hurt_warning_sound(damage_dealt: int, post_hp: int, max_hp: int) -> Optional[str]:
    """SPD Hero.damage(): picks between the low-health warning sound and the
    louder critical one based on a "flash intensity" combining how much of
    current HP was just lost and how little HP remains. Audio-only port —
    SPD also flashes the screen red at the same intensity; not replicated here.
    """
    if damage_dealt <= 0 or post_hp <= 0 or max_hp <= 0:
        return None
    pre_hp = post_hp + damage_dealt
    percent_dmg = damage_dealt / pre_hp
    percent_hp = post_hp / max_hp
    flash_intensity = 0.25 * percent_dmg * percent_dmg / percent_hp
    if flash_intensity < 0.05:
        return None
    return "HEALTH_CRITICAL" if flash_intensity >= 1 / 6 else "HEALTH_WARN"


class Player(Entity):
    type: str = EntityType.PLAYER
    faction: str = Faction.PLAYER
    class_type: str = CharacterClass.WARRIOR # Default
    _equip_weapon_slot: Optional[str] = PrivateAttr(default=None)
    experience: int = 0
    level: int = 1
    active_effects: List[Effect] = []
    floor_id: int = 1
    strength: int = 10
    belongings: Belongings = Field(default_factory=Belongings)
    quickslot: QuickSlot = Field(default_factory=QuickSlot)
    # Keys never enter the bag (mirrors SPD's Notes-based key tracking) — see
    # add_key/key_count/remove_key.
    keys: List[KeyRecord] = Field(default_factory=list)
    # Guide pages: list of discovered Adventurer's Guide page IDs (SPD
    # Document.ADVENTURERS_GUIDE). Pages are granted on first floor visits
    # and when picking up Guide Page floor items.
    guide_pages: List[str] = Field(default_factory=list)
    # Potion/scroll/ring kinds this hero has personally identified this run
    # (SPD Hero's per-run item knowledge). The party-shared superset lives on
    # GameInstance.identified_kinds; this drives what each player is *shown*
    # (masked until discovered by them).
    discovered_kinds: Set[str] = Field(default_factory=set)
    gold: int = 0
    # SPD Statistics.goldCollected (score input): every gold pile picked up.
    gold_collected: int = 0
    energy: int = 0
    websocket_id: Optional[str] = None
    is_downed: bool = False
    death_processed: bool = False
    # SPD Hero.Doom cause flavour (mirrors Chasm implementing Hero.Doom). Set by
    # chasm-fall damage so the death screen can show "You fell to death..." and
    # the DEATH event can carry death_cause. Cleared on resurrect.
    death_cause: Optional[str] = None
    # True when the player died with an unblessed ankh and is awaiting the
    # ANKH_CHOICE message to select 2 items to keep.
    pending_ankh: bool = False
    # True while the hero's WS is disconnected (grace window before reap kills
    # them) -- non-solid ghost: skipped by collision/AI targeting, "(AFK)" tag
    # shown above their head client-side.
    is_afk: bool = False
    # Easy-mode respawn counters. `respawns_used` ticks up each time this hero
    # accepts an easy-mode resurrection (cap 3). `witnessed_respawns` ticks up
    # for every *other* player's resurrection witnessed on the same run -- both
    # feed score penalties in _score_breakdown.
    respawns_used: int = 0
    witnessed_respawns: int = 0
    kills_count: int = 0
    floors_explored: int = 1
    # Over-time healing, mirroring SPD's Healing buff. Each application heals
    # `heal_pct_per_tick` of the remaining `heal_left` (plus a flat amount), with a
    # minimum of 1, until exhausted. `heal_cooldown` throttles applications so heals
    # land at a readable cadence rather than every 20Hz tick.
    heal_left: float = 0.0
    heal_pct_per_tick: float = 0.0
    heal_flat_per_tick: float = 0.0
    heal_cooldown: float = 0.0
    # Elixir of Aquatic Rejuvenation healing pool (SPD AquaHealing buff): heals
    # max(1, maxHP/50) per turn while standing in water, until exhausted.
    aqua_heal_left: float = 0.0
    # SPD LockedFloor buff: present while a sealed boss arena (e.g. Goo's) is
    # active. None when absent; while set, passive regen is paused once it
    # drops below 1 — boss damage taken adds time (capped 50), boss healing
    # removes it. Can go negative; only cleared explicitly on unseal.
    locked_floor_left: Optional[float] = None
    # Set by movement.py's move_entity when a player's deliberate step lands
    # on a CHASM tile; cleared unconditionally on every other move_entity
    # call for that player, or once confirm_chasm_fall consumes it.
    pending_chasm_fall: Optional[Tuple[int, int]] = None
    # Set by terrain_effects when a Warden steps on a Fadeleaf plant (SPD
    # Fadeleaf warden path): consumed by movement.move_entity which performs
    # the actual transition up one depth like a STAIRS_UP step.
    pending_ascend: bool = False
    # SPD HallsBossLevel.activateTransition: the Amulet holder stepped on the
    # depth-25 entrance and is being asked whether to start the ascent.
    target_id: Optional[str] = Field(default=None, exclude=True)
    recalled_stones: Dict[str, Any] = Field(default_factory=dict, exclude=True)
    spirit_toolkit: Optional[Any] = Field(default=None, exclude=True)
    spirit_toolkit_pos: Optional[Any] = Field(default=None, exclude=True)
    intuition_first_use_now: bool = Field(default=False, exclude=True)
    pending_amulet_ascent: bool = Field(default=False, exclude=True)
    action_until: float = 0.0
    # Hold Fast (warrior T3): ticks since the player last moved.
    stationary_ticks: int = 0
    is_admin: bool = False

    _movement_controller: Optional[PlayerMovementController] = None

    # Runtime-only scratch counters. Leading-underscore attributes are pydantic
    # private attrs: settable and gettable, but never emitted by model_dump(),
    # so they stay out of the wire contract. Real-time mode drives them from the
    # per-tick is_turn accumulator; turn-based rooms drive them from the
    # scheduler instead.
    _turn_accum: float = 0.0
    _cc_turns: int = 0
    # Set by the turn-based scheduler around an action, so the per-turn
    # mechanics in turn/world.py know whether this turn included a step. The
    # real-time path derives the same signal from player.movement.is_active().
    _moved_this_turn: bool = False
    # Set when Levitation is removed off its timer, so the next upkeep lands the hero.
    _levitation_landing_pending: bool = False

    @property
    def flying(self) -> bool:
        """`Char.flying`: only `Levitation` lifts a hero off the ground."""
        return self.has_buff("levitation")

    @property
    def is_active(self) -> bool:
        """True if the player is alive, not downed, and not AFK."""
        return self.is_alive and not self.is_downed and not self.is_afk

    @property
    def movement(self) -> PlayerMovementController:
        if self._movement_controller is None:
            from app.engine.game.movement.controller import PlayerMovementController
            self._movement_controller = PlayerMovementController(self.id)
        return self._movement_controller

    @property
    def step_queue(self):
        return self.movement.step_queue

    @step_queue.setter
    def step_queue(self, val):
        from collections import deque
        from app.engine.game.movement.controller import MovementStep
        if isinstance(val, deque):
            self.movement.step_queue = val
        else:
            self.movement.step_queue = deque(
                [s if isinstance(s, MovementStep) else MovementStep(seq=s[0], dx=s[1], dy=s[2]) for s in val]
            )

    @property
    def last_processed_seq(self) -> int:
        return self.movement.last_processed_seq

    @last_processed_seq.setter
    def last_processed_seq(self, val: int):
        self.movement.last_processed_seq = val

    def reset_move_cooldown(self) -> None:
        """Reset the movement cooldown to allow immediate movement."""
        self.movement._cooldown_until = 0.0

    @property
    def move_intent(self) -> Optional[Tuple[int, int]]:
        return self.movement.move_intent

    @move_intent.setter
    def move_intent(self, val: Optional[Tuple[int, int]]):
        self.movement.move_intent = val

    @property
    def initial_step_pending(self) -> bool:
        return self.movement.initial_step_pending

    @initial_step_pending.setter
    def initial_step_pending(self, val: bool):
        self.movement.initial_step_pending = val

    @property
    def last_auto_move_time(self) -> float:
        return self.movement.last_auto_move_time

    @last_auto_move_time.setter
    def last_auto_move_time(self, val: float):
        self.movement.last_auto_move_time = val

    @property
    def path_queue(self) -> List[Tuple[int, int]]:
        return list(self.movement.path_queue)

    @path_queue.setter
    def path_queue(self, val):
        from collections import deque
        self.movement.path_queue = deque(val)

    @property
    def path_blocked_ticks(self) -> int:
        return self.movement.path_blocked_ticks

    @path_blocked_ticks.setter
    def path_blocked_ticks(self, val: int):
        self.movement.path_blocked_ticks = val

    # Subclass and talents
    subclass_info: SubclassInfo = Field(default_factory=SubclassInfo)

    # Last action type (for followup strike tracking)
    _last_action: str = ""

    prismatic_hp: float = 0.0  # SPD PrismaticGuard.HP
    # SPD ScrollOfChallenge.ChallengeArena.arenaPositions (server-only).
    challenge_arena_cells: Set[Tuple[int, int]] = Field(default_factory=set, exclude=True)
    challenge_arena_floor: int = Field(default=0, exclude=True)
    # Ring of Wealth bonus drop counters (SPD TriesToDropTracker / DropsToEquipTracker): unset until the
    # ring first drops, then kept for the whole run.
    _wealth_tries_to_drop: Optional[float] = None
    _wealth_drops_to_equip: Optional[float] = None

    # Armor ability charge (0–100, shared resource for Leap/Shockwave/Endure)
    armor_charge: float = 0.0

    # Armor ability selected by player (Leap/Shockwave/Endure), set via talent
    armor_ability: str = ""

    # Mage Warp Beacon: each Mage owns at most one beacon (SPD WarpBeaconTracker).
    warp_beacon: Optional[WarpBeaconPlacement] = None

    # Unlock gates (SPD: Tengu's Mask / Kings Crown grant the choice, not level).
    # Worn = the item was consumed and the choice window is open; cleared once
    # the corresponding choice is made.
    _tengu_mask_worn: bool = False
    _kings_crown_worn: bool = False

    _talent_list: Optional[TalentList] = None
    _talent_key: Tuple[Any, ...] = ()

    _pending_seal: Optional[Dict[str, Any]] = None
    _pending_metamorph: Optional[Dict[str, Any]] = None
    _pending_divine_inspiration: Optional[Dict[str, Any]] = None

    # Hunger: 0=full, 300=hungry warning, 450=starving (takes damage)
    hunger: float = 0.0

    # --- Duelist --------------------------------------------------------------
    # Weapon charges, Monk energy, Swift Equip and the rest of the Duelist's
    # state live in her buffs (game/buff_types/duelist.py); these are views.
    @computed_field
    @property
    def weapon_charge(self) -> float:
        """The Charger's charges plus its partial charge (SPD `MeleeWeapon.Charger`)."""
        from app.engine.game.buff_types.duelist import charge_total
        return charge_total(self)

    @computed_field
    @property
    def finisher_ready(self) -> bool:
        from app.engine.game.buff_types.duelist import charge_total
        return charge_total(self) >= 1.0

    @computed_field
    @property
    def monk_energy(self) -> float:
        """The Monk's energy (SPD `MonkEnergy.energy`)."""
        from app.engine.game.buff_types.duelist import monk_energy_value
        return monk_energy_value(self)

    @computed_field
    @property
    def monk_cooldown(self) -> int:
        buff = self.buffs.get("monk_energy")
        return buff.state.cooldown if buff is not None else 0

    @computed_field
    @property
    def brawler_stance(self) -> bool:
        """Whether Brawler's Stance is active (SPD `RingOfForce.BrawlersStance.active`)."""
        buff = self.buffs.get("brawlers_stance")
        return buff is not None and buff.state.active

    @computed_field
    @property
    def patient_strike_ready(self) -> bool:
        return self.buffs.get("patient_strike_tracker") is not None

    def get_max_weapon_charges(self) -> int:
        """SPD `Charger.chargeCap`."""
        from app.engine.game.buff_types.duelist import charge_cap
        return charge_cap(self)

    def get_max_monk_energy(self) -> int:
        """SPD `MonkEnergy.energyCap`."""
        from app.engine.game.buff_types.duelist import energy_cap
        return energy_cap(self)

    def is_monk_empowered(self) -> bool:
        from app.engine.game.buff_types.duelist import abilities_empowered
        return abilities_empowered(self)

    # --- Cleric ---------------------------------------------------------------
    cleric_quick_spell: Optional[str] = None
    item_types_discovered: Set[str] = Field(default_factory=set)
    _has_active_wall: Optional[int] = None

    def get_holy_tome(self):
        """SPD `belongings.getItem(HolyTome.class)`: the tome the hero carries."""
        from app.engine.entities.items.artifacts import HolyTome
        return next((it for it in self.belongings.all_items() if isinstance(it, HolyTome)), None)

    @property
    def talent_info(self):
        return self.subclass_info.talent_info

    @property
    def talents(self) -> TalentList:
        """SPD `Hero.talents`: the hero's tree and points, indexed by hook.
        Rebuilt whenever the class, subclass, armor ability, metamorphosis
        replacements or any talent's points change."""
        info = self.subclass_info
        ti = info.talent_info
        points = ti.talents
        if type(points) is not TalentPoints:
            points = TalentPoints(points)
            object.__setattr__(ti, "talents", points)
        repl = info.metamorphed_talents
        if type(repl) is not ReplacementMap:
            repl = ReplacementMap(repl)
            object.__setattr__(info, "metamorphed_talents", repl)
        key = (points, points.version, repl, repl.version,
               info.subclass, self.armor_ability, self.class_type)
        cached = self._talent_key
        tl = self._talent_list
        if (tl is None or tl.hero is not self or cached[0] is not points
                or cached[1] != key[1] or cached[2] is not repl or cached[3:] != key[3:]):
            tl = TalentList.for_hero(self, self.class_type, info.subclass,
                                     self.armor_ability, repl, points)
            self._talent_list = tl
            self._talent_key = key
        return tl

    # Backward-compat views over Belongings so existing engine/UI code and the
    # current front-end snapshot keep working until the SPD-style UI lands.
    # `inventory` returns the live backpack list, so .append/.pop/.remove still
    # mutate the real store; rebind sites (= []) were migrated to belongings.
    @computed_field
    @property
    def berserk_power(self) -> float:
        """The Berserker's rage while it can still be spent (SPD `Berserk.power`)."""
        buff = self.buffs.get("berserk")
        return buff.state.power if buff is not None and buff.state.mode == "normal" else 0.0

    @computed_field
    @property
    def prep_turns(self) -> int:
        """Turns the Assassin has stayed invisible (SPD `Preparation.turnsInvis`)."""
        from app.engine.game.buff_types.rogue import preparation_turns
        return preparation_turns(self)

    @computed_field
    @property
    def momentum_stacks(self) -> int:
        """The Freerunner's stacks, ready to spend (SPD `Momentum.momentumStacks`)."""
        buff = self.buffs.get("momentum")
        return buff.state.stacks if buff is not None else 0

    @computed_field
    @property
    def snipers_mark_action(self) -> Optional[str]:
        """The special shot a Sniper's Mark offers, by the Spirit Bow's augment (SPD `SnipersMark.actionName`)."""
        from app.engine.game.sniper import spirit_bow
        bow = spirit_bow(self) if self.buffs.get("snipers_mark") is not None else None
        if bow is None:
            return None
        return {"speed": "volley", "damage": "sniper"}.get(bow.augment, "snapshot")

    @computed_field
    @property
    def combo_count(self) -> int:
        """The Gladiator's running combo (SPD `Combo.getComboCount`)."""
        buff = self.buffs.get("combo")
        return buff.state.count if buff is not None else 0

    @computed_field
    @property
    def inventory(self) -> List[AnyItem]:
        return self.belongings.backpack.items

    @computed_field
    @property
    def equipped_weapon(self) -> Optional[AnyItem]:
        return self.belongings.weapon

    @computed_field
    @property
    def equipped_wearable(self) -> Optional[AnyItem]:
        return self.belongings.armor

    def on_crystal_wave_hit(self, game) -> None:
        from app.engine.game.run_score import QUEST_BLACKSMITH
        game.add_quest_score(QUEST_BLACKSMITH, BLACKSMITH_QUEST_HIT_SCORE_PENALTY)

    def take_damage(self, amount: int, is_split_damage: bool = False):
        if self.is_admin:
            return 0
        if self.is_downed:
            return 0
        amount = self.buff_damage(amount, is_split_damage)
        if amount is None:
            return 0

        # Shield absorption (SPD ShieldBuff.processDamage): shields absorb
        # damage before it reaches HP, by priority (highest first).
        amount, broken = self.process_shields(amount)
        if broken:
            self.talents.fire("on_shield_broken")

        # Duel mode damage tracking for Invigorating Victory
        duel = self.buffs.get("duel_participant")
        if duel is not None:
            duel.state.taken_dmg += amount

        self.hp -= amount
        if self.hp <= 0:
            self.settle_death()
        return max(0, amount)

    def settle_death(self) -> None:
        """SPD `Hero.isAlive` at 0 HP: only a running Berserk keeps the hero up."""
        if self.hp > 0 or not self.is_alive:
            return
        self.hp = 0
        for _p, _s, bt, buff in tuple(self.buffs.hooked("berserking")):
            if bt.berserking(self, buff):
                return
        self.is_downed = True
        self.is_alive = False

    def get_total_attack(self) -> int:
        w = self.belongings.weapon
        bonus = w.damage if isinstance(w, KindOfWeapon) else 0
        return self.attack + bonus

    def get_effective_weapon_level(self, weapon: Optional[KindOfWeapon]) -> int:
        """SPD `MeleeWeapon.buffedLvl`: the weapon's level under Degrade, as Twin Upgrades raises it."""
        if weapon is None:
            return 0
        lvl = degraded_level(weapon, getattr(weapon, "level", 0))
        belongings = self.belongings
        if weapon is belongings.weapon:
            other = belongings.secondary_weapon
        elif weapon is belongings.secondary_weapon:
            other = belongings.weapon
        else:
            return lvl
        return self.talents.fold("weapon_buffed_lvl", lvl, weapon, other)

    def _brawler_stance(self):
        buff = self.buffs.get("brawlers_stance")
        return buff if buff is not None and buff.state.active else None

    def fighting_unarmed(self) -> bool:
        """SPD `RingOfForce.fightingUnarmed`: bare hands, a Monk's unarmed ability, or
        Brawler's Stance with a Ring of Force worn (the stance lapses without one)."""
        if self.belongings.attacking_weapon() is None or self.has_buff("unarmed_ability_tracker"):
            return True
        if self.belongings._ability_weapon is not None:
            return False
        stance = self._brawler_stance()
        if stance is None:
            return False
        from app.engine.entities.rings.ring_mechanics import using_force
        if not using_force(self):
            stance.state.active = False
            return False
        return True

    def unarmed_gets_weapon_enchantment(self) -> bool:
        """SPD `RingOfForce.unarmedGetsWeaponEnchantment`."""
        if self.belongings.attacking_weapon() is None:
            return False
        if self.has_buff("unarmed_ability_tracker"):
            return self.has_buff("flurry_empower_tracker")
        return self._brawler_stance() is not None

    def unarmed_gets_weapon_augment(self) -> bool:
        """SPD `RingOfForce.unarmedGetsWeaponAugment`."""
        if self.belongings.attacking_weapon() is None or self.has_buff("unarmed_ability_tracker"):
            return False
        return self._brawler_stance() is not None

    def melee_reach(self) -> int:
        """SPD `MeleeWeapon.reachFactor`: unarmed strikes reach 1, plus Projecting if the weapon's enchantment applies."""
        weapon = self.belongings.attacking_weapon()
        if weapon is None:
            reach = 1
        elif self.fighting_unarmed():
            if not self.unarmed_gets_weapon_enchantment():
                return 1
            reach = 1 + (1 if getattr(weapon, "enchantment", None) == "projecting" else 0)
        else:
            reach = weapon.get_reach()
        return fold_buffs(self, "melee_reach", reach)

    def _unarmed_range(self) -> Tuple[int, int]:
        """SPD `RingOfForce.damageRoll`: the ring's damage (plus Brawler's Stance), or 1 to STR-8 without one."""
        from app.engine.entities.rings.ring_mechanics import brawler_damage_bonus, force_damage_range, using_force
        if using_force(self) and not self.has_buff("unarmed_ability_tracker"):
            lo, hi = force_damage_range(self)
            if self._brawler_stance() is not None:
                bonus = brawler_damage_bonus(self)
                return lo + bonus, hi + bonus
            return lo, hi
        return 1, max(self.get_effective_strength() - 8, 1)

    def get_damage_min(self) -> int:
        if self.fighting_unarmed():
            return self._unarmed_range()[0]
        w = self.belongings.attacking_weapon()
        if isinstance(w, MeleeWeapon):
            return w.dmg_min(self.get_effective_weapon_level(w))
        elif isinstance(w, KindOfWeapon):
            return w.damage
        return self.damage_min

    def get_damage_max(self) -> int:
        if self.fighting_unarmed():
            return self._unarmed_range()[1]
        w = self.belongings.attacking_weapon()
        if isinstance(w, MeleeWeapon):
            return w.dmg_max(self.get_effective_weapon_level(w))
        elif isinstance(w, KindOfWeapon):
            return w.damage
        return self.damage_max

    def get_surprise_damage_floor(self) -> float:
        w = self.belongings.attacking_weapon()
        if isinstance(w, KindOfWeapon) and not self.fighting_unarmed():
            return w.surprise_damage_floor
        return 0.0

    def appearance_class(self) -> str:
        """HeroSprite class shown for this hero: a HeroDisguise's class while
        it lasts, else the real one."""
        disguise = get_buff(self.buffs, "disguise")
        return disguise.source_id if disguise is not None and disguise.source_id else self.class_type

    def get_effective_strength(self) -> int:
        """Strongman (warrior T3): effective STR = STR * (1 + 0.03 + 0.05*pts).
        Ring of Might: +ring_bonus (unbuffed)."""
        base = self.strength + self.talents.fold("strength", 0, self.strength)
        from app.engine.entities.rings import might_str_bonus
        base += might_str_bonus(self)
        # SPD Hero.STR: + AdrenalineSurge.boost (one point lost per interval).
        from app.engine.game.barkskin import decaying_level
        base += decaying_level(self, "adrenaline_surge")
        return base

    def get_total_shield(self) -> int:
        """Total shielding from all active shield entries (SPD shielding())."""
        return sum(s.amount for s in self.shields)

    def get_broken_seal_max_shield(self) -> int:
        """SPD `WarriorShield.maxShield`: the affixed seal's shield on the
        equipped armor (3 + 2 per armor tier), as Iron Will changes it."""
        shield = 0
        armor = self.belongings.armor
        if isinstance(armor, Armor) and armor.seal is not None:
            shield = armor.seal.max_shield(armor.tier)
        return self.talents.fold("seal_max_shield", shield)

    def _weapon_dr_bonus(self) -> int:
        w = self.belongings.weapon
        if isinstance(w, KindOfWeapon) and not self.fighting_unarmed():
            return w.dr_bonus_base + w.dr_bonus_per_lvl * degraded_level(w, w.level)
        return 0

    def get_dr_min(self) -> int:
        bonus_min = self._weapon_dr_bonus()
        a = self.belongings.armor
        if a is not None and isinstance(a, Armor):
            base = a.dr_min(degraded_level(a, a.level))
            deficit = max(0, a.strength_requirement - self.get_effective_strength())
            return max(0, base - 2 * deficit) + bonus_min
        return bonus_min

    def get_dr_max(self) -> int:
        bonus_max = self._weapon_dr_bonus()
        a = self.belongings.armor
        if a is not None and isinstance(a, Armor):
            base = a.dr_max(degraded_level(a, a.level))
            deficit = max(0, a.strength_requirement - self.get_effective_strength())
            return max(0, base - 2 * deficit) + bonus_max
        return bonus_max

    def get_effective_defense_skill(self) -> int:
        base = self.defense_skill
        a = self.belongings.armor
        excess_str = 0
        if a is not None and isinstance(a, Armor):
            deficit = max(0, a.strength_requirement - self.get_effective_strength())
            if deficit > 0:
                base = int(base / (1.5 ** deficit))
            excess_str = max(0, self.get_effective_strength() - a.strength_requirement)

        from app.engine.entities.rings import evasion_multiplier
        base = int(base * evasion_multiplier(self))
        base = int(fold_buffs(self, "armor_evasion", base, excess_str))
        # FerretTuft trinket: multiplies evasion
        from app.engine.entities.trinkets import FerretTuft as _FerretTuft
        from app.engine.entities.trinkets import trinket_level
        ft_lvl = trinket_level(self, "ferret_tuft")
        if ft_lvl >= 0:
            base = int(base * _FerretTuft.evasion_multiplier(ft_lvl))
        # Staggered characters lose 1 point of evasion.
        if self.has_buff("stagger"):
            base -= 1
        return max(0, base)

    def set_heal(self, amount: float, percent_per_tick: float, flat_per_tick: float):
        # Multiple healing sources don't stack; they combine the best of each
        # property (mirrors Healing.setHeal in the original game).
        if self.heal_left <= 0:
            self.heal_cooldown = 0.0
        self.heal_left = max(self.heal_left, amount)
        self.heal_pct_per_tick = max(self.heal_pct_per_tick, percent_per_tick)
        self.heal_flat_per_tick = max(self.heal_flat_per_tick, flat_per_tick)

    def get_view_distance(self) -> int:
        return self.talents.fold("view_distance", self.view_distance)

    def ht_boost(self) -> int:
        """ElixirOfMight.HTBoost.boost(): `round(left * boost(15 + 5*lvl) / 5)`
        with `boost(HT) = round(4 + HT/20)`."""
        buff = get_buff(self.buffs, "ht_boost")
        if buff is None or buff.level <= 0:
            return 0
        per = int(4 + (15 + 5 * self.level) / 20.0 + 0.5)
        return int(buff.level * per / 5.0 + 0.5)

    def get_total_max_hp(self) -> int:
        """SPD `Hero.updateHT`: Ring of Might scales the base HT, then Elixir of Might's boost is added."""
        from app.engine.entities.rings import might_ht_multiplier
        return math.floor(self.max_hp * might_ht_multiplier(self) + 0.5) + self.ht_boost()

    def update_ht(self) -> None:
        """SPD `Hero.updateHT(false)`: HP never exceeds a lowered HT."""
        self.hp = min(self.hp, self.get_total_max_hp())

    def add_to_inventory(self, item: ItemBase) -> bool:
        ok = self.belongings.backpack.collect(item)
        if ok:
            self.quickslot.replace_placeholder(item)
            self.talents.fire("on_item_collected", item)
        return ok

    def add_key(self, key_id: str, depth: int, name: str = "", quantity: int = 1) -> None:
        for rec in self.keys:
            if rec.key_id == key_id and rec.depth == depth:
                rec.quantity += quantity
                return
        self.keys.append(KeyRecord(key_id=key_id, depth=depth, quantity=quantity, name=name))

    def key_count(self, key_id: str, depth: int) -> int:
        for rec in self.keys:
            if rec.key_id == key_id and rec.depth == depth:
                return rec.quantity
        return 0

    def remove_key(self, key_id: str, depth: int, quantity: int = 1) -> bool:
        for rec in self.keys:
            if rec.key_id == key_id and rec.depth == depth:
                if rec.quantity < quantity:
                    return False
                rec.quantity -= quantity
                if rec.quantity <= 0:
                    self.keys.remove(rec)
                return True
        return False

    def discover_guide_page(self, page_id: str) -> bool:
        """Add a guide page to the player's discovered pages (SPD
        Document.ADVENTURERS_GUIDE.findPage). Returns True if newly found."""
        if page_id not in self.guide_pages:
            self.guide_pages.append(page_id)
            return True
        return False

    def has_guide_page(self, page_id: str) -> bool:
        return page_id in self.guide_pages

    def equip_item(self, item_id: str, weapon_slot: Optional[str] = None) -> bool:
        item = self.belongings.backpack.find(item_id)
        if item is None or not isinstance(item, EquipableItem):
            return False
        slot = self.belongings.slot_name_for(item)
        if slot is None:
            return False
        if slot == "weapon" and getattr(self.subclass_info, "subclass", None) == Subclass.CHAMPION:
            if weapon_slot == "secondary":
                slot = "secondary_weapon"
            elif weapon_slot is None and self.belongings.weapon is not None and self.belongings.secondary_weapon is None:
                slot = "secondary_weapon"
        self.belongings.backpack.detach_all(item_id)
        prev = getattr(self.belongings, slot)
        if prev is not None:
            prev.on_unequip(self)
            self.belongings.backpack.collect(prev)
        setattr(self.belongings, slot, item)
        self._drop_charged_shot_without_crossbow()
        item.on_equip(self)
        item.cursed_known = True
        self.talents.fire("on_item_equipped", item)
        if isinstance(item, MeleeWeapon):
            from app.engine.game.buff_types.duelist import ensure_charger, is_duelist
            if is_duelist(self):
                ensure_charger(self)
        return True

    def _drop_charged_shot_without_crossbow(self) -> None:
        """SPD `Crossbow.doUnequip`: a charged shot lapses once no Crossbow is wielded."""
        b = self.belongings
        if not any(getattr(w, "name", "") == "Crossbow" for w in (b.weapon, b.secondary_weapon)):
            remove_buff(self.buffs, "charged_shot")

    def count_worn_unidentified(self) -> int:
        count = 0
        b = self.belongings
        for item in (b.weapon, b.armor, b.ring, b.misc):
            if item is not None and not item.is_identified():
                count += 1
        # ShardOfOblivion.lootChanceMultiplier counts the worn weapon, armor and rings, and recent use of an
        # unidentified wand or thrown weapon.
        count += int(self.has_buff("wand_use_tracker")) + int(self.has_buff("thrown_use_tracker"))
        return count

    def unequip_item(self, item_id: str) -> bool:
        slot = self.belongings.find_equipped_slot(item_id)
        if slot is None:
            return False
        cur = getattr(self.belongings, slot)
        if cur.cursed and cur.cursed_known:
            return False  # cursed gear can't be removed (SPD)
        if not self.belongings.backpack.can_hold(cur):
            return False
        cur.on_unequip(self)
        setattr(self.belongings, slot, None)
        self.belongings.backpack.collect(cur)
        self._drop_charged_shot_without_crossbow()
        self.update_ht()
        return True

    def attack_proc(self, target) -> None:
        """SPD `Hero.attackProc` effects that need no talent; talents run in `on_attack_proc`."""

    def defense_proc(self, raw_damage: int, attacker, floor_mobs: dict, tile_x: int, tile_y: int, **kwargs) -> int:
        if raw_damage > 0 and self.subclass_info.subclass == Subclass.BERSERKER and self.buffs.get("berserk") is None:
            add_buff(self.buffs, "berserk", PERMANENT_BUFF_DURATION)
        for _p, _s, bt, buff in tuple(self.buffs.hooked("hit_taken")):
            bt.hit_taken(self, buff, raw_damage)

        for _p, _s, bt, buff in tuple(self.buffs.hooked("defense_proc")):
            raw_damage = bt.defense_proc(self, buff, raw_damage, attacker)

        raw_damage = self.talents.fold("hit_taken_reduction", raw_damage, kwargs.get("game"), attacker)

        # CapeOfThorns.Thorns.proc (Hero.defenseProc).
        from app.engine.game.cape_of_thorns import thorns_proc
        raw_damage, hit_back = thorns_proc(self, raw_damage, attacker)
        if hit_back > 0 and getattr(attacker, "is_alive", False):
            attacker.take_damage(hit_back)
            game = kwargs.get("game")
            if game is not None:
                game.add_event("DAMAGE", {"target": attacker.id, "amount": hit_back, "thorns": True},
                               floor_id=self.floor_id)

        return raw_damage

    MAX_LEVEL: ClassVar[int] = 30

    def max_exp(self) -> int:
        # Mirrors Hero.maxExp(lvl) = 5 + lvl*5 in the original game.
        return 5 + self.level * 5

    def earn_exp(self, amount: int) -> bool:
        # Award experience and apply any level-ups. Mirrors Hero.earnExp + updateHT:
        # each level grants +5 max HP and heals that gain. Returns True if at
        # least one level-up occurred (used to emit a LEVEL_UP event).
        if amount <= 0:
            return False
        self._toolkit_gain_charge(amount)
        percent = amount / self.max_exp()
        self._wands_gain_exp(percent)
        for _p, _s, bt, buff in tuple(self.buffs.hooked("exp_gained")):
            bt.exp_gained(self, buff, percent)
        if self.level >= self.MAX_LEVEL:
            return False
        self.experience += amount
        leveled_up = False
        while self.experience >= self.max_exp() and self.level < self.MAX_LEVEL:
            self.experience -= self.max_exp()
            self.talents.fire("on_level_gained")
            self.level += 1
            boost = get_buff(self.buffs, "ht_boost")
            if boost is not None:
                # HTBoost.onLevelUp: one level of the boost wears off.
                boost.level -= 1
                if boost.level <= 0:
                    remove_buff(self.buffs, "ht_boost")
            self.max_hp += 5
            self.hp += 5
            self.attack_skill += 1
            self.defense_skill += 1
            leveled_up = True
            self._try_id_rings()
            self._refill_item_id_uses()
        if self.level >= self.MAX_LEVEL:
            self.experience = 0
        return leveled_up

    def _try_id_rings(self) -> None:
        """SPD Ring.onHeroGainExp: decrement levelsToID by 1.0 per hero level
        for each equipped un-identified ring. Auto-identifies at <=0."""
        for ring in self.belongings.equipped_slots():
            if not isinstance(ring, Ring) or ring.is_identified():
                continue
            ring.levels_to_id -= self.talents.fold("ring_id_speed", 1.0)
            if ring.levels_to_id <= 0:
                from app.engine.game.shard_of_oblivion import identify_or_ready
                identify_or_ready(self, ring)

    def _wands_gain_exp(self, percent: float) -> None:
        """SPD Hero.earnExp: every carried item hears of the experience; wands
        use it to refill the uses that can identify them."""
        from app.engine.entities.wands import Wand
        for item in self.belongings.all_items():
            if isinstance(item, Wand):
                item.on_hero_gain_exp(percent, self)

    def _refill_item_id_uses(self) -> None:
        """SPD Weapon.onHeroGainExp / Armor.onHeroGainExp: refill
        available_uses_to_id on level-up, capped at uses_to_id/2."""
        from app.engine.entities.items.equip import KindOfWeapon, Armor
        for item in [self.belongings.weapon, self.belongings.armor]:
            if item is None or item.level_known:
                continue
            if isinstance(item, KindOfWeapon) and item.available_uses_to_id < item.uses_to_id / 2:
                item.available_uses_to_id = min(item.uses_to_id / 2, item.available_uses_to_id + 1.0)
            elif isinstance(item, Armor) and item.available_uses_to_id < item.uses_to_id / 2:
                item.available_uses_to_id = min(item.uses_to_id / 2, item.available_uses_to_id + 1.0)

    def _toolkit_gain_charge(self, exp_amount: int) -> None:
        """SPD AlchemistsToolkit.kitEnergy.gainCharge: (2 + kit level) energy
        per hero level, accumulated fractionally per exp gain."""
        from app.engine.entities.items.artifacts import AlchemistsToolkit
        kit = self.belongings.artifact
        if not isinstance(kit, AlchemistsToolkit) or kit.cursed:
            return
        kit._exp_charge_accum += (2 + kit.level) * (exp_amount / self.max_exp())
        while kit._exp_charge_accum >= 1 and kit.charge < kit.charge_cap:
            kit.charge += 1
            kit._exp_charge_accum -= 1

    def get_movement_speed(self, enemies_nearby: bool = False) -> float:
        if is_immobilized(self):
            return 0.0

        from app.engine.entities.char_speed import buff_speed_multiplier, time_scale
        mult = buff_speed_multiplier(self)
        mult = self.talents.fold("movement_speed", mult)
        mult *= time_scale(self)

        from app.engine.entities.rings import haste_multiplier
        mult *= haste_multiplier(self)

        from app.engine.entities.armors.armor_glyphs import speed_boost
        armor = getattr(self.belongings, "armor", None)
        if armor is not None:
            mult *= speed_boost(self, armor, enemies_nearby=enemies_nearby)
        from app.engine.game.buff_types.cleric_trinity import body_form_glyph_armor
        lent = body_form_glyph_armor(self)
        if lent is not None:
            mult *= speed_boost(self, lent, enemies_nearby=enemies_nearby)

        for _p, _s, bt, buff in self.buffs.hooked("clamp_speed"):
            mult = bt.clamp_speed(self, buff, mult)

        return max(0.1, mult)

    def get_step_ticks(self, enemies_nearby: bool = False) -> int:
        speed = self.get_movement_speed(enemies_nearby=enemies_nearby)
        if speed <= 0.0:
            return 9999
        from app.engine.game.constants import BASE_STEP_TICKS
        return max(1, round(BASE_STEP_TICKS / speed))

    def get_step_duration_ms(self, enemies_nearby: bool = False) -> int:
        from app.engine.game.constants import TICK_DURATION
        return int(round(self.get_step_ticks(enemies_nearby=enemies_nearby) * TICK_DURATION * 1000))

    def get_step_duration(self, enemies_nearby: bool = False) -> float:
        """Return the real-time duration (seconds) for one step at the current speed."""
        from app.engine.game.constants import TICK_DURATION
        return self.get_step_ticks(enemies_nearby=enemies_nearby) * TICK_DURATION

    def get_attack_delay(self) -> float:
        """SPD Hero.attackDelay(): base 1.0, scaled by weapon delay factor,
        strength encumbrance, weapon augment, Ring of Furor, and buffs."""
        delay = 1.0
        unarmed = self.fighting_unarmed()
        weapon = None if unarmed else self.belongings.attacking_weapon()
        if unarmed and self.unarmed_gets_weapon_augment():
            from app.engine.game.buff_types.weapon_abilities import augment_delay
            delay = augment_delay(self.belongings.attacking_weapon(), delay)
        if weapon is not None:
            from app.engine.game.buff_types.weapon_abilities import augment_delay
            delay = augment_delay(weapon, getattr(weapon, "attack_cooldown", 1.0))
            str_req = getattr(weapon, "strength_requirement", 10)
            encumbrance = str_req - self.get_effective_strength()
            if encumbrance > 0:
                delay *= (1.2 ** encumbrance)

        from app.engine.entities.rings import furor_multiplier
        speed = furor_multiplier(self)
        if self.has_buff("sword_dance"):
            speed += SWORD_DANCE_SPEED_BONUS
        if self.has_buff("adrenaline"):
            speed *= 1.5
        from app.engine.entities.char_speed import time_scale
        speed *= time_scale(self)

        return fold_buffs(self, "attack_delay", delay / max(0.1, speed))


# Legacy aliases — keep existing imports/constructors working during migration.
Item = ItemBase
Weapon = MeleeWeapon
Wearable = Armor
