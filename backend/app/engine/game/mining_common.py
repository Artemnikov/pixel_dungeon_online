# Copyright (C) 2026 ArtemNikov
#
"""Grid helpers shared by the Troll Blacksmith MiningLevel mechanics."""

from __future__ import annotations

from typing import Tuple

Cell = Tuple[int, int]

NEIGHBOURS8: Tuple[Cell, ...] = (
    (-1, -1), (0, -1), (1, -1),
    (-1, 0),           (1, 0),
    (-1, 1),  (0, 1),  (1, 1),
)
