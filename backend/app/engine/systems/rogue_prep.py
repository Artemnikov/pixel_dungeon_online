# Copyright (C) 2026 ArtemNikov
#
"""Assassin Preparation levels (SPD `Preparation.AttackLevel`): pure lookups
over the turns the hero has stayed invisible."""

# Per level: (turns_invisible_required, damage_bonus, damage_rolls_keep_highest).
PREP_LEVELS = (
    (1, 0.10, 1),
    (3, 0.20, 1),
    (5, 0.35, 2),
    (9, 0.50, 3),
)
# KO HP-fraction threshold[level][Enhanced Lethality points].
PREP_KO_THRESHOLDS = (
    (0.03, 0.04, 0.05, 0.06),
    (0.10, 0.13, 0.17, 0.20),
    (0.20, 0.27, 0.33, 0.40),
    (0.50, 0.67, 0.83, 1.00),
)
# Blink distance[level][Assassin's Reach points].
PREP_BLINK_RANGES = (
    (1, 1, 2, 2),
    (2, 3, 4, 5),
    (3, 4, 6, 7),
    (4, 6, 8, 10),
)
PREP_BOSS_KO_DIVISOR = 5.0


def prep_level(turns_invisible: int) -> int:
    """0-based `AttackLevel.getLvl`: the highest level whose turns are met,
    LVL_1 below that."""
    level = 0
    for i, (req, _bonus, _rolls) in enumerate(PREP_LEVELS):
        if turns_invisible >= req:
            level = i
    return level


def prep_damage_bonus(level: int) -> float:
    return PREP_LEVELS[level][1]


def prep_damage_rolls(level: int) -> int:
    return PREP_LEVELS[level][2]


def prep_ko_threshold(level: int, enhanced_lethality: int) -> float:
    return PREP_KO_THRESHOLDS[level][enhanced_lethality]


def prep_blink_range(level: int, assassins_reach: int) -> int:
    return PREP_BLINK_RANGES[level][assassins_reach]
