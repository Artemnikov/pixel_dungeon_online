# Copyright (C) 2026 ArtemNikov
#
"""SPD `Food.eatingTime`: `TIME_TO_EAT`, `TIME_TO_EAT - 2` while the hero has
any of the six meal talents (Berry and Supply Ration start from 1 and bottom
out at 0). Each meal talent folds in the same shortened time, so holding
several never shortens it further."""
from typing import Any

from app.engine.entities.talent_type import TalentType
from app.engine.game.constants import (
    MEAL_TALENT_EATING_TIME_REDUCTION,
    SHORT_FOOD_EATING_TIME,
    SHORT_FOOD_KINDS,
    TIME_TO_EAT,
)


def base_eating_time(food_item: Any) -> float:
    return SHORT_FOOD_EATING_TIME if getattr(food_item, "kind", "") in SHORT_FOOD_KINDS else TIME_TO_EAT


class MealTalent(TalentType):
    """Mixin for Iron Stomach and the five meal talents: eating is quicker."""

    def eating_time(self, hero, pts, value, food_item):
        return min(value, max(0.0, base_eating_time(food_item) - MEAL_TALENT_EATING_TIME_REDUCTION))
