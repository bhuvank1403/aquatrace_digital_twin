"""First-order sensitivity uncertainty propagation using Phase 1 physics directly.

All default parameters are documented synthetic simulation priors, NOT empirically
calibrated field aquifer parameters. Input uncertainties (T, S, Q, H0, structural)
are propagated under independent linearised variance assumptions:
    sigma_y^2 = sum_i ((dy / dx_i) * sigma_x_i)^2
"""

from __future__ import annotations

import math
from typing import Sequence

from aquatrace.hydraulics.superposition import collapse_pumping_schedule, evaluate_points_hydraulics
from aquatrace.schemas.aquifer import AquiferConfig
from aquatrace.schemas.detection import ExpectedResponseUncertaintyConfig, UncertaintyBreakdown
from aquatrace.schemas.wells import PumpingStepEvent, WellConfig


def _segment_interval_flow_variance(
    well: WellConfig,
    points_x_m: Sequence[float],
    points_y_m: Sequence[float],
    time_days: float,
    aquifer: AquiferConfig,
    flow_rel_std: float,
    flow_abs_std_m3_per_day: float,
) -> list[float]:
    """Compute per-interval flow variance without retroactively scaling past intervals by latest Q.

    Decomposes `well.schedule` into active segments [t_k, t_{k+1}] with rate Q_k > 0.
    For each point:
        sigma_Q^2 = (flow_rel_std * sum_k s_k)^2 + sum_k ((s_k / Q_k) * flow_abs_std)^2
    """
    n_pts = len(points_x_m)
    collapsed = collapse_pumping_schedule(well.schedule)
    active_segments: list[tuple[float, float | None, float]] = []
    for idx, (t_start, rate) in enumerate(collapsed):
        if t_start >= time_days - 1e-12:
            break
        t_end = collapsed[idx + 1][0] if idx + 1 < len(collapsed) else None
        if t_end is not None and t_end > time_days:
            t_end = None
        if rate > 0.0:
            active_segments.append((t_start, t_end, rate))

    if not active_segments:
        return [0.0] * n_pts

    sum_s = [0.0] * n_pts
    abs_var = [0.0] * n_pts

    for t_start, t_end, q_seg in active_segments:
        pulse_events = [PumpingStepEvent(time_days=t_start, rate_m3_per_day=q_seg)]
        if t_end is not None:
            pulse_events.append(PumpingStepEvent(time_days=t_end, rate_m3_per_day=0.0))
        pulse_well = well.model_copy(update={"schedule": pulse_events})
        s_seg_arr = evaluate_points_hydraulics([pulse_well], points_x_m, points_y_m, time_days, aquifer)[
            "total_drawdown_m"
        ]
        for i in range(n_pts):
            s_k = max(0.0, float(s_seg_arr[i]))  # type: ignore[index]
            sum_s[i] += s_k
            # Exact linear derivative ds_k / dQ_k = s_k / Q_k
            ds_dq_k = s_k / q_seg
            abs_var[i] += (ds_dq_k * flow_abs_std_m3_per_day) ** 2

    return [(flow_rel_std * sum_s[i]) ** 2 + abs_var[i] for i in range(n_pts)]


