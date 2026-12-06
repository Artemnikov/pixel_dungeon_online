"""Cleric talents (SPD `Talent` entries and their call sites).

Most Cleric talents come in two forms: the Cleric's own (`register_for("cleric")`)
and the foreign one a hero of another class gets through a Scroll of
Metamorphosis (`register`).
"""

import random
import uuid

from app.engine.entities.buff_type import buff_type
from app.engine.entities.buffs import add_buff, remove_buff
from app.engine.entities.talent_enum import Talent
from app.engine.entities.talent_type import TalentType, register, register_for
from app.engine.game.artifact_charge import charge_artifacts
from app.engine.game.buff_types.cleric import USED_ITEM_TRACKER
from app.engine.game.charm import set_barrier
from app.engine.game.cleric_spell_base import life_linked_ally
from app.engine.game.constants import (
    BLINDNESS_DURATION_SUNRAY_WAND,
    CLEANSE_FOREIGN_ROLL,
    DIVINE_SENSE_CLERIC_RANGE,
    DIVINE_SENSE_CLERIC_RANGE_PER_LEVEL,
    DIVINE_SENSE_FOREIGN_RANGE,
    DIVINE_SENSE_FOREIGN_RANGE_PER_LEVEL,
    ENLIGHTENING_MEAL_CHARGE_BASE,
    ENLIGHTENING_MEAL_DIVISOR,
    HOLY_INTUITION_FOREIGN_BASE,
    HOLY_INTUITION_FOREIGN_PER_LEVEL,
    HOLY_INTUITION_FOREIGN_ROLL,
    LIGHT_READING_UNEQUIPPED_RECHARGE,
    LIGHT_READING_RANKS,
    LIGHT_READING_RING_BONUS,
    PERMANENT_BUFF_DURATION,
    RECALL_INSCRIPTION_LONG_TURNS,
    RECALL_INSCRIPTION_REFUND_BASE,
    RECALL_INSCRIPTION_REFUND_ROLL,
    RECALL_INSCRIPTION_SHORT_TURNS,
    BLESS_FOREIGN_BASE,
    BLESS_FOREIGN_PER_LEVEL,
    SATIATED_SPELLS_BASE_SHIELD,
    SHIELD_OF_LIGHT_FOREIGN_CHANCE,
    SATIATED_SPELLS_FOREIGN_DELAY,
    SATIATED_SPELLS_SHIELD_PER_LEVEL,
    SEARING_LIGHT_BASE_BONUS,
    SEARING_LIGHT_BONUS_PER_LEVEL,
    SEARING_LIGHT_COOLDOWN,
    SUNRAY_WAND_CHANCE_BASE,
    SUNRAY_WAND_CHANCE_PER_LEVEL,
    SUNRAY_WAND_CHANCE_ROLL,
)
from app.engine.game.eating_time import MealTalent

SATIATED_SPELLS_TRACKER = "satiated_spells_tracker"
SEARING_LIGHT_COOLDOWN_BUFF = "searing_light_cooldown"
DIVINE_SENSE_TRACKER = "divine_sense"


class SpellTalent(TalentType):
    """A Cleric talent that gives its Holy Tome spell (SPD `ClericSpell.getSpellList`)."""

    spell_id = ""
    spell_tier = 1

    def spell_list(self, hero, pts, spells, tier):
        if tier == self.spell_tier:
            spells.append(self.spell_id)
        return spells


def _spell_talent(talent, spell_id, tier):
    return register_for("cleric")(type(
        f"{talent.title().replace('_', '')}Spell", (SpellTalent,),
        {"key": talent, "spell_id": spell_id, "spell_tier": tier,
         "__doc__": f"Gives the {spell_id.replace('_', ' ')} spell."}))


for _talent, _tier in (
    (Talent.HOLY_INTUITION, 1), (Talent.SHIELD_OF_LIGHT, 1),
    (Talent.RECALL_INSCRIPTION, 2), (Talent.SUNRAY, 2), (Talent.DIVINE_SENSE, 2), (Talent.BLESS, 2),
    (Talent.CLEANSE, 3), (Talent.HOLY_LANCE, 3), (Talent.HALLOWED_GROUND, 3), (Talent.MNEMONIC_PRAYER, 3),
    (Talent.LAY_ON_HANDS, 3), (Talent.AURA_OF_PROTECTION, 3), (Talent.WALL_OF_LIGHT, 3),
    (Talent.DIVINE_INTERVENTION, 4), (Talent.JUDGEMENT, 4), (Talent.FLASH, 4),
    (Talent.BODY_FORM, 4), (Talent.MIND_FORM, 4), (Talent.SPIRIT_FORM, 4),
    (Talent.BEAMING_RAY, 4), (Talent.LIFE_LINK, 4), (Talent.STASIS, 4),
):
    _spell_talent(_talent, _talent, _tier)



