# Copyright (C) 2026 ArtemNikov
#
"""Floor generation and content spawning for GameInstance.

Generates each depth's layout using SPD-parity generation, then populates it
with mobs, items, traps.
"""

import random
import uuid
from typing import List, Optional, Tuple, Type

from app.engine.dungeon.constants import TileType
from app.engine.dungeon.dungeon_seed import seed_for_depth
from app.engine.entities.base import EntityType, Faction, Position
from app.engine.entities.items.consumables import Boomerang, SmallRation, Ration, Pasty, Key, Stone
from app.engine.entities.items.equip import Bow, ClothArmor, ScaleArmor, LeatherArmor, MailArmor, ThrowingKnife
from app.engine.entities.items.potions import HealthPotion, RevivingPotion, FuryPotion, PotionOfStrength, PotionOfHaste, PotionOfInvisibility, PotionOfLevitation, PotionOfMindVision, PotionOfFrost, PotionOfLiquidFlame, PotionOfToxicGas, PotionOfParalyticGas, PotionOfPurity, PotionOfExperience
from app.engine.entities.items.scrolls import ScrollOfRage, ScrollOfUpgrade, ScrollOfIdentify, ScrollOfMagicMapping, ScrollOfTeleportation, ScrollOfRemoveCurse, ScrollOfRecharging, ScrollOfLullaby, ScrollOfTerror, ScrollOfMirrorImage, ScrollOfRetribution, ScrollOfTransmutation
from app.engine.entities.player import Mob as MobEntity, Weapon
from app.engine.entities.runestones import (
    StoneOfBlast, StoneOfBlink, StoneOfDeepSleep, StoneOfClairvoyance,
    StoneOfAggression, StoneOfFlock, StoneOfShock, StoneOfFear,
    StoneOfDetectMagic, StoneOfIntuition, StoneOfEnchantment, StoneOfAugmentation,
)
from app.engine.entities.mobs import (
    Rat, Snake, Gnoll, Swarm, Crab, Slime,
    AlbinoRat, GnollExile, HermitCrab, CausticSlime,
    Goo,
    Skeleton, Thief, DM100, Guard, Necromancer,
)
from app.engine.dungeon.spd_levelgen.run_state import CachedRationsSlot
from app.engine.game.buff_types.rogue import (
    cached_rations_count_up, cached_rations_dropped, cached_rations_points,
)
from app.engine.game.constants import (
    MAX_FLOOR_ID,
    MOB_LIMIT_MAX,
    PRISON_MAX_FLOOR,
    SEWERS_MAX_FLOOR,
    floor_depth,
    is_mining_floor,
)
from app.engine.game.spd_adapter import gen_level_to_floor_state
from app.engine.dungeon.spd_levelgen.run_state import is_boss_level
from app.engine.game.floor_state import FloorState

# Random-item-drop catalogs shared with public_room.py's respawn logic.
ALL_POTIONS = [
    HealthPotion, RevivingPotion, FuryPotion,
    PotionOfStrength, PotionOfHaste, PotionOfInvisibility, PotionOfLevitation,
    PotionOfMindVision, PotionOfFrost, PotionOfLiquidFlame, PotionOfToxicGas,
    PotionOfParalyticGas, PotionOfPurity, PotionOfExperience,
]
ALL_SCROLLS = [
    ScrollOfRage, ScrollOfUpgrade, ScrollOfIdentify, ScrollOfMagicMapping,
    ScrollOfTeleportation, ScrollOfRemoveCurse, ScrollOfRecharging, ScrollOfLullaby,
    ScrollOfTerror, ScrollOfMirrorImage, ScrollOfRetribution, ScrollOfTransmutation,
]
ALL_FOOD = [SmallRation, Ration, Ration, Pasty]
ALL_RUNESTONES = [
    StoneOfBlast, StoneOfBlink, StoneOfDeepSleep, StoneOfClairvoyance,
    StoneOfAggression, StoneOfFlock, StoneOfShock, StoneOfFear,
    StoneOfDetectMagic, StoneOfIntuition, StoneOfEnchantment, StoneOfAugmentation,
]