def propagate_expected_response_uncertainty(
    obs_wells: Sequence[WellConfig],
    points_x_m: Sequence[float],
    points_y_m: Sequence[float],
    time_days: float,
    aquifer: AquiferConfig,
    expected_drawdowns_m: Sequence[float],
    uncertainty_config: ExpectedResponseUncertaintyConfig,
    flow_history_partial: bool = False,
    current_missing_flow_duration_days: float = 0.0,
    cumulative_missing_flow_duration_days: float = 0.0,
    registered_volume_coverage: str | None = None,
    registered_volume_coverage_ratio: float | None = None,
    flow_electrical_conflict: bool = False,
) -> tuple[list[float], list[UncertaintyBreakdown]]:
    """Propagate 1-sigma expected head uncertainty (m) via Phase 1 physics perturbations."""
    n_pts = len(points_x_m)
    if n_pts == 0:
        return [], []

    any_pumping = any(dd > 1e-12 for dd in expected_drawdowns_m) and len(obs_wells) > 0
    t_val = float(aquifer.transmissivity_m2_per_day)
    s_val = float(aquifer.storativity)

    sigma_t_pts = [0.0] * n_pts
    sigma_s_pts = [0.0] * n_pts
    sigma_q_sq_pts = [0.0] * n_pts

    if any_pumping:
        # 1. Transmissivity central finite-difference sensitivity
        dt_pert = max(1e-6, 0.01 * t_val)
        t_plus = t_val + dt_pert
        t_minus = max(1e-6, t_val - dt_pert)
        dd_tp = evaluate_points_hydraulics(
            obs_wells, points_x_m, points_y_m, time_days, aquifer.model_copy(update={"transmissivity_m2_per_day": t_plus})
        )["total_drawdown_m"]
        dd_tm = evaluate_points_hydraulics(
            obs_wells, points_x_m, points_y_m, time_days, aquifer.model_copy(update={"transmissivity_m2_per_day": t_minus})
        )["total_drawdown_m"]
        sigma_t_in = uncertainty_config.transmissivity_rel_std * t_val
        for i in range(n_pts):
            ds_dt = (float(dd_tp[i]) - float(dd_tm[i])) / (t_plus - t_minus)  # type: ignore[index]
            sigma_t_pts[i] = abs(ds_dt) * sigma_t_in

        # 2. Storativity central finite-difference sensitivity
        ds_pert = max(1e-12, 0.01 * s_val)
        s_plus = min(0.999999, s_val + ds_pert)
        s_minus = max(1e-12, s_val - ds_pert)
        dd_sp = evaluate_points_hydraulics(
            obs_wells, points_x_m, points_y_m, time_days, aquifer.model_copy(update={"storativity": s_plus})
        )["total_drawdown_m"]
        dd_sm = evaluate_points_hydraulics(
            obs_wells, points_x_m, points_y_m, time_days, aquifer.model_copy(update={"storativity": s_minus})
        )["total_drawdown_m"]
        sigma_s_in = uncertainty_config.storativity_rel_std * s_val
        for i in range(n_pts):
            ds_ds = (float(dd_sp[i]) - float(dd_sm[i])) / (s_plus - s_minus)  # type: ignore[index]
            sigma_s_pts[i] = abs(ds_ds) * sigma_s_in

        # 3. Per-interval registered flow sensitivity summed in quadrature across monitored wells
        for well in obs_wells:
            w_vars = _segment_interval_flow_variance(
                well=well,
                points_x_m=points_x_m,
                points_y_m=points_y_m,
                time_days=time_days,
                aquifer=aquifer,
                flow_rel_std=uncertainty_config.flow_rel_std,
                flow_abs_std_m3_per_day=uncertainty_config.flow_abs_std_m3_per_day,
            )
            for i in range(n_pts):
                sigma_q_sq_pts[i] += w_vars[i]

    sigma_h0 = float(uncertainty_config.baseline_head_std_m)
    exp_uncertainties: list[float] = []
    breakdowns: list[UncertaintyBreakdown] = []

    effective_miss_dur = max(float(current_missing_flow_duration_days), float(cumulative_missing_flow_duration_days))

    for i in range(n_pts):
        exp_dd = max(0.0, float(expected_drawdowns_m[i]))
        sigma_q = math.sqrt(max(0.0, sigma_q_sq_pts[i]))
        sigma_struct = math.hypot(
            uncertainty_config.structural_model_floor_m,
            uncertainty_config.structural_model_rel_std * exp_dd,
        )

        cov_var = 0.0
        has_partial_cov = flow_history_partial or (registered_volume_coverage == "partial")
        if has_partial_cov:
            cov_gap_frac = (
                max(0.0, 1.0 - float(registered_volume_coverage_ratio))
                if registered_volume_coverage_ratio is not None
                else 0.0
            )
            missing_factor = 1.0 + min(2.0, effective_miss_dur * 10.0)
            pen = (
                uncertainty_config.partial_flow_base_std_m * (1.0 + cov_gap_frac)
                + uncertainty_config.partial_flow_rel_penalty * exp_dd * missing_factor
            )
            cov_var += pen**2

        if registered_volume_coverage == "unavailable":
            cov_var += uncertainty_config.partial_flow_base_std_m**2

        if flow_electrical_conflict:
            cov_var += uncertainty_config.flow_electrical_conflict_std_m**2

        sigma_cov = math.sqrt(max(0.0, cov_var))
        total_exp_var = (
            sigma_t_pts[i] ** 2
            + sigma_s_pts[i] ** 2
            + sigma_q**2
            + sigma_h0**2
            + sigma_struct**2
            + sigma_cov**2
        )
        exp_uncertainties.append(math.sqrt(max(0.0, total_exp_var)))
        breakdowns.append(
            UncertaintyBreakdown(
                transmissivity_std_m=sigma_t_pts[i],
                storativity_std_m=sigma_s_pts[i],
                flow_std_m=sigma_q,
                baseline_head_std_m=sigma_h0,
                structural_std_m=sigma_struct,
                coverage_and_quality_std_m=sigma_cov,
                observed_head_std_m=None,
            )
        )

    return exp_uncertainties, breakdowns
