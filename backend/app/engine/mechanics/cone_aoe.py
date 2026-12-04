# Copyright (C) 2026 ArtemNikov
#
"""Port of SPD `mechanics/ConeAOE.java`: a cone made of ballisticas scanning an arc."""

import math
from typing import List, Set, Tuple

from app.engine.systems.spd_ballistica import Ballistica

Cell = Tuple[int, int]


class ConeAOE:
    """`cells` are the cells the cone's rays cover (source excluded); `outer_rays`
    are the rays to its outer arc."""

    def __init__(self, core: Ballistica, floor, max_dist: float, degrees: float,
                 params: int, char_at=None) -> None:
        self.core_ray = core
        self.rays: List[Ballistica] = []
        self.outer_rays: List[Ballistica] = []
        self.cells: Set[Cell] = set()

        from_x = core.source_pos[0] + 0.5
        from_y = core.source_pos[1] + 0.5
        to_x = core.collision_pos[0] + 0.5
        to_y = core.collision_pos[1] + 0.5
        dist = math.hypot(to_x - from_x, to_y - from_y)
        if dist > max_dist:
            ratio = max_dist / dist
            to_x = from_x + (to_x - from_x) * ratio
            to_y = from_y + (to_y - from_y) * ratio
        radius = math.hypot(to_x - from_x, to_y - from_y) + 0.5

        initial = math.degrees(math.atan2(to_y - from_y, to_x - from_x))
        target_cells: List[Cell] = []
        outer_cells: Set[Cell] = set()
        seen: Set[Cell] = set()

        def scan_cell(angle: float, r: float) -> Cell:
            rad = math.radians(angle)
            sx = from_x + r * math.cos(rad)
            sy = from_y + r * math.sin(rad)
            sx += 0.5 if from_x > sx else -0.5
            sy += 0.5 if from_y > sy else -0.5
            return (max(0, min(math.floor(sx), floor.width - 1)),
                    max(0, min(math.floor(sy), floor.height - 1)))

        a = initial + degrees / 2.0
        while a >= initial - degrees / 2.0:
            cell = scan_cell(a, radius)
            if cell not in seen:
                seen.add(cell)
                target_cells.append(cell)
            outer_cells.add(cell)
            if radius >= 4:
                inner = scan_cell(a, radius - 1)
                if inner not in seen:
                    seen.add(inner)
                    target_cells.append(inner)
            a -= 0.5

        for cell in target_cells:
            ray = Ballistica(core.source_pos, cell, params, floor, char_at)
            self.cells.update(ray.sub_path(1, ray.dist))
            self.rays.append(ray)
            if cell in outer_cells:
                self.outer_rays.append(ray)
