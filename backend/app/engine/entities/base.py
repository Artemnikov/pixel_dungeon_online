from __future__ import annotations

import uuid as _uuid
import random as _random
from typing import Any, Annotated, ClassVar, Iterable, Literal, Optional, List, Dict, Tuple, Union, Set

from pydantic import BaseModel, Field, computed_field, model_validator, SerializeAsAny

from app.engine.entities.buffs import Buff, BuffList, canonical_buff, has_buff
from app.engine.entities.subclasses import SubclassInfo, TalentInfo, Talent
from app.engine.entities.talent_list import NO_TALENTS, TalentList
from app.engine.entities.weapons.weapon_defs import WEAPON_DEFS
from app.engine.game.floor_ids import branch_of


class EntityType:
    PLAYER = "player"
    MOB = "mob"
    BOSS = "boss"
    ITEM = "item"


class Faction:
    PLAYER = "player"
    DUNGEON = "dungeon"
    NEUTRAL = "neutral"


def factions_hostile(fa: str, fb: str) -> bool:
    """SPD alignment rule: NEUTRAL characters neither pick nor are picked as
    enemies; otherwise characters of different factions are hostile."""
    if fa == Faction.NEUTRAL or fb == Faction.NEUTRAL:
        return False
    return fa != fb


def is_hostile(a, b) -> bool:
    return factions_hostile(a.faction, b.faction)


def is_boss_or_miniboss(ch) -> bool:
    """SPD `Char.hasProp(ch, BOSS) || Char.hasProp(ch, MINIBOSS)`."""
    props = getattr(ch, "properties", None) or ()
    return "BOSS" in props or "MINIBOSS" in props

class Position(BaseModel):
    x: int
    y: int


def chebyshev_distance(ax: int, ay: int, bx: int, by: int) -> int:
    """8-directional tile distance (SPD's `Dungeon.level.distance`); 1 == adjacent."""
    return max(abs(ax - bx), abs(ay - by))


def find_mob_at(floor: Any, x: Any, y: Any) -> Optional[Any]:
    """Return the first living mob occupying tile (x, y), or None.
    Works on any floor object whose ``mobs`` is a dict of {id: mob}."""
    if x is None or y is None:
        return None
    return next(
        (m for m in floor.mobs.values() if m.is_alive and m.pos.x == x and m.pos.y == y),
        None,
    )


def normal_int_range(lo: int, hi: int) -> int:
    """SPD Random.NormalIntRange: `min + (int)((Float() + Float()) * (max - min + 1) / 2f)`."""
    return lo + int((_random.random() + _random.random()) * (hi - lo + 1) / 2.0)


def normal_float(lo: float, hi: float) -> float:
    """SPD Random.NormalFloat: triangular float in [lo, hi)."""
    span = hi - lo
    return lo + (_random.random() * span + _random.random() * span) / 2.0


def spd_chances(weights) -> int:
    """SPD Random.chances: weighted index, negatives count as 0, -1 if all zero."""
    total = sum(max(0.0, float(w)) for w in weights)
    if total <= 0:
        return -1
    value = _random.random() * total
    acc = 0.0
    for i, w in enumerate(weights):
        acc += max(0.0, float(w))
        if value < acc:
            return i
    return -1


def _record_discovery(player, item) -> None:
    """`Statistics.itemTypesDiscovered`: using an item up (reading, drinking, throwing) reveals its type."""
    from app.engine.game.item_types_discovered import item_type_keys
    keys = item_type_keys(item)
    if getattr(item, "type", "") in ("potion", "scroll") and hasattr(player, "item_types_discovered"):
        keys = keys or [item.kind]
    if hasattr(player, "item_types_discovered"):
        player.item_types_discovered.update(keys)


def consume_backpack_item(player, item, detach_all: bool = False):
    """Detach a consumed (drunk/read/thrown-and-used-up) item from the
    backpack, converting any quickslot binding to a placeholder so the slot
    index is preserved for the next stack/replacement item. `detach_all`
    removes the whole stack in one go instead of peeling a single unit.
    Returns the detached item (or None if it wasn't found)."""
    _record_discovery(player, item)
    if detach_all:
        removed = player.belongings.backpack.detach_all(item.id)
    else:
        removed = player.belongings.backpack.detach(item.id)
    if removed is not None and player.belongings.get_item(item.id) is None:
        player.quickslot.convert_to_placeholder(removed)
    return removed


