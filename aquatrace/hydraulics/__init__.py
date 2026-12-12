"""Confined-aquifer Analytical Hydraulics Package (SI-day units)."""

from aquatrace.hydraulics.field import evaluate_spatial_field
from aquatrace.hydraulics.superposition import (
    active_pumping_rate_at_time,
    collapse_pumping_schedule,
    compute_pumping_deltas,
    evaluate_background_head_offset,
    evaluate_points_hydraulics,
    evaluate_well_drawdown,
)
from aquatrace.hydraulics.theis import (
    effective_radial_distance,
    theis_drawdown,
    theis_drawdown_gradient_cartesian,
    validate_aquifer_params,
)
from aquatrace.hydraulics.units import (
    hours_to_days,
    lpm_to_m3_per_day,
    m3_per_day_to_lpm,
    m3_per_day_to_m3_per_hour,
    m3_per_hour_to_m3_per_day,
    minutes_to_days,
)

__all__ = [
    "active_pumping_rate_at_time",
    "collapse_pumping_schedule",
    "compute_pumping_deltas",
    "effective_radial_distance",
    "evaluate_background_head_offset",
    "evaluate_points_hydraulics",
    "evaluate_spatial_field",
    "evaluate_well_drawdown",
    "hours_to_days",
    "lpm_to_m3_per_day",
    "m3_per_day_to_lpm",
    "m3_per_day_to_m3_per_hour",
    "m3_per_hour_to_m3_per_day",
    "minutes_to_days",
    "theis_drawdown",
    "theis_drawdown_gradient_cartesian",
    "validate_aquifer_params",
]
