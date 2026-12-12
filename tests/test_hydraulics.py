"""Physics, superposition, gradient, Darcy flux, and unit-conversion verification tests."""

from __future__ import annotations

import math

import numpy as np
import pytest
from scipy.integrate import quad

from aquatrace.hydraulics import (
    evaluate_points_hydraulics,
    evaluate_spatial_field,
    evaluate_well_drawdown,
    hours_to_days,
    lpm_to_m3_per_day,
    m3_per_day_to_lpm,
    minutes_to_days,
    theis_drawdown,
    theis_drawdown_gradient_cartesian,
)
from aquatrace.schemas.aquifer import AquiferConfig, GridConfig, PrescribedBackgroundTrend
from aquatrace.schemas.wells import PumpingStepEvent, WellConfig


def test_theis_matches_independent_numerical_quadrature() -> None:
    q = 240.0
    t_coef = 150.0
    s_coef = 2.5e-4
    for r in (0.2, 12.0, 55.0):
        for dt in (0.01, 0.25, 2.0):
            u = (r * r * s_coef) / (4.0 * t_coef * dt)
            w_quad, _ = quad(lambda xi: math.exp(-xi) / xi, u, math.inf, epsrel=1e-13)
            s_ref = (q / (4.0 * math.pi * t_coef)) * w_quad
            s_calc = float(theis_drawdown(q, r, dt, t_coef, s_coef))
            assert math.isclose(s_calc, s_ref, rel_tol=1e-11, abs_tol=1e-15)


def test_zero_flow_zero_time_and_monotonic_limits() -> None:
    assert float(theis_drawdown(0.0, 25.0, 1.0, 120.0, 2e-4)) == 0.0
    assert float(theis_drawdown(180.0, 25.0, 0.0, 120.0, 2e-4)) == 0.0
    assert float(theis_drawdown(180.0, 25.0, -0.5, 120.0, 2e-4)) == 0.0

    # Rate monotonicity
    s_lo = float(theis_drawdown(100.0, 30.0, 1.0, 120.0, 2e-4))
    s_hi = float(theis_drawdown(200.0, 30.0, 1.0, 120.0, 2e-4))
    assert math.isclose(s_hi, 2.0 * s_lo, rel_tol=1e-12)

    # Distance monotonicity
    s_near = float(theis_drawdown(150.0, 10.0, 1.0, 120.0, 2e-4))
    s_far = float(theis_drawdown(150.0, 80.0, 1.0, 120.0, 2e-4))
    assert s_near > s_far > 0.0

    # Underflow boundary stability at large t / tiny u
    s_huge_t = float(theis_drawdown(100.0, 0.15, 1e12, 120.0, 2e-4))
    assert math.isfinite(s_huge_t) and s_huge_t > 0.0


def test_invalid_physical_parameters_rejected() -> None:
    with pytest.raises(ValueError):
        theis_drawdown(100.0, 10.0, 1.0, 0.0, 2e-4)
    with pytest.raises(ValueError):
        theis_drawdown(100.0, 10.0, 1.0, -10.0, 2e-4)
    with pytest.raises(ValueError):
        theis_drawdown(100.0, 10.0, 1.0, 120.0, 0.0)
    with pytest.raises(ValueError):
        theis_drawdown(100.0, 10.0, 1.0, 120.0, 1.0)
    with pytest.raises(ValueError):
        theis_drawdown(100.0, 0.0, 1.0, 120.0, 2e-4)
    with pytest.raises(ValueError):
        theis_drawdown(math.nan, 10.0, 1.0, 120.0, 2e-4)