class Shield(BaseModel):
    priority: int = 0
    amount: int = 0
    decay: int = 1  # min(1, amount/decay) removed per tick
    name: str = ""  # logical id for identifying a specific shield
    partial: float = 0.0  # SPD Barrier.partialLostShield
    left: float = 0.0  # turns until a timed shield lapses (SPD Blocking.BlockBuff); 0 = untimed
    delay: float = 0.0  # turns before the shield starts to decay (SPD ShieldBuff.delay)
    mnemonic_extended: bool = False


# SPD BlobImmunity.immunities: every harmful blob.
BLOB_IMMUNITY_EFFECTS = frozenset({
    "blizzard", "confusion_gas", "corrosive_gas", "electricity", "fire", "eternal_fire",
    "freezing", "inferno", "paralytic_gas", "regrowth", "shrouding_fog", "stench_gas",
    "storm_cloud", "toxic_gas", "web", "tengu_fire",
})


def is_immune(entity, effect: str) -> bool:
    if effect in BLOB_IMMUNITY_EFFECTS and has_buff(getattr(entity, "buffs", None), "blob_immunity"):
        return True
    immunities = getattr(entity, "immunities", None)
    if not immunities:
        return False
    if effect in immunities:
        return True
    effect = canonical_buff(effect)
    return any(canonical_buff(i) == effect for i in immunities)