def _shield(pts):
    return SATIATED_SPELLS_BASE_SHIELD + SATIATED_SPELLS_SHIELD_PER_LEVEL * pts


@register_for("cleric")
class SatiatedSpells(TalentType):
    """Eating readies a barrier for the next spell (and the life-linked ally's)."""

    key = Talent.SATIATED_SPELLS
    hook_priority = {"on_food_eaten": 7}

    def on_food_eaten(self, hero, pts, game, food_item):
        add_buff(hero.buffs, SATIATED_SPELLS_TRACKER, PERMANENT_BUFF_DURATION, stack_mode="extend")

    def on_spell_cast(self, hero, pts, game, spell):
        if remove_buff(hero.buffs, SATIATED_SPELLS_TRACKER) is None:
            return
        set_barrier(hero, _shield(pts))
        ally = life_linked_ally(game, hero)
        if ally is not None:
            set_barrier(ally, _shield(pts))


@register
class ForeignSatiatedSpells(TalentType):
    """Metamorphosis: eating shields the hero (3/5), the shield decaying only after 10 turns."""

    key = Talent.SATIATED_SPELLS
    hook_priority = {"on_food_eaten": 7}

    def on_food_eaten(self, hero, pts, game, food_item):
        shield = hero.get_shield("barrier")
        if shield is None or shield.amount <= _shield(pts):
            set_barrier(hero, _shield(pts))
            hero.get_shield("barrier").delay = SATIATED_SPELLS_FOREIGN_DELAY


@register_for("cleric")
class HolyIntuition(SpellTalent):
    key = Talent.HOLY_INTUITION
    spell_id = "holy_intuition"
    spell_tier = 1


@register
class ForeignHolyIntuition(TalentType):
    """Metamorphosis: a cursed item may be sensed just before it is equipped (15/25%)."""

    key = Talent.HOLY_INTUITION

    def equip_refused(self, hero, pts, refused, game, item):
        if (item.cursed and not item.cursed_known
                and random.randrange(HOLY_INTUITION_FOREIGN_ROLL)
                < HOLY_INTUITION_FOREIGN_BASE + HOLY_INTUITION_FOREIGN_PER_LEVEL * pts):
            item.cursed_known = True
            game.add_event("MESSAGE", {"text": "You sense that the item is cursed just before you equip it!",
                                       "color": "positive"}, player_id=hero.id)
            return True
        return refused


def _searing_bonus(pts):
    return SEARING_LIGHT_BASE_BONUS + SEARING_LIGHT_BONUS_PER_LEVEL * pts


@register_for("cleric")
class SearingLight(TalentType):
    """A hit on an Illuminated foe deals +3/+5 damage."""

    key = Talent.SEARING_LIGHT

    def illuminated_hit_bonus(self, hero, pts, dmg):
        return dmg + _searing_bonus(pts)


@register
class ForeignSearingLight(SearingLight):
    """Metamorphosis: a wand's target is illuminated, every 20 turns."""

    def _illuminate(self, hero, game, target):
        if target.faction != hero.faction and not hero.has_buff(SEARING_LIGHT_COOLDOWN_BUFF):
            from app.engine.game.cleric_spells_t1 import illuminate
            illuminate(target)
            add_buff(hero.buffs, SEARING_LIGHT_COOLDOWN_BUFF, SEARING_LIGHT_COOLDOWN, stack_mode="extend")

    def on_wand_proc(self, hero, pts, game, target, wand_level, charges_used):
        self._illuminate(hero, game, target)

    def on_artifact_proc(self, hero, pts, game, target):
        self._illuminate(hero, game, target)


@register_for("cleric")
class ShieldOfLight(SpellTalent):
    key = Talent.SHIELD_OF_LIGHT
    spell_id = "shield_of_light"
    spell_tier = 1


@register
class ForeignShieldOfLight(TalentType):
    """Metamorphosis: a hit from the foe the hero last targeted is 1 lighter 33/50% of the time."""

    key = Talent.SHIELD_OF_LIGHT

    def hit_taken_reduction(self, hero, pts, damage, game, attacker):
        if (hero.target_id is not None and hero.target_id == getattr(attacker, "id", None)
                and random.randrange(SHIELD_OF_LIGHT_FOREIGN_CHANCE) < 1 + pts):
            return damage - 1
        return damage


