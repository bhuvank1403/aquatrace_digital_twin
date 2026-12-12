"""Spatial and temporal superposition for multiple wells and pumping recovery."""

from __future__ import annotations

import math
from typing import Sequence

import numpy as np

from aquatrace.hydraulics.theis import (
    effective_radial_distance,
    theis_drawdown,
    theis_drawdown_gradient_cartesian,
)
from aquatrace.schemas.aquifer import AquiferConfig, PrescribedBackgroundTrend
from aquatrace.schemas.wells import PumpingStepEvent, WellConfig


def collapse_pumping_schedule(schedule: Sequence[PumpingStepEvent]) -> list[tuple[float, float]]:
    """Canonicalize chronological schedule events with last-event-wins at equal timestamps."""
    if not schedule:
        return []
    ordered = sorted(schedule, key=lambda ev: float(ev.time_days))
    collapsed: list[tuple[float, float]] = []
    for ev in ordered:
        t = float(ev.time_days)
        r = float(ev.rate_m3_per_day)
        if collapsed and abs(collapsed[-1][0] - t) <= 1e-12:
            collapsed[-1] = (t, r)
        else:
            collapsed.append((t, r))
    return collapsed


def active_pumping_rate_at_time(schedule: Sequence[PumpingStepEvent], time_days: float) -> float:
    """Evaluate active piecewise-constant rate Q(t) with right-continuous step semantics."""
    if time_days < 0.0:
        return 0.0
    rate = 0.0
    for ev_time, ev_rate in collapse_pumping_schedule(schedule):
        if ev_time <= time_days + 1e-12:
            rate = ev_rate
        else:
            break
    return rate


def compute_pumping_deltas(schedule: Sequence[PumpingStepEvent]) -> list[tuple[float, float]]:
    """Convert schedule into chronological step changes (tau, delta_Q)."""
    collapsed = collapse_pumping_schedule(schedule)
    deltas: list[tuple[float, float]] = []
    prev_rate = 0.0
    for ev_time, ev_rate in collapsed:
        dq = ev_rate - prev_rate
        if dq != 0.0:
            deltas.append((ev_time, dq))
        prev_rate = ev_rate
    return deltas


def evaluate_background_head_offset(trend: PrescribedBackgroundTrend | None, time_days: float) -> float:
    """Evaluate prescribed external background head offset delta_h_bg(t) (NOT solved recharge)."""
    if trend is None or trend.mode == "none":
        return 0.0
    if not math.isfinite(time_days) or time_days < 0.0:
        raise ValueError(f"time_days must be finite and >= 0, got {time_days!r}")
    if trend.mode == "linear":
        return float(trend.linear_rate_m_per_day * time_days)
    if trend.mode == "sinusoidal":
        phase = 2.0 * math.pi * time_days / trend.period_days
        return float(trend.amplitude_m * math.sin(phase))
    raise ValueError(f"Unsupported background trend mode: {trend.mode!r}")


def evaluate_well_drawdown(
    well: WellConfig,
    x_m: np.ndarray | float,
    y_m: np.ndarray | float,
    time_days: float,
    aquifer: AquiferConfig,
    include_gradient: bool = False,
) -> tuple[np.ndarray, np.ndarray | None, np.ndarray | None]:
    """Evaluate temporal-superposition drawdown and optional drawdown gradient for one well."""
    if not math.isfinite(time_days) or time_days < 0.0:
        raise ValueError(f"time_days must be finite and >= 0, got {time_days!r}")

    x_arr = np.asarray(x_m, dtype=np.float64)
    y_arr = np.asarray(y_m, dtype=np.float64)
    x_b, y_b = np.broadcast_arrays(x_arr, y_arr)

    dx = x_b - well.x_m
    dy = y_b - well.y_m
    _, eff_r = effective_radial_distance(dx, dy, well.effective_radius_m)

    total_s = np.zeros(x_b.shape, dtype=np.float64)
    grad_sx = np.zeros(x_b.shape, dtype=np.float64) if include_gradient else None
    grad_sy = np.zeros(x_b.shape, dtype=np.float64) if include_gradient else None

    for ev_time, dq in compute_pumping_deltas(well.schedule):
        dt = time_days - ev_time
        if dt <= 0.0:
            break
        total_s += theis_drawdown(
            pumping_rate_m3_per_day=dq,
            distance_m=eff_r,
            elapsed_time_days=dt,
            transmissivity_m2_per_day=aquifer.transmissivity_m2_per_day,
            storativity=aquifer.storativity,
        )
        if include_gradient and grad_sx is not None and grad_sy is not None:
            dsx, dsy = theis_drawdown_gradient_cartesian(
                pumping_rate_m3_per_day=dq,
                dx=dx,
                dy=dy,
                effective_radius_m=well.effective_radius_m,
                elapsed_time_days=dt,
                transmissivity_m2_per_day=aquatrace_t(aquifer),
                storativity=aquifer.storativity,
            )
            grad_sx += dsx
            grad_sy += dsy

    total_s = np.where((total_s < 0.0) & (total_s > -1e-12), 0.0, total_s)
    return total_s, grad_sx, grad_sy


def aquatrace_t(aquifer: AquiferConfig) -> float:
    return float(aquifer.transmissivity_m2_per_day)


def evaluate_points_hydraulics(
    wells: Sequence[WellConfig],
    points_x_m: np.ndarray | Sequence[float],
    points_y_m: np.ndarray | Sequence[float],
    time_days: float,
    aquifer: AquiferConfig,
    background_trend: PrescribedBackgroundTrend | None = None,
) -> dict[str, object]:
    """Evaluate total head, total drawdown, and per-well drawdown contributions at points."""
    px = np.asarray(points_x_m, dtype=np.float64)
    py = np.asarray(points_y_m, dtype=np.float64)
    if px.shape != py.shape:
        raise ValueError("points_x_m and points_y_m must have identical shapes.")

    bg_offset = evaluate_background_head_offset(background_trend, time_days)
    total_drawdown = np.zeros(px.shape, dtype=np.float64)
    per_well: dict[str, np.ndarray] = {}
    for w in wells:
        s_w, _, _ = evaluate_well_drawdown(w, px, py, time_days, aquifer, include_gradient=False)
        per_well[w.well_id] = s_w
        total_drawdown += s_w

    head_m = float(aquifer.initial_head_m) + bg_offset - total_drawdown
    return {
        "head_m": head_m,
        "total_drawdown_m": total_drawdown,
        "well_contributions_m": per_well,
        "background_head_offset_m": bg_offset,
    }