class Entity(BaseModel):
    accepts_buffs: ClassVar[bool] = True
    crystal_wave_immune: ClassVar[bool] = False
    crystal_wave_bonus_damage: ClassVar[int] = 0

    id: str = Field(default_factory=lambda: str(_uuid.uuid4()))
    type: str = EntityType.PLAYER
    name: str = "Entity"
    pos: Position = Field(default_factory=lambda: Position(x=0, y=0))
    hp: int = 20
    max_hp: int = 20
    attack: int = 0
    defense: int = 0
    speed: float = 1.0
    is_alive: bool = True
    faction: str = Faction.PLAYER
    floor_id: int = 1
    properties: List[str] = Field(default_factory=list)

    # Vision range in tiles (SPD Char.viewDistance = 8). Single field that future
    # Light/Blindness/Farsight-style buffs adjust; 0 means effectively sightless.
    view_distance: int = 8

    # SPD combat stats
    attack_skill: int = 10
    defense_skill: int = 5
    damage_min: int = 1
    damage_max: int = 4
    dr_min: int = 0
    dr_max: int = 0
    max_lvl: int = 5

    defense_verb: str = "dodged"

    # SPD PinCushion.items: thrown weapons stuck in this character.
    pin_cushion: List[Any] = Field(default_factory=list, exclude=True)

    # Shields (absorption layers)
    shields: List[Shield] = Field(default_factory=list)

    # Crit / surprise-attack damage bonus multiplier (e.g. 0.5 = +50%)
    crit_damage_bonus: float = 0.0
    # `Grim.GrimTracker.maxChance` on a character a Grim weapon just hit; spent as the blow lands
    grim_max_chance: float = 0.0
    # Kinetic enchantment: overflow damage carried to next hit (`ConservedDamage.preservedDamage`)
    conserved_damage: float = 0.0
    conserved_ticks: int = Field(default=0, exclude=True)
    mnemonic_pools: Set[str] = Field(default_factory=set, exclude=True)
    # Fury buff: flat 1.5x damage multiplier
    has_fury: bool = False
    # Set while a Char's attack deals damage: `Char.attack` already ran the pre-armor buff reductions
    _hit_by_attack: bool = False
    # The attacker whose blow is being dealt (`Char.damage`'s `src`); None for damage with no source
    _damage_source: Any = None
    fury_turns_remaining: int = 0

    # Stealth / invisibility
    invisible: int = 0

    # Attack timings / cooldowns
    last_attack_time: float = 0.0
    attack_cooldown: float = 1.0

    # Generic buff system
    buffs: BuffList = Field(default_factory=BuffList)

    def on_attacks_hero(self, game, hero) -> None:
        pass

    def on_crystal_wave_hit(self, game) -> None:
        pass

    def crystal_wave_push_from(self, spire, nearest_player) -> Optional[Tuple[int, int]]:
        if "IMMOVABLE" in self.properties:
            return None
        return (spire.pos.x, spire.pos.y)

    def model_post_init(self, context: Any) -> None:
        super().model_post_init(context)
        self.buffs.owner = self

    def __deepcopy__(self, memo: Optional[Dict[int, Any]] = None):
        clone = super().__deepcopy__(memo)
        clone.buffs.owner = clone
        return clone

    def __copy__(self):
        clone = super().__copy__()
        object.__setattr__(clone, "buffs", BuffList(clone.buffs))
        clone.buffs.owner = clone
        return clone

    def __setattr__(self, name, value):
        if name in ("hp", "hp_bracket") and value is not None:
            value = int(value)
        elif name == "buffs":
            value = BuffList._coerce(value)
            value.owner = self
        super().__setattr__(name, value)

    def add_buff(self, buff_type: str, duration: float, level: int = 0, source_id: Optional[str] = None, stack_mode: str = "replace") -> Optional[Buff]:
        return self.buffs.add(buff_type, duration, level, source_id, stack_mode)

    def remove_buff(self, buff_type: str) -> Optional[Buff]:
        return self.buffs.discard(buff_type)

    def cleanse(self, debuff_types: Iterable[str]) -> None:
        for debuff in debuff_types:
            self.buffs.discard(debuff)

    def has_buff(self, buff_type: str) -> bool:
        return self.buffs.get(buff_type) is not None

    @property
    def talents(self) -> TalentList:
        return NO_TALENTS

    def get_buff(self, buff_type: str) -> Optional[Buff]:
        return self.buffs.get(buff_type)

    def get_stealth(self) -> float:
        base = 0.0
        obf = self.get_buff("obfuscation")
        if obf:
            base += 1 + obf.level / 3
        prep = self.get_buff("preparation")
        if prep:
            base += 2
        # Armor glyph: Obfuscation (passive stealth when equipped)
        from app.engine.entities.armors.armor_glyphs import stealth_boost
        belongings = getattr(self, "belongings", None)
        if belongings is not None:
            armor = getattr(belongings, "armor", None)
            if armor is not None:
                base += stealth_boost(self, armor)
            from app.engine.game.buff_types.cleric_trinity import body_form_glyph_armor
            lent = body_form_glyph_armor(self)
            if lent is not None:
                base += stealth_boost(self, lent)
        return base

    def get_dr_min(self) -> int:
        return self.dr_min

    def get_dr_max(self) -> int:
        return self.dr_max

    def dr_roll(self) -> int:
        """SPD `Char.drRoll()`: the DR range roll plus
        `NormalIntRange(0, Barkskin.currentLevel(this))`."""
        from app.engine.game.barkskin import barkskin_level
        dr = _random.randint(self.get_dr_min(), self.get_dr_max())
        bark = barkskin_level(self)
        if bark > 0:
            dr += normal_int_range(0, bark)
        for _p, _s, bt, buff in tuple(self.buffs.hooked("dr_roll_bonus")):
            dr += bt.dr_roll_bonus(self, buff)
        return dr

    def get_damage_min(self) -> int:
        return self.damage_min

    def get_damage_max(self) -> int:
        return self.damage_max

    def adjust_damage_roll(self, roll: int) -> int:
        """Hook on the rolled base damage (SPD `damageRoll()` overrides that
        scale their result); identity by default."""
        return roll

    def get_surprise_damage_floor(self) -> float:
        return 0.0

    def get_effective_defense_skill(self) -> int:
        base = self.defense_skill
        # Staggered characters lose 1 point of evasion (combat.py applies the
        # debuff; it also blocks their movement/actions entirely).
        if self.has_buff("stagger"):
            base -= 1
        return base

    def move(self, dx: int, dy: int):
        self.pos.x += dx
        self.pos.y += dy

    def process_shields(self, amount: int) -> Tuple[int, List[str]]:
        """Absorb `amount` by shields (highest priority first), mirroring SPD
        ShieldBuff.processDamage. Returns (leftover, shields_fully_depleted).
        A shield counts as broken only if it was non-empty before the hit and
        absorbs enough damage to hit 0 (SPD skips already-empty shields)."""
        if not self.shields:
            return amount, []
        sorted_shields = sorted(self.shields, key=lambda s: s.priority, reverse=True)
        remaining = amount
        active = []
        broken: List[str] = []
        for s in sorted_shields:
            if remaining <= 0:
                active.append(s)
            elif s.amount <= 0:
                active.append(s)
            elif s.amount >= remaining:
                s.amount -= remaining
                remaining = 0
                if s.amount <= 0:
                    broken.append(s.name)
                else:
                    active.append(s)
            else:
                remaining -= s.amount
                s.amount = 0
                broken.append(s.name)
        self.shields = active
        return remaining, broken

    def get_shield(self, name: str) -> Optional[Shield]:
        return next((s for s in self.shields if s.name == name), None)

    def add_shield(self, name: str, amount: int, priority: int = 0, decay: int = 1) -> Shield:
        existing = self.get_shield(name)
        if existing:
            existing.amount += amount
            existing.partial = 0.0
            return existing
        s = Shield(name=name, amount=amount, priority=priority, decay=decay)
        self.shields.append(s)
        return s

    def set_shield(self, name: str, amount: int, priority: int = 0, decay: int = 1) -> Shield:
        existing = self.get_shield(name)
        if existing:
            existing.amount = amount
            return existing
        s = Shield(name=name, amount=amount, priority=priority, decay=decay)
        self.shields.append(s)
        return s

    def decay_shields(self):
        """Wear the gradually decaying shields down."""
        active = []
        for s in self.shields:
            if s.decay == 0:
                # SPD Barrier: undecaying shields only shrink by absorbing damage.
                active.append(s)
                continue
            s.amount -= max(1, s.amount // max(1, s.decay))
            if s.amount > 0:
                active.append(s)
        self.shields = active

    def lapse_timed_shields(self, factor: float = 1.0):
        """One turn passes for the timed shields (SPD `BlockBuff.act`: `left -= buffDecayFactor`)."""
        active = []
        for s in self.shields:
            if s.left > 0:
                s.left -= factor
                if s.left <= 0:
                    continue
            active.append(s)
        self.shields = active

    def life_link_partner(self) -> Optional[Any]:
        return getattr(self, "_owner_ref", None) or getattr(self, "owner", None)

    def buff_damage(self, amount: int, split: bool) -> Optional[int]:
        """The buff part of `Char.damage`: every `incoming_damage` hook in
        priority order; None when a buff negates the hit."""
        for _p, _s, bt, buff in tuple(self.buffs.hooked("incoming_damage")):
            amount = bt.incoming_damage(self, buff, amount, split)
            if amount is None:
                return None
        return amount

    def take_magic_damage(self, amount: int) -> int:
        """`Char.damage` from a source in `AntiMagic.RESISTS`."""
        for _p, _s, bt, buff in tuple(self.buffs.hooked("magic_damage")):
            amount = bt.magic_damage(self, buff, amount)
        return self.take_damage(max(0, amount))

    def take_damage(self, amount: int, is_split_damage: bool = False):
        amount = self.buff_damage(amount, is_split_damage)
        if amount is None:
            return 0
        amount, _ = self.process_shields(amount)
        self.hp -= amount
        if self.hp <= 0:
            self.hp = 0
            if not self.is_deathmarked():
                self.is_alive = False
        return max(0, amount)

    def is_deathmarked(self) -> bool:
        """SPD `Char.deathMarked`: a marked character stays up at 0 HP."""
        return any(bt.deathmarked(self, buff) for _p, _s, bt, buff in self.buffs.hooked("deathmarked"))

# Sort order inside a bag (mirrors SPD's itemComparator grouping by item type).
CATEGORY_ORDER = [
    "weapon", "wearable", "armor", "ring", "artifact",
    "wand", "scroll", "potion", "seed",
    "throwable", "stone", "runestone", "food", "key",
    "gold", "trinket", "misc", "bag",
    "scenery",
]

class Action:
    DROP = "DROP"
    THROW = "THROW"
    PLANT = "PLANT"
    USE = "USE"
    EQUIP = "EQUIP"
    UNEQUIP = "UNEQUIP"
    DRINK = "DRINK"
    READ = "READ"
    ZAP = "ZAP"
    EAT = "EAT"
    OPEN = "OPEN"
    AFFIX = "AFFIX"
    DETACH_SEAL = "DETACH_SEAL"  # Armor: take the broken seal off
    INFO = "INFO"
    STEALTH = "STEALTH"  # Cloak of Shadows: toggle invisibility
    WEAR = "WEAR"        # TengusMask: choose subclass
    IMBUE = "IMBUE"      # MagesStaff: imbue a wand into the staff
    SUMMON = "SUMMON"    # DriedRose: summon the ghost ally
    DIRECT = "DIRECT"    # DriedRose: direct the ghost ally to a target
    SHOOT = "SHOOT"      # SpiritBow: fire an arrow
    INSCRIBE = "INSCRIBE"  # ArcaneStylus: inscribe a glyph on armor
    TIP = "TIP"          # Dart: tip darts with a seed
    CLEAN = "CLEAN"      # TippedDart: strip the tips
    # Artifact actions
    BREW = "BREW"          # AlchemistsToolkit
    ENERGIZE = "ENERGIZE"  # AlchemistsToolkit
    PRICK = "PRICK"        # ChaliceOfBlood
    CAST = "CAST"          # EtherealChains
    BLESS = "BLESS"        # HolyTome
    SNACK = "SNACK"        # HornOfPlenty
    STORE = "STORE"        # HornOfPlenty
    BEACON_SET = "BEACON_SET"      # LloydsBeacon
    BEACON_RETURN = "BEACON_RETURN"  # LloydsBeacon
    STEAL = "STEAL"        # MasterThievesArmband
    PLANT_SEED = "PLANT_SEED"    # SandalsOfNature
    IDENTIFY_SEED = "IDENTIFY_SEED"  # SandalsOfNature
    IDENTIFY = "IDENTIFY"  # ShardOfOblivion: identify an item that is ready
    UNLOCK = "UNLOCK"      # SkeletonKey
    KEY_REVEAL = "KEY_REVEAL"    # SkeletonKey
    SCRY = "SCRY"          # TalismanOfForesight
    FREEZE = "FREEZE"      # TimekeepersHourglass (halt mobs)
    STASIS = "STASIS"      # TimekeepersHourglass (self invuln/untargetable)
    BOOK_READ = "BOOK_READ"      # UnstableSpellbook
    BOOK_READ_RESOLVE = "BOOK_READ_RESOLVE"  # UnstableSpellbook exotic choice
    BOOK_INFUSE = "BOOK_INFUSE"  # UnstableSpellbook (feed a scroll to level up)
    END = "END"            # Amulet of Yendor: reopen AmuletScene

# Actions that require the player to pick a target cell before resolving.
TARGETED_ACTIONS = {Action.THROW, Action.ZAP, Action.DIRECT, Action.SHOOT,
                    Action.CAST, Action.STEAL, Action.PLANT_SEED,
                    Action.UNLOCK, Action.KEY_REVEAL}


def _new_id() -> str:
    return str(_uuid.uuid4())


class ItemBase(BaseModel):
    kind: str = "item"
    id: str = ""
    name: str = ""
    type: str = "item"
    pos: Optional[Position] = None

    quantity: int = 1
    level: int = 0
    level_known: bool = False
    cursed: bool = False
    cursed_known: bool = False
    unique: bool = False
    kept_though_lost: bool = False
    throw_behavior: str = "regular"
    # Sitting on a Shopkeeper's stock pile (SPD's Heap.Type.FOR_SALE) — not
    # auto-picked-up by walking over it; bought via SHOP_BUY instead.
    for_sale: bool = False

    # First-discovery latch: set true once this floor item's cell enters a
    # player's FOV (mirrors SPD's Heap.seen).
    seen: bool = False
    # Placed by level generation and never picked up since: the only heaps
    # RegularLevel.levelExplorePercent inspects (others are autoExplored).
    levelgen: bool = Field(default=False, exclude=True)

    # Server time.time() this item was created by a chest-open or monster-death
    # drop (see loot.roll_drops / movement._drop_chest_contents). Used to derive
    # the wire-only `just_dropped` flag so the client only plays the drop-bounce
    # animation for genuinely fresh loot, not floor items revealed by FOV.
    dropped_at: Optional[float] = None

    def __setstate__(self, state: Dict[str, Any]) -> None:
        super().__setstate__(state)
        for name, field in type(self).model_fields.items():
            if name not in self.__dict__ and not field.is_required():
                self.__dict__[name] = field.get_default(call_default_factory=True)

    def upgrade(self, hero=None) -> "ItemBase":
        self.level += 1
        return self

    # Type-intrinsic, so kept off the wire as ClassVars.
    stackable: ClassVar[bool] = False
    # True for Bag (a container). Kept as a flag so base need not import Bag,
    # which lives in the item_union module (avoids an import cycle).
    is_bag: ClassVar[bool] = False
    upgradable: ClassVar[bool] = True
    mine_bound: ClassVar[bool] = False
    # Flavour text shown in the item info window (SPD's Item.desc()).
    DESC: ClassVar[str] = ""

    # --- behaviour ---------------------------------------------------------
    def actions(self, player: Optional["Player"] = None) -> List[str]:
        # SPD's Item.actions defaults to DROP + THROW for everything.
        return [Action.THROW, Action.DROP]

    def default_action(self) -> Optional[str]:
        return None

    def locked_on(self, floor_id: int) -> bool:
        return self.mine_bound and branch_of(floor_id).keeps_pickaxe

    def description(self, player: Optional["Player"] = None) -> str:
        # SPD's Item.info(): flavour text plus any dynamic lines. Subclasses add
        # context (strength requirement, upgrade level, curse) via _info_lines.
        lines = [self.DESC] if self.DESC else []
        lines += self._info_lines(player)
        return "\n\n".join(l for l in lines if l)

    def _info_lines(self, player: Optional["Player"] = None) -> List[str]:
        return []

    def uses_targeting(self, action: str) -> bool:
        return action in TARGETED_ACTIONS

    def is_identified(self) -> bool:
        return self.level_known and self.cursed_known

    def visibly_upgraded(self) -> int:
        # SPD Item.visiblyUpgraded(): the upgrade level shown to the player,
        # or 0 while the level is still unknown.
        return self.level if self.level_known else 0

    def buffed_visibly_upgraded(self) -> int:
        # SPD Item.buffedVisiblyUpgraded(): same as visiblyUpgraded() unless a
        # temporary modifier applies (e.g. a Staff's imbued wand raises it).
        return self.visibly_upgraded()

    def is_similar(self, other: "ItemBase") -> bool:
        return (
            type(self) is type(other)
            and not self.is_bag
            and self.level == other.level
            and self.name == other.name
        )

    def merge(self, other: "ItemBase") -> "ItemBase":
        self.quantity += other.quantity
        other.quantity = 0
        return self

    def split(self, amount: int) -> Optional["ItemBase"]:
        if amount <= 0 or amount >= self.quantity:
            return None
        clone = self.model_copy(deep=True)
        clone.id = _new_id()      # id-addressed protocol: halves must not collide
        clone.quantity = amount
        self.quantity -= amount
        return clone

    def value(self, identified: bool = False) -> int:
        # SPD's Item.value(): base price for shop sell-back. `identified` is
        # whether this item's *kind* has been identified this run (used by
        # potions/scrolls whose price depends on identification, not just
        # this instance's level/curse state).
        return 0

    def do_pickup(self, game: Any, player: Any, floor: Any, item_id: str) -> bool:
        """Default pickup behavior: add to player inventory / backpack (SPD Item.doPickUp).
        Returns True if item was collected (and should be removed from floor), False otherwise."""
        if player.add_to_inventory(self):
            from app.engine.game.darts import spill_lost_darts
            spill_lost_darts(game, player, floor)
            del floor.items[item_id]
            self.levelgen = False
            game.add_event("PICKUP", {
                "player": player.id,
                "item": self.name,
                "x": player.pos.x,
                "y": player.pos.y,
                "item_type": self.type,
                "item_kind": self.kind,
            }, floor_id=player.floor_id)
            if player.is_admin and self.type in ("potion", "scroll"):
                game.identify_kind(self, player)
            return True
        else:
            game.add_event("TOAST", {
                "text": "Your backpack is full. Drop something to make room."
            }, player_id=player.id, floor_id=player.floor_id)
            return False


def _tiered_value(tier: int, level: int, level_known: bool, cursed: bool, cursed_known: bool) -> int:
    # Shared by MeleeWeapon/Armor: SPD's `20 * tier` formula with
    # cursed/level price modifiers.
    price = 20 * tier
    if cursed_known and cursed:
        price /= 2
    if level_known and level > 0:
        price *= (level + 1)
    return max(1, round(price))


def _charm_value(level: int, level_known: bool, cursed: bool, cursed_known: bool) -> int:
    # Shared by Wand/Ring: SPD's flat 75 base with cursed/level price modifiers.
    price = 75
    if cursed and cursed_known:
        price /= 2
    if level_known:
        if level > 0:
            price *= (level + 1)
        elif level < 0:
            price /= (1 - level)
    return max(1, round(price))