@register
class ForeignBless(TalentType):
    """Metamorphosis: the hero and her allies hit and dodge 3/5% better."""

    key = Talent.BLESS

    def allied_hit_factor(self, hero, pts, factor):
        return factor * (1.0 + BLESS_FOREIGN_BASE + BLESS_FOREIGN_PER_LEVEL * pts)


@register_for("cleric")
class EnlighteningMeal(MealTalent):
    """Eating charges the Holy Tome by 2/3 or 3/3 of a charge."""

    key = Talent.ENLIGHTENING_MEAL
    hook_priority = {"on_food_eaten": 8}

    def on_food_eaten(self, hero, pts, game, food_item):
        tome = hero.get_holy_tome()
        if tome is not None:
            tome.direct_charge((ENLIGHTENING_MEAL_CHARGE_BASE + pts) / ENLIGHTENING_MEAL_DIVISOR)


@register
class ForeignEnlighteningMeal(MealTalent):
    """Metamorphosis: eating recharges wands and artifacts for 2/3 turns."""

    key = Talent.ENLIGHTENING_MEAL
    hook_priority = {"on_food_eaten": 8}

    def on_food_eaten(self, hero, pts, game, food_item):
        turns = ENLIGHTENING_MEAL_CHARGE_BASE + pts
        add_buff(hero.buffs, "recharging", duration=turns, stack_mode="extend")
        horn = getattr(food_item, "kind", "") == "horn_of_plenty"
        charge_artifacts(game, hero, turns, ignore_kind="horn_of_plenty" if horn else "")


@register_for("cleric")
class RecallInscription(SpellTalent):
    """A used scroll or runestone can be replayed by the spell."""

    key = Talent.RECALL_INSCRIPTION
    spell_id = "recall_inscription"
    spell_tier = 2

    def _track(self, hero, pts, item):
        turns = RECALL_INSCRIPTION_LONG_TURNS if pts == 2 else RECALL_INSCRIPTION_SHORT_TURNS
        buff = add_buff(hero.buffs, USED_ITEM_TRACKER, turns, level=1, stack_mode="extend")
        buff.state.item = type(item)

    def on_scroll_item_used(self, hero, pts, game, scroll):
        self._track(hero, pts, scroll)

    def on_runestone_item_used(self, hero, pts, game, stone):
        self._track(hero, pts, stone)


@register
class ForeignRecallInscription(TalentType):
    """Metamorphosis: a used scroll or runestone comes back 10/15% of the time."""

    key = Talent.RECALL_INSCRIPTION

    def _refund(self, hero, pts, game, item):
        if random.randrange(RECALL_INSCRIPTION_REFUND_ROLL) < RECALL_INSCRIPTION_REFUND_BASE + pts:
            from app.engine.entities.items.actions import _floor_drop
            copy = type(item)(id=str(uuid.uuid4()))
            if not hero.belongings.backpack.collect(copy):
                _floor_drop(game, hero, copy, hero.pos.x, hero.pos.y)
            game.add_event("MESSAGE", {"text": "Your inscription refunded the item!", "color": "positive"},
                           player_id=hero.id)

    def on_scroll_item_used(self, hero, pts, game, scroll):
        self._refund(hero, pts, game, scroll)

    def on_runestone_item_used(self, hero, pts, game, stone):
        if stone.kind == "stone_of_intuition" and hero.intuition_first_use_now:
            return
        self._refund(hero, pts, game, stone)


@register_for("cleric")
class Sunray(SpellTalent):
    key = Talent.SUNRAY
    spell_id = "sunray"
    spell_tier = 2


@register
class ForeignSunray(TalentType):
    """Metamorphosis: a wand's target is blinded 15/25% of the time."""

    key = Talent.SUNRAY

    def _blind(self, hero, pts, target):
        if (target.faction != hero.faction
                and random.randrange(SUNRAY_WAND_CHANCE_ROLL)
                < SUNRAY_WAND_CHANCE_BASE + SUNRAY_WAND_CHANCE_PER_LEVEL * pts):
            add_buff(target.buffs, "blindness", BLINDNESS_DURATION_SUNRAY_WAND, level=1, stack_mode="extend")

    def on_wand_proc(self, hero, pts, game, target, wand_level, charges_used):
        self._blind(hero, pts, target)

    def on_artifact_proc(self, hero, pts, game, target):
        self._blind(hero, pts, target)


@register_for("cleric")
class DivineSense(SpellTalent):
    """Divine Sense senses mobs 8/12 tiles away."""

    key = Talent.DIVINE_SENSE
    spell_id = "divine_sense"
    spell_tier = 2

    def mind_vision_range(self, hero, pts, value):
        if hero.has_buff(DIVINE_SENSE_TRACKER):
            return DIVINE_SENSE_CLERIC_RANGE + DIVINE_SENSE_CLERIC_RANGE_PER_LEVEL * pts
        return value


