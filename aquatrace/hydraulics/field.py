"""2D spatial grid evaluation for hydraulic head, drawdown, gradients, and Darcy flux."""

from __future__ import annotations

from typing import Sequence

import numpy as np

from aquatrace.hydraulics.superposition import evaluate_background_head_offset, evaluate_well_drawdown
from aquatrace.schemas.aquifer import AquiferConfig, GridConfig, PrescribedBackgroundTrend
from aquatrace.schemas.ground_truth import HydraulicFieldSnapshot
from aquatrace.schemas.wells import WellConfig


def evaluate_spatial_field(
    wells: Sequence[WellConfig],
    grid: GridConfig,
    time_days: float,
    step_index: int,
    aquifer: AquiferConfig,
    background_trend: PrescribedBackgroundTrend | None = None,
    is_ground_truth: bool = True,
) -> HydraulicFieldSnapshot:
    """Evaluate full 2D grid potentiometric head, gradients, and Darcy flux q = -K * grad(H).

    Note: Darcy specific discharge q (m/d) uses hydraulic conductivity K = T / b.
    Pore-water velocity v = q / n_e is computed ONLY when effective_porosity is configured
    and kept explicitly separate from Darcy flux.
    """
    x_coords = np.linspace(grid.x_min_m, grid.x_max_m, grid.nx, dtype=np.float64)
    y_coords = np.linspace(grid.y_min_m, grid.y_max_m, grid.ny, dtype=np.float64)
    grid_x, grid_y = np.meshgrid(x_coords, y_coords, indexing="xy")

    bg_offset = evaluate_background_head_offset(background_trend, time_days)
    total_s = np.zeros_like(grid_x, dtype=np.float64)
    grad_sx = np.zeros_like(grid_x, dtype=np.float64)
    grad_sy = np.zeros_like(grid_x, dtype=np.float64)
    per_well_dd: dict[str, list[list[float]]] = {}

    for well in wells:
        s_w, dsx, dsy = evaluate_well_drawdown(
            well, grid_x, grid_y, time_days, aquifer, include_gradient=True
        )
        per_well_dd[well.well_id] = s_w.tolist()
        total_s += s_w
        if dsx is not None and dsy is not None:
            grad_sx += dsx
            grad_sy += dsy

    head_m = float(aquifer.initial_head_m) + bg_offset - total_s
    grad_hx = -grad_sx
    grad_hy = -grad_sy

    # Hydraulic conductivity K = T / b (m/d); Darcy flux q = -K * grad(H) = +K * grad(s)
    k_m_per_day = float(aquifer.transmissivity_m2_per_day) / float(aquifer.thickness_m)
    darcy_x = -k_m_per_day * grad_hx
    darcy_y = -k_m_per_day * grad_hy

    pore_vx: list[list[float]] | None = None
    pore_vy: list[list[float]] | None = None
    if aquifer.effective_porosity is not None:
        n_e = float(aquifer.effective_porosity)
        pore_vx = (darcy_x / n_e).tolist()
        pore_vy = (darcy_y / n_e).tolist()

    return HydraulicFieldSnapshot(
        timestamp_days=float(time_days),
        step_index=int(step_index),
        is_ground_truth=is_ground_truth,
        x_coords_m=x_coords.tolist(),
        y_coords_m=y_coords.tolist(),
        head_m=head_m.tolist(),
        total_drawdown_m=total_s.tolist(),
        per_well_drawdown_m=per_well_dd,
        grad_head_x=grad_hx.tolist(),
        grad_head_y=grad_hy.tolist(),
        darcy_flux_x_m_per_day=darcy_x.tolist(),
        darcy_flux_y_m_per_day=darcy_y.tolist(),
        pore_velocity_x_m_per_day=pore_vx,
        pore_velocity_y_m_per_day=pore_vy,
        background_head_offset_m=bg_offset,
    )
