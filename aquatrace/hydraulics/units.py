"""Explicit SI-day internal unit conversions with finite validation."""

from __future__ import annotations

import math

SECONDS_PER_DAY = 86400.0
MINUTES_PER_DAY = 1440.0
HOURS_PER_DAY = 24.0
LITERS_PER_M3 = 1000.0


def _require_finite(value: float, name: str = "value") -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(float(value)):
        raise ValueError(f"{name} must be a finite real number, got {value!r}")
    return float(value)


def lpm_to_m3_per_day(flow_lpm: float) -> float:
    """Convert litres per minute (L/min) to cubic metres per day (m^3/d)."""
    v = _require_finite(flow_lpm, "flow_lpm")
    return v * MINUTES_PER_DAY / LITERS_PER_M3


def m3_per_day_to_lpm(flow_m3_per_day: float) -> float:
    """Convert cubic metres per day (m^3/d) to litres per minute (L/min)."""
    v = _require_finite(flow_m3_per_day, "flow_m3_per_day")
    return v * LITERS_PER_M3 / MINUTES_PER_DAY


def m3_per_hour_to_m3_per_day(flow_m3_per_hour: float) -> float:
    """Convert m^3/h to m^3/d."""
    v = _require_finite(flow_m3_per_hour, "flow_m3_per_hour")
    return v * HOURS_PER_DAY


def m3_per_day_to_m3_per_hour(flow_m3_per_day: float) -> float:
    """Convert m^3/d to m^3/h."""
    v = _require_finite(flow_m3_per_day, "flow_m3_per_day")
    return v / HOURS_PER_DAY


def minutes_to_days(minutes: float) -> float:
    """Convert minutes to days."""
    v = _require_finite(minutes, "minutes")
    return v / MINUTES_PER_DAY


def hours_to_days(hours: float) -> float:
    """Convert hours to days."""
    v = _require_finite(hours, "hours")
    return v / HOURS_PER_DAY