@register
class ForeignDivineSense(TalentType):
    """Metamorphosis: using an artifact or a wand senses nearby mobs (3/5 tiles) for a turn."""

    key = Talent.DIVINE_SENSE

    def mind_vision_range(self, hero, pts, value):
        if hero.has_buff(DIVINE_SENSE_TRACKER):
            return DIVINE_SENSE_FOREIGN_RANGE + DIVINE_SENSE_FOREIGN_RANGE_PER_LEVEL * pts
        return value

    def _sense(self, hero, game):
        add_buff(hero.buffs, DIVINE_SENSE_TRACKER, game.hero_cooldown(hero) + 1, level=1, stack_mode="extend")
        game._invalidate_fov_cache()

    def on_artifact_used(self, hero, pts, game):
        self._sense(hero, game)

    def on_wand_used(self, hero, pts, game, wand, in_staff):
        self._sense(hero, game)


@register_for("cleric")
class Bless(SpellTalent):
    key = Talent.BLESS
    spell_id = "bless"
    spell_tier = 2


@register_for("cleric")
class Cleanse(SpellTalent):
    key = Talent.CLEANSE
    spell_id = "cleanse"
    spell_tier = 3


@register
class ForeignCleanse(TalentType):
    """Metamorphosis: using an artifact or a wand cleanses every negative effect 10/20/30% of the time."""

    key = Talent.CLEANSE

    def _cleanse(self, hero, pts, game):
        if random.randrange(CLEANSE_FOREIGN_ROLL) >= pts:
            return
        negative = [b.type for b in hero.buffs if b.type != "lost_inventory" and buff_type(b.type).negative]
        for key in negative:
            remove_buff(hero.buffs, key)
        if negative:
            game.add_event("FLARE", {"x": hero.pos.x, "y": hero.pos.y, "color": "#FF4CD2", "radius": 32, "rays": 6},
                           floor_id=hero.floor_id)

    def on_artifact_used(self, hero, pts, game):
        self._cleanse(hero, pts, game)

    def on_wand_used(self, hero, pts, game, wand, in_staff):
        self._cleanse(hero, pts, game)


@register_for("cleric")
class LightReading(TalentType):
    """The Holy Tome is usable, and charges at up to 75% speed, unequipped."""

    key = Talent.LIGHT_READING

    def unequipped_recharge(self, hero, pts, factor, artifact):
        if getattr(artifact, "kind", "") == "holy_tome":
            return factor + LIGHT_READING_UNEQUIPPED_RECHARGE * pts / LIGHT_READING_RANKS
        return factor


@register
class ForeignLightReading(TalentType):
    """Metamorphosis: wands recharge up to 20% faster."""

    key = Talent.LIGHT_READING

    def wand_charge_multiplier(self, hero, pts, mult):
        return mult * (1.0 + LIGHT_READING_RING_BONUS * pts / LIGHT_READING_RANKS)


@register_for("cleric")
class SpiritForm(SpellTalent):
    """`Talent.onTalentUpgraded`: a Spirit Form lending a Ring of Might follows the new level."""

    key = Talent.SPIRIT_FORM
    spell_id = "spirit_form"
    spell_tier = 4

    def on_upgraded(self, hero, pts, game):
        hero.update_ht()


@register
class ForeignSpiritForm(TalentType):
    key = Talent.SPIRIT_FORM

    def on_upgraded(self, hero, pts, game):
        hero.update_ht()


def _spell_talent(talent, spell_id, tier):
    return register_for("cleric")(type(
        f"{talent.title().replace('_', '')}Spell", (SpellTalent,),
        {"key": talent, "spell_id": spell_id, "spell_tier": tier,
         "__doc__": f"Gives the {spell_id.replace('_', ' ')} spell."}))


for _talent, _tier in (
    (Talent.HOLY_LANCE, 3), (Talent.HALLOWED_GROUND, 3), (Talent.MNEMONIC_PRAYER, 3),
    (Talent.LAY_ON_HANDS, 3), (Talent.AURA_OF_PROTECTION, 3), (Talent.WALL_OF_LIGHT, 3),
    (Talent.DIVINE_INTERVENTION, 4), (Talent.JUDGEMENT, 4), (Talent.FLASH, 4),
    (Talent.BODY_FORM, 4), (Talent.MIND_FORM, 4),
    (Talent.BEAMING_RAY, 4), (Talent.LIFE_LINK, 4), (Talent.STASIS, 4),
):
    _spell_talent(_talent, _talent, _tier)