def test_superposition_multiwell_and_recovery_physics() -> None:
    aq = AquiferConfig(transmissivity_m2_per_day=120.0, storativity=2e-4, initial_head_m=45.0)
    w1 = WellConfig(
        well_id="w1",
        label="W1",
        x_m=-20.0,
        y_m=0.0,
        schedule=[
            PumpingStepEvent(time_days=0.1, rate_m3_per_day=180.0),
            PumpingStepEvent(time_days=1.0, rate_m3_per_day=0.0),
        ],
    )
    w2 = WellConfig(
        well_id="w2",
        label="W2",
        x_m=25.0,
        y_m=15.0,
        schedule=[PumpingStepEvent(time_days=0.4, rate_m3_per_day=140.0)],
    )

    res_at_stop = evaluate_points_hydraulics([w1], [5.0], [5.0], 1.0, aq)
    res_post = evaluate_points_hydraulics([w1], [5.0], [5.0], 1.6, aq)
    s_stop = float(res_at_stop["total_drawdown_m"][0])  # type: ignore[index]
    s_post = float(res_post["total_drawdown_m"][0])  # type: ignore[index]
    assert s_stop > s_post > 0.0  # Asymptotic recovery (never instantaneous zero jump)

    # Combined drawdown equals sum of individual well contributions
    both = evaluate_points_hydraulics([w1, w2], [5.0], [5.0], 1.2, aq)
    contribs = both["well_contributions_m"]  # type: ignore[assignment]
    s_both = float(both["total_drawdown_m"][0])  # type: ignore[index]
    assert math.isclose(s_both, float(contribs["w1"][0] + contribs["w2"][0]), rel_tol=1e-12)

    # Near-well effective radius clamping (at well center r=0 -> clamped to r_w)
    s_center, _, _ = evaluate_well_drawdown(w1, -20.0, 0.0, 0.5, aq)
    s_rw, _, _ = evaluate_well_drawdown(w1, -20.0 + w1.effective_radius_m, 0.0, 0.5, aq)
    assert math.isclose(float(s_center), float(s_rw), rel_tol=1e-12)


def test_analytical_gradients_darcy_flux_and_pore_velocity_separation() -> None:
    aq = AquiferConfig(transmissivity_m2_per_day=120.0, storativity=2e-4, initial_head_m=45.0, thickness_m=25.0)
    dx, dy = 20.0, -15.0
    eps = 1e-5
    dsx, dsy = theis_drawdown_gradient_cartesian(200.0, dx, dy, 0.15, 0.8, aq.transmissivity_m2_per_day, aq.storativity)
    fd_x = (
        float(theis_drawdown(200.0, math.hypot(dx + eps, dy), 0.8, 120.0, 2e-4))
        - float(theis_drawdown(200.0, math.hypot(dx - eps, dy), 0.8, 120.0, 2e-4))
    ) / (2 * eps)
    fd_y = (
        float(theis_drawdown(200.0, math.hypot(dx, dy + eps), 0.8, 120.0, 2e-4))
        - float(theis_drawdown(200.0, math.hypot(dx, dy - eps), 0.8, 120.0, 2e-4))
    ) / (2 * eps)
    assert math.isclose(float(dsx), fd_x, rel_tol=1e-6)
    assert math.isclose(float(dsy), fd_y, rel_tol=1e-6)

    # Pore velocity is None unless effective_porosity is explicitly provided
    w = WellConfig(well_id="w1", label="W1", x_m=0.0, y_m=0.0, schedule=[PumpingStepEvent(time_days=0.0, rate_m3_per_day=180.0)])
    grid = GridConfig(x_min_m=-50, x_max_m=50, y_min_m=-50, y_max_m=50, nx=11, ny=11)
    snap_no_por = evaluate_spatial_field([w], grid, 0.5, 1, aq)
    assert snap_no_por.pore_velocity_x_m_per_day is None

    aq_por = aq.model_copy(update={"effective_porosity": 0.25})
    snap_por = evaluate_spatial_field([w], grid, 0.5, 1, aq_por, PrescribedBackgroundTrend(mode="linear", linear_rate_m_per_day=-0.1))
    assert snap_por.pore_velocity_x_m_per_day is not None
    qx = np.asarray(snap_por.darcy_flux_x_m_per_day)
    vx = np.asarray(snap_por.pore_velocity_x_m_per_day)
    assert np.allclose(vx, qx / 0.25, rtol=1e-12)


def test_unit_conversions_and_validation() -> None:
    assert math.isclose(lpm_to_m3_per_day(100.0), 144.0, rel_tol=1e-12)
    assert math.isclose(m3_per_day_to_lpm(144.0), 100.0, rel_tol=1e-12)
    assert math.isclose(minutes_to_days(1440.0), 1.0, rel_tol=1e-12)
    assert math.isclose(hours_to_days(12.0), 0.5, rel_tol=1e-12)
    with pytest.raises(ValueError):
        lpm_to_m3_per_day(math.inf)
