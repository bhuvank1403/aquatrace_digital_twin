"""Theis (1935) analytical transient drawdown and Cartesian gradient kernels (SI-day units).

Model limitations (explicit):
- Idealized homogeneous, isotropic, uniform-thickness, laterally infinite confined aquifer.
- Neglects wellbore storage, skin factor, partial penetration, and turbulent well losses.
"""

from __future__ import annotations

import math
from typing import Union

import numpy as np
from scipy.special import exp1

ArrayLike = Union[float, np.ndarray]


def validate_aquifer_params(transmissivity_m2_per_day: float, storativity: float) -> tuple[float, float]:
    """Validate confined aquifer transmissivity T > 0 and storativity S in (0, 1)."""
    if not math.isfinite(transmissivity_m2_per_day) or transmissivity_m2_per_day <= 0.0:
        raise ValueError(
            f"transmissivity_m2_per_day must be finite and > 0, got {transmissivity_m2_per_day!r}"
        )
    if not math.isfinite(storativity) or storativity <= 0.0 or storativity >= 1.0:
        raise ValueError(f"storativity must be finite and in (0, 1), got {storativity!r}")
    return float(transmissivity_m2_per_day), float(storativity)


def effective_radial_distance(
    dx: ArrayLike,
    dy: ArrayLike,
    effective_radius_m: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute Euclidean distance and wellbore-clamped effective radius max(r, r_w)."""
    if not math.isfinite(effective_radius_m) or effective_radius_m <= 0.0:
        raise ValueError(f"effective_radius_m must be finite and > 0, got {effective_radius_m!r}")
    dx_arr = np.asarray(dx, dtype=np.float64)
    dy_arr = np.asarray(dy, dtype=np.float64)
    if not (np.all(np.isfinite(dx_arr)) and np.all(np.isfinite(dy_arr))):
        raise ValueError("Coordinate offsets dx and dy must be finite.")
    raw_r = np.hypot(dx_arr, dy_arr)
    eff_r = np.maximum(raw_r, float(effective_radius_m))
    return raw_r, eff_r


def theis_drawdown(
    pumping_rate_m3_per_day: float,
    distance_m: ArrayLike,
    elapsed_time_days: ArrayLike,
    transmissivity_m2_per_day: float,
    storativity: float,
) -> np.ndarray:
    """Evaluate s(r, t) = (Q / (4*pi*T)) * E1(u), where u = r^2 * S / (4 * T * t)."""
    t_val, s_val = validate_aquifer_params(transmissivity_m2_per_day, storativity)
    if not math.isfinite(pumping_rate_m3_per_day):
        raise ValueError(f"pumping_rate_m3_per_day must be finite, got {pumping_rate_m3_per_day!r}")

    r_arr = np.asarray(distance_m, dtype=np.float64)
    dt_arr = np.asarray(elapsed_time_days, dtype=np.float64)
    if not np.all(np.isfinite(r_arr)) or np.any(r_arr <= 0.0):
        raise ValueError("distance_m must be strictly positive (> 0) and finite.")
    if not np.all(np.isfinite(dt_arr)):
        raise ValueError("elapsed_time_days must be finite.")

    r_b, dt_b = np.broadcast_arrays(r_arr, dt_arr)
    out = np.zeros(r_b.shape, dtype=np.float64)

    if pumping_rate_m3_per_day == 0.0:
        return out

    active = dt_b > 0.0
    if not np.any(active):
        return out

    u = (np.square(r_b[active]) * s_val) / (4.0 * t_val * dt_b[active])
    u = np.maximum(u, np.finfo(np.float64).tiny)
    well_fn = exp1(u)
    drawdown = (float(pumping_rate_m3_per_day) / (4.0 * math.pi * t_val)) * well_fn
    if not np.all(np.isfinite(drawdown)):
        raise FloatingPointError("Non-finite drawdown encountered in Theis evaluation.")

    out[active] = drawdown
    return out


def theis_drawdown_gradient_cartesian(
    pumping_rate_m3_per_day: float,
    dx: ArrayLike,
    dy: ArrayLike,
    effective_radius_m: float,
    elapsed_time_days: float,
    transmissivity_m2_per_day: float,
    storativity: float,
) -> tuple[np.ndarray, np.ndarray]:
    """Analytical drawdown gradient (ds/dx, ds/dy) outside wellbore radius r > r_w."""
    t_val, s_val = validate_aquifer_params(transmissivity_m2_per_day, storativity)
    if not math.isfinite(pumping_rate_m3_per_day):
        raise ValueError("pumping_rate_m3_per_day must be finite.")
    if not math.isfinite(elapsed_time_days):
        raise ValueError("elapsed_time_days must be finite.")

    raw_r, _ = effective_radial_distance(dx, dy, effective_radius_m)
    dx_b, dy_b = np.broadcast_arrays(np.asarray(dx, dtype=np.float64), np.asarray(dy, dtype=np.float64))
    dsx = np.zeros(dx_b.shape, dtype=np.float64)
    dsy = np.zeros(dx_b.shape, dtype=np.float64)

    if pumping_rate_m3_per_day == 0.0 or elapsed_time_days <= 0.0:
        return dsx, dsy

    outside = raw_r > float(effective_radius_m)
    if not np.any(outside):
        return dsx, dsy

    r_sq = np.square(raw_r[outside])
    u = (r_sq * s_val) / (4.0 * t_val * float(elapsed_time_days))
    factor = -(float(pumping_rate_m3_per_day) / (2.0 * math.pi * t_val * r_sq)) * np.exp(-u)
    dsx[outside] = factor * dx_b[outside]
    dsy[outside] = factor * dy_b[outside]
    return dsx, dsy