class GenerationMixin:
    def generate_floor(self, floor_id: int) -> FloorState:
        if not is_mining_floor(floor_id):
            floor_id = max(1, min(MAX_FLOOR_ID, floor_id))
        self.current_floor_id = floor_id

        floor = self._generate_floor_spd(floor_id)
        floor.original_item_count = len(floor.items)

        self.floors[floor_id] = floor
        return floor

    def _trinket_state(self) -> dict:
        """Compute levelgen-relevant trinket multipliers from the first player."""
        from app.engine.entities.trinkets import trinket_level as _tl
        state = {}
        for name in ("rat_skull", "petrified_seed", "exotic_crystals",
                     "mossy_clump", "dimensional_sundial", "trap_mechanism",
                     "mimic_tooth", "parchment_scrap", "wondrous_resin", "cracked_spyglass"):
            state[name] = -1
        if not self.players:
            return state
        p = next((p for p in self.players.values() if hasattr(p, "belongings")), None)
        if not p:
            return state
        for name in state:
            state[name] = _tl(p, name)
        return state

    def _trinket_apply_post_spawn(self, floor: FloorState):
        """Post-processing for levelgen trinket effects after SPD gen."""
        import random
        from app.engine.entities.trinkets import (
            RatSkull,
            MimicTooth,
            ExoticCrystals,
        )
        state = self._trinket_state()

        # RatSkull: swap some mobs to alts (RARE_ALTS from mob_spawner)
        rs_lvl = state["rat_skull"]
        if rs_lvl >= 0:
            from app.engine.entities.trinkets import RatSkull
            from app.engine.dungeon.spd_levelgen.mob_spawner import RARE_ALTS
            mult = RatSkull.exotic_chance_multiplier(rs_lvl)
            alt_chance = (1.0 / 50.0) * mult
            from app.engine.entities.mobs import (
                Rat, Gnoll, Crab, Slime, Thief, Necromancer, Brute,
                DM200, Monk, Scorpio,
                AlbinoRat, GnollExile, HermitCrab, CausticSlime,
                Bandit, SpectralNecromancer, ArmoredBrute,
                DM201, Senior, AcidicScorpio,
            )
            ALT_MAP = {
                Rat: AlbinoRat, Gnoll: GnollExile, Crab: HermitCrab,
                Slime: CausticSlime, Thief: Bandit, Necromancer: SpectralNecromancer,
                Brute: ArmoredBrute, DM200: DM201, Monk: Senior,
                Scorpio: AcidicScorpio,
            }
            for mob_id, mob in list(floor.mobs.items()):
                cls = type(mob)
                alt_cls = ALT_MAP.get(cls)
                if alt_cls and random.random() < alt_chance:
                    new_mob = alt_cls(
                        id=mob_id,
                        pos=mob.pos,
                        faction=mob.faction,
                        hp=mob.hp,
                        max_hp=mob.max_hp,
                        attack_skill=mob.attack_skill,
                        defense_skill=mob.defense_skill,
                        damage_min=mob.damage_min,
                        damage_max=mob.damage_max,
                    )
                    floor.mobs[mob_id] = new_mob

        # ExoticCrystals: swap some potions/scrolls to exotic variants
        ec_lvl = state["exotic_crystals"]
        if ec_lvl >= 0:
            from app.engine.entities.trinkets import ExoticCrystals
            exo_chance = ExoticCrystals.consumable_exotic_chance(ec_lvl)
            _exotic_potion_map = {
                "health_potion": "exotic_health",
                "potion_of_strength": "exotic_strength",
                "potion_of_haste": "exotic_haste",
            }
            for item_id, item in list(floor.items.items()):
                kind = getattr(item, "kind", "")
                if kind in ("potion",) and random.random() < exo_chance:
                    from app.engine.entities.items.potions import HealthPotion
                    floor.items[item_id] = HealthPotion(
                        id=item_id, pos=item.pos, name="Exotic Potion"
                    )

        # MimicTooth: convert some chests to mimics
        mt_lvl = state["mimic_tooth"]
        if mt_lvl >= 0:
            from app.engine.entities.trinkets import MimicTooth
            mult = MimicTooth.mimic_chance_multiplier(mt_lvl)
            extra_mimic_chance = (mult - 1.0) / 4.0
            from app.engine.entities.items.union import Chest as ChestCls
            from app.engine.entities.mobs import Mimic as MimicMob
            for item_id, item in list(floor.items.items()):
                if isinstance(item, ChestCls) and item.chest_type == "CHEST":
                    if random.random() < extra_mimic_chance:
                        mimic = MimicMob(
                            id=str(uuid.uuid4()),
                            pos=item.pos,
                            faction=Faction.DUNGEON,
                            disguised=True,
                        )
                        mimic.carried_items = [
                            c.model_copy(deep=True) for c in getattr(item, "contents", [])
                        ]
                        fake_chest = ChestCls(
                            id=str(uuid.uuid4()),
                            name="Chest",
                            pos=item.pos,
                            chest_type="CHEST",
                            contents=[],
                            mimic_hint=True,
                        )
                        mimic.fake_chest_id = fake_chest.id
                        floor.mobs[mimic.id] = mimic
                        del floor.items[item_id]
                        floor.items[fake_chest.id] = fake_chest

    def _cached_rations_slots(self) -> list:
        """The Cached Rations talent of each hero in the party, with that
        hero's own `CachedRationsDropped` counter."""
        slots = []
        for hero in self.players.values():
            pts = cached_rations_points(hero)
            if pts > 0:
                slots.append((hero, CachedRationsSlot(pts, cached_rations_dropped(hero))))
        return slots

    def _eligible_dried_roses(self) -> list:
        from app.engine.entities.items.artifacts import DriedRose
        if not self.run_state.ghost_quest.completed():
            return []
        roses = []
        for hero in self.players.values():
            if not hasattr(hero, "belongings"):
                continue
            for item in hero.belongings.all_items():
                if isinstance(item, DriedRose) and item.is_identified() and not item.cursed:
                    roses.append(item)
        return roses

    def _generate_floor_spd(self, floor_id: int) -> FloorState:
        import random
        from app.engine.dungeon.spd_random import SPDRandom
        from app.engine.dungeon.spd_levelgen.boss_level import build_boss_floor
        from app.engine.dungeon.spd_levelgen.last_level import build_last_level
        from app.engine.dungeon.spd_levelgen.mining_level import build_mining_level
        from app.engine.dungeon.spd_levelgen.regular_level import build_floor

        if is_mining_floor(floor_id):
            eff_depth = floor_depth(floor_id)
            floor_seed = seed_for_depth(self.master_seed, eff_depth, 1)
            rng = SPDRandom()
            rng.push_generator(floor_seed)
            quest_type = self.run_state.blacksmith_quest.effective_type
            gen_level, _rooms = build_mining_level(rng, eff_depth, self.run_state, quest_type=quest_type)
            rng.pop_generator()
            return gen_level_to_floor_state(gen_level, floor_id)

        depth = floor_id
        floor_seed = seed_for_depth(self.master_seed, depth, 0)
        rng = SPDRandom()
        rng.push_generator(floor_seed)

        state = self._trinket_state()
        mossy_chance = 0.0
        trap_chance = 0.0
        if state["mossy_clump"] >= 0:
            from app.engine.entities.trinkets import MossyClump
            mossy_chance = MossyClump.override_normal_level_chance(state["mossy_clump"])
        if state["trap_mechanism"] >= 0:
            from app.engine.entities.trinkets import TrapMechanism
            trap_chance = TrapMechanism.override_normal_level_chance(state["trap_mechanism"])

        if depth == 26:
            gen_level, _rooms = build_last_level(rng, depth, self.run_state)
        elif is_boss_level(depth):
            gen_level, _rooms = build_boss_floor(rng, depth, self.run_state,
                                                 challenged="stronger_bosses" in self.challenges)
        else:
            slots = self._cached_rations_slots()
            self.run_state.cached_rations = [slot for _hero, slot in slots]
            from app.engine.entities.trinkets import CrackedSpyglass
            self.run_state.extra_loot_chance = CrackedSpyglass.extra_loot_chance(state["cracked_spyglass"])
            roses = self._eligible_dried_roses()
            if roses:
                self.run_state.rose_petals_eligible = True
                self.run_state.rose_dropped_petals = min(r.dropped_petals for r in roses)
            else:
                self.run_state.rose_petals_eligible = False
                self.run_state.rose_dropped_petals = 0
            gen_level, _rooms = build_floor(rng, depth, self.run_state,
                                            mossy_chance, trap_chance)
            if roses:
                new_dropped = self.run_state.rose_dropped_petals
                for r in roses:
                    r.dropped_petals = max(r.dropped_petals, new_dropped)
            self.run_state.rose_petals_eligible = False
            self.run_state.rose_dropped_petals = 0
            self.run_state.cached_rations = []
            self.run_state.extra_loot_chance = 0.0
            for hero, slot in slots:
                if slot.dropped > cached_rations_dropped(hero):
                    cached_rations_count_up(hero, slot.dropped - cached_rations_dropped(hero))
        rng.pop_generator()

        floor = gen_level_to_floor_state(gen_level, depth)

        if "stronger_bosses" in self.challenges:
            from app.engine.entities.mobs import DM300, DwarfKing, Goo, Pylon
            for mob in floor.mobs.values():
                if isinstance(mob, Goo):
                    mob.hp = 120
                    mob.max_hp = 120
                elif isinstance(mob, DM300):
                    mob.hp = 400
                    mob.max_hp = 400
                elif isinstance(mob, Pylon):
                    mob.hp = 80
                    mob.max_hp = 80
                elif isinstance(mob, DwarfKing):
                    mob.hp = 450
                    mob.max_hp = 450

        self._apply_party_loot_bonus(floor)
        self._trinket_apply_post_spawn(floor)

        return floor

    def _apply_party_loot_bonus(self, floor: FloorState) -> None:
        """Online-only, no SPD equivalent: extra potions/scrolls scaled by
        live co-op party size (party_loot_multiplier), layered on top of
        SPD-parity generation rather than perturbing its RNG sequence.

        Scales off THIS floor's own just-generated potion/scroll count
        (general category rolls + the guaranteed Potion of
        Strength/Scroll of Upgrade minimums -- both already materialize as
        plain Potion/Scroll instances by this point, see
        spd_adapter._DESCRIPTOR_ITEM_MAP, so they can't be told apart and
        are scaled together) rather than a hand-tuned rate, so a 5-player
        party (3x) ends up with ~3x this floor's own potions and ~3x its
        own scrolls regardless of depth/region/special-room variance.
        """
        from app.engine.game.constants import party_loot_multiplier
        from app.engine.game.npc_economy import _random_free_cell
        from app.engine.game.spd_adapter import _random_scroll, _random_potion
        from app.engine.entities.items.potions import Potion
        from app.engine.entities.items.scrolls import Scroll

        alive = len([p for p in self.players.values() if p.is_alive])
        mult = party_loot_multiplier(alive)
        if mult <= 1.0:
            return
        extra = mult - 1.0

        base_potions = sum(1 for it in floor.items.values() if isinstance(it, Potion))
        base_scrolls = sum(1 for it in floor.items.values() if isinstance(it, Scroll))

        def rolled_count(rate: float) -> int:
            c = rate * extra
            cnt = 0
            while c > 0:
                if random.random() < min(c, 1.0):
                    cnt += 1
                c -= 1.0
            return cnt

        def drop(make_item) -> None:
            cell = _random_free_cell(floor)
            if cell is None:
                return
            x, y = cell
            item = make_item(x, y)
            floor.items[item.id] = item

        for _ in range(rolled_count(base_potions)):
            drop(lambda x, y: _random_potion(str(uuid.uuid4()), Position(x=x, y=y)))
        for _ in range(rolled_count(base_scrolls)):
            drop(lambda x, y: _random_scroll(str(uuid.uuid4()), Position(x=x, y=y)))

    def _get_sewers_rotation(self, floor_id: int) -> List[Type[MobEntity]]:
        rotations = {
            1: [Rat, Rat, Rat, Snake],
            2: [Rat, Rat, Snake, Gnoll, Gnoll],
            3: [Rat, Snake, Gnoll, Gnoll, Gnoll, Swarm, Crab],
            4: [Gnoll, Swarm, Crab, Crab, Slime, Slime],
        }
        return rotations.get(floor_id, [Rat])

    def _get_prison_rotation(self, floor_id: int) -> List[Type[MobEntity]]:
        rotations = {
            6: [Skeleton, Skeleton, Thief, DM100],
            7: [Skeleton, Thief, DM100, DM100, Guard],
            8: [Thief, DM100, Guard, Guard, Necromancer],
            9: [Skeleton, Thief, DM100, DM100, Guard, Guard, Necromancer, Necromancer],
            10: [Skeleton, Thief, DM100, DM100, Guard, Guard, Necromancer, Necromancer],
        }
        return rotations.get(floor_id, [Skeleton])

    def _get_mob_limit(self, floor_id: int) -> int:
        if floor_id == 1:
            return 8
        if floor_id <= 4:
            raw = 3 + floor_id % 5 + random.randint(0, 2)
        else:
            raw = 5 + floor_id
        return min(raw, MOB_LIMIT_MAX)

    def _spawn_mob_at(self, cls: Type[MobEntity], x: int, y: int, floor_id: Optional[int] = None) -> MobEntity:
        mob_id = str(uuid.uuid4())
        # attack_cooldown comes from the mob class, decoupled from movement
        # `speed` (a fast mover chases quicker but does not attack quicker).
        mob = cls(id=mob_id, pos=Position(x=x, y=y), faction=Faction.DUNGEON)
        if floor_id is not None:
            mob.floor_id = floor_id
        return mob

    def _spawn_content(self, floor: FloorState):
        floor_tiles = [
            (x, y)
            for y in range(floor.height)
            for x in range(floor.width)
            if floor.grid[y][x] in [
                TileType.FLOOR,
                TileType.FLOOR_WOOD,
                TileType.FLOOR_WATER,
                TileType.FLOOR_COBBLE,
                TileType.FLOOR_GRASS,
            ]
        ]

        self._spawn_floor_keys(floor)
        blocked_item_tiles = {
            (item.pos.x, item.pos.y) for item in floor.items.values() if item.pos is not None
        }
        if blocked_item_tiles:
            floor_tiles = [pos for pos in floor_tiles if pos not in blocked_item_tiles]
        mob_spawn_tiles = list(floor_tiles)

        if floor.depth % 5 == 0:
            self._spawn_boss(floor, mob_spawn_tiles)

        if floor.depth != 5 and floor.depth != 10:
            if floor.depth <= SEWERS_MAX_FLOOR:
                rotation = self._get_sewers_rotation(floor.depth)
                rare_chance = 0.02
                rare_alts = {
                    Rat: AlbinoRat,
                    Gnoll: GnollExile,
                    Crab: HermitCrab,
                    Slime: CausticSlime,
                }
            elif floor.depth <= PRISON_MAX_FLOOR:
                rotation = self._get_prison_rotation(floor.depth)
                rare_chance = 0.0
                rare_alts = {}
            else:
                rotation = self._get_sewers_rotation(floor.depth)
                rare_chance = 0.02
                rare_alts = {
                    Rat: AlbinoRat,
                    Gnoll: GnollExile,
                    Crab: HermitCrab,
                    Slime: CausticSlime,
                }
            mob_limit = self._get_mob_limit(floor.depth)
            floor.mob_limit = mob_limit

            spawn_count = mob_limit if floor.depth != 1 else min(mob_limit, len(rotation) * 2)
            for i in range(spawn_count):
                if not mob_spawn_tiles:
                    break
                x, y = mob_spawn_tiles.pop(random.randint(0, len(mob_spawn_tiles) - 1))
                cls = rotation[i % len(rotation)]
                rare_cls = rare_alts.get(cls)
                if rare_cls and random.random() < rare_chance:
                    cls = rare_cls
                mob = self._spawn_mob_at(cls, x, y, floor.floor_id)
                floor.mobs[mob.id] = mob

        num_items = 4 + random.randint(0, 3)
        for _ in range(num_items):
            if not floor_tiles:
                break
            x, y = floor_tiles.pop(random.randint(0, len(floor_tiles) - 1))
            item_id = str(uuid.uuid4())

            rand = random.random()
            if rand < 0.2:
                floor.items[item_id] = Weapon(
                    id=item_id,
                    name=random.choice(["Rusty Sword", "Wooden Club", "Dagger"]),
                    pos=Position(x=x, y=y),
                    damage=2 + random.randint(0, 2),
                    range=1,
                    strength_requirement=10 + random.randint(-2, 2),
                    attack_cooldown=3.0 if "Dagger" not in "Rusty Sword, Wooden Club" else 1.5,
                )
            elif rand < 0.3:
                floor.items[item_id] = Bow(
                    id=item_id,
                    name="Old Bow",
                    pos=Position(x=x, y=y),
                    damage=2 + random.randint(0, 2),
                    strength_requirement=10,
                    attack_cooldown=3.5,
                )
            # Thresholds below rescaled by 7/6 after the unique never-dropping

            # Staff's 10%-wide band (rand<0.4) was removed, so armor/throwables/
            # potion/scroll/food keep their original relative proportions instead
            # of armor silently absorbing the freed probability mass.
            elif rand < 0.53:
                armor_tiers = [
                    ClothArmor,
                    LeatherArmor,
                    MailArmor,
                    ScaleArmor,
                ]
                tier_idx = min(len(armor_tiers) - 1, (floor.depth - 1) // 4)
                cls = random.choice(armor_tiers[:tier_idx + 1])
                floor.items[item_id] = cls(id=item_id, pos=Position(x=x, y=y))
            elif rand < 0.59:
                t_rand = random.random()
                if t_rand < 0.5:
                    floor.items[item_id] = Stone(id=item_id, pos=Position(x=x, y=y), damage=1, range=5)
                elif t_rand < 0.8:
                    floor.items[item_id] = ThrowingKnife(id=item_id, pos=Position(x=x, y=y))
                else:
                    floor.items[item_id] = Boomerang(id=item_id, pos=Position(x=x, y=y), damage=3, range=6)
            elif rand < 0.77:
                cls = random.choice(ALL_POTIONS)
                floor.items[item_id] = cls(id=item_id, pos=Position(x=x, y=y))
            elif rand < 0.92:
                cls = random.choice(ALL_SCROLLS)
                floor.items[item_id] = cls(id=item_id, pos=Position(x=x, y=y))
            elif rand < 0.97:
                cls = random.choice(ALL_RUNESTONES)
                floor.items[item_id] = cls(id=item_id, pos=Position(x=x, y=y))
            else:
                cls = random.choice(ALL_FOOD)
                floor.items[item_id] = cls(id=item_id, pos=Position(x=x, y=y))


    def _spawn_floor_keys(self, floor: FloorState):
        for key_id, (x, y) in floor.key_spawns.items():
            item_id = str(uuid.uuid4())
            floor.items[item_id] = Key(
                id=item_id,
                name="Rusty Key",
                pos=Position(x=x, y=y),
                key_id=key_id,
            )

    def _spawn_boss(self, floor: FloorState, floor_tiles: List[Tuple[int, int]]):
        if floor.depth in (5, 10, 15, 20, 25):
            # Bosses for these floors are placed by the boss floor builder (spd_adapter)
            return
        else:
            if not floor_tiles:
                return
            x, y = floor_tiles.pop(random.randint(0, len(floor_tiles) - 1))
            boss_id = str(uuid.uuid4())
            floor.mobs[boss_id] = MobEntity(
                id=boss_id,
                type=EntityType.BOSS,
                name=f"Floor {floor.depth} Boss",
                pos=Position(x=x, y=y),
                hp=100 + (floor.depth * 20),
                max_hp=100 + (floor.depth * 20),
                attack=10 + floor.depth,
                defense=5 + floor.depth,
                attack_cooldown=3.0,
                faction=Faction.DUNGEON,
                exp=10 + floor.depth,
            )
