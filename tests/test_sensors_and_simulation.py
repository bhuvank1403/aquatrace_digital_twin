"""Tests for deterministic clock, virtual sensors, exact & observable integration, and scenarios."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from aquatrace.scenarios import list_scenarios, load_scenario
from aquatrace.schemas.telemetry import ChannelStatus
from aquatrace.schemas.wells import PumpingStepEvent, VirtualSensorConfig
from aquatrace.simulation import (
    ClockState,
    RegisteredFlowIntegrator,
    SimulationSession,
    integrate_schedule_volume,
)


def test_exact_true_volume_integration_and_session_truth() -> None:
    # 180 m^3/day on [0.25, 2.0] d -> 315.0 m^3 exact
    s2_sched = [PumpingStepEvent(time_days=0.25, rate_m3_per_day=180.0)]
    assert math.isclose(integrate_schedule_volume(s2_sched, 0.0, 2.0), 315.0, rel_tol=1e-12)

    # Off-grid start and stop inside intervals
    multi = [
        PumpingStepEvent(time_days=0.1, rate_m3_per_day=100.0),
        PumpingStepEvent(time_days=0.45, rate_m3_per_day=200.0),
        PumpingStepEvent(time_days=0.8, rate_m3_per_day=0.0),
    ]
    # 0.35 * 100 + 0.35 * 200 = 105.0
    assert math.isclose(integrate_schedule_volume(multi, 0.0, 1.0), 105.0, rel_tol=1e-12)

    sim2 = SimulationSession(load_scenario("S02"))
    _, gt_last = sim2.run_all()[-1]
    assert math.isclose(gt_last.actual_cumulative_volumes_m3["well_a"], 315.0, rel_tol=1e-9)


def test_registered_flow_integrator_handles_gaps_dropout_and_duplicates() -> None:
    integ = RegisteredFlowIntegrator(nominal_sampling_interval_days=0.1, max_gap_days=0.225)
    assert integ.update(0.0, ChannelStatus.VALID, 100.0) == (0.0, "complete", 1.0)
    # 1 missing sample (dt=0.2 <= 0.225 -> bridged partial)
    assert integ.update(0.1, ChannelStatus.MISSING, None)[1] == "partial"
    vol, cov, ratio = integ.update(0.2, ChannelStatus.VALID, 100.0)
    assert math.isclose(vol or 0.0, 20.0, rel_tol=1e-9)
    assert cov == "partial" and ratio == 1.0

    # Duplicate / out-of-order timestamp ignored without double counting
    vol_dup, _, _ = integ.update(0.2, ChannelStatus.VALID, 500.0)
    assert vol_dup == vol

    # Long gap (dt=0.4 > 0.225) is NOT bridged into fake volume
    vol_after_gap, cov_gap, ratio_gap = integ.update(0.6, ChannelStatus.VALID, 100.0)
    assert vol_after_gap == vol
    assert cov_gap == "partial"
    assert (ratio_gap or 1.0) < 0.5


def test_virtual_sensors_reproducibility_independent_validity_and_fault_isolation() -> None:
    cfg = load_scenario("S02")
    cfg.duration_days = 0.5
    cfg.timestep_days = 0.05
    cfg.piezometers[0].faults = VirtualSensorConfig(
        noise_std=0.01,
        dropout_start_days=0.2,
        dropout_end_days=0.25,
    )
    cfg.wells[0].flow_sensor = VirtualSensorConfig(
        noise_std=0.5,
        dropout_start_days=0.35,
        dropout_end_days=0.40,
        zero_cutoff=1.0,
    )

    sim1 = SimulationSession(cfg)
    r1 = sim1.run_all()
    sim1.reset()
    r_reset = sim1.run_all()
    assert [t.model_dump() for t, _ in r1] == [t.model_dump() for t, _ in r_reset]

    # Different seed yields distinct noisy water-level observations
    cfg_diff = cfg.model_copy(deep=True)
    cfg_diff.random_seed = cfg.random_seed + 999
    r_diff = SimulationSession(cfg_diff).run_all()
    assert r1[1][0].measurements["pz_1"].measured_head_m != r_diff[1][0].measurements["pz_1"].measured_head_m

    # Verify independent channel validity: WL dropout keeps true head untouched & flow valid; flow dropout preserves WL
    tf_wl_drop, gt_wl_drop = next((t, g) for t, g in r1 if abs(t.timestamp_days - 0.2) < 1e-6)
    assert tf_wl_drop.measurements["pz_1"].channel_validity.water_level == ChannelStatus.MISSING
    assert tf_wl_drop.measurements["pz_1"].measured_head_m is None  # Never converted to 0.0
    assert gt_wl_drop.true_heads_m["pz_1"] > 40.0  # Ground truth uncorrupted
    assert tf_wl_drop.measurements["well_a"].channel_validity.flow == ChannelStatus.VALID

    tf_fl_drop, _ = next((t, g) for t, g in r1 if abs(t.timestamp_days - 0.35) < 1e-6)
    assert tf_fl_drop.measurements["well_a"].channel_validity.flow == ChannelStatus.MISSING
    assert tf_fl_drop.measurements["well_a"].registered_pumping_rate_m3_per_day is None
    assert tf_fl_drop.measurements["pz_1"].channel_validity.water_level == ChannelStatus.VALID


def test_clock_lifecycle_and_all_scenario_configs_load(tmp_path: Path) -> None:
    ids = list_scenarios()
    assert {"S01", "S02", "S04", "S06", "S13", "S14"}.issubset(set(ids))
    assert len(ids) >= 12

    sim = SimulationSession(load_scenario("S01"))
    assert sim.clock.state == ClockState.CREATED
    sim.step()
    assert sim.clock.state == ClockState.RUNNING
    sim.clock.pause()
    assert sim.clock.state == ClockState.PAUSED
    sim.clock.resume()
    sim.run_all()
    assert sim.clock.state == ClockState.COMPLETED

    # Scenario loader rejects mismatch & duplicate IDs
    s1 = load_scenario("S01")
    bad = tmp_path / "WRONG_NAME.json"
    bad.write_text(s1.model_dump_json(), encoding="utf-8")
    with pytest.raises(ValueError):
        list_scenarios(tmp_path)
