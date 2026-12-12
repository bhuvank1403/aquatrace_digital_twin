"""Stage 2.1 Defect Regression Suite covering audit defects D-01 through D-06."""

from __future__ import annotations

import copy
import json

import pytest
from pydantic import ValidationError

from aquatrace.evaluation import (
    export_operational_event_csv,
    export_operational_event_json,
    export_operational_event_markdown,
)
from aquatrace.scenarios import load_scenario
from aquatrace.schemas.aquifer import PrescribedBackgroundTrend
from aquatrace.schemas.detection import (
    OperationalEventReport,
    OperationalEventSegment,
    RegisteredPumpActivitySummary,
    SegmentedEventState,
)
from aquatrace.schemas.wells import PumpingStepEvent, VirtualSensorConfig
from aquatrace.simulation import SimulationSession
from aquatrace.ui.state import DigitalTwinController


def _make_clean_two_aquifer(duration_days: float = 1.5, timestep_days: float = 0.025):
    cfg = load_scenario("S13").model_copy(deep=True)
    cfg.duration_days = duration_days
    cfg.timestep_days = timestep_days
    for w in cfg.wells:
        w.schedule = []
        w.flow_sensor = VirtualSensorConfig(noise_std=0.0, precision_decimals=4, zero_cutoff=0.0)
        w.current_sensor = VirtualSensorConfig(noise_std=0.0, precision_decimals=2)
        w.voltage_sensor = VirtualSensorConfig(noise_std=0.0, precision_decimals=1)
    for p in cfg.piezometers:
        p.faults = VirtualSensorConfig(noise_std=0.0, precision_decimals=5)
    return cfg


def _run_controller_with_frames(cfg_prior, telemetry_frames, label: str) -> DigitalTwinController:
    ctrl = DigitalTwinController(cfg_prior, label)
    for tf in telemetry_frames:
        feats = ctrl.feature_pipeline.process_frame(tf)
        res = ctrl.residual_engine.evaluate_step(tf, features=feats)
        rw = ctrl.residual_engine.get_reconstructed_well_configs()
        rec_m = {p: ctrl.recovery_monitor.assess(tf.timestamp_days, feats.get(p), res.points.get(p), rw) for p in res.points}
        det_m = {p: ctrl.detector.detect_step(p, res, feats, recovery=rec_m.get(p)) for p in res.points}
        mpz_m = ctrl.multi_pz_assessor.evaluate_step(tf, res, det_m)
        ctrl.event_segmenter.process_step(tf, feats, res, det_m, rec_m, mpz_m)
        ctrl.telemetry_frames.append(tf)
        ctrl.residual_frames.append(res)
        ctrl.detection_frames.append(det_m)
        ctrl.multi_pz_frames.append(mpz_m)
    ctrl.event_segmenter.finalize()
    return ctrl


# =============================================================================
# D-01: Event closure and recovery semantics
# =============================================================================


def test_d01_simulation_end_during_active_pumping_not_completed_and_exports_clean() -> None:
    cfg = _make_clean_two_aquifer(duration_days=0.5, timestep_days=0.05)
    cfg.wells[0].schedule = [PumpingStepEvent(time_days=0.10, rate_m3_per_day=180.0)]
    ctrl = DigitalTwinController(cfg, "D01_ACTIVE")
    ctrl.run_complete()

    deep_evs = ctrl.get_operational_events("aq_deep_confined")
    assert all(e.event_state != SegmentedEventState.EVENT_COMPLETED for e in deep_evs)
    active = next(e for e in deep_evs if e.event_state == SegmentedEventState.ACTIVE_PUMPING)
    assert active.completion_status == "SIMULATION_END"
    assert active.resolution_status == "TRUNCATED_AT_SIMULATION_END"
    assert active.recovery_status == "NOT_STARTED"
    assert active.incomplete_recovery is False

    rep = ctrl.generate_operational_event_report(active.event_id)
    assert rep.resolution_status == "TRUNCATED_AT_SIMULATION_END"
    assert rep.recovery_status == "NOT_STARTED"
    assert rep.incomplete_recovery is False

    js = export_operational_event_json(rep).decode("utf-8")
    md = export_operational_event_markdown(rep).decode("utf-8")
    csv = export_operational_event_csv(
        active, ctrl.observable_context, ctrl.telemetry_frames, ctrl.residual_frames, ctrl.detection_frames
    ).decode("utf-8")
    for txt in (js, md):
        assert "TRUNCATED_AT_SIMULATION_END" in txt
        assert "NOT_STARTED" in txt
        assert "Completed ACTIVE_PUMPING" not in txt
        assert "Incomplete recovery at closure" not in txt
    assert "TRUNCATED_AT_SIMULATION_END" in csv


def test_d01_simulation_end_during_ongoing_recovery_vs_completed_recovery() -> None:
    cfg_inc = _make_clean_two_aquifer(duration_days=0.6, timestep_days=0.05)
    cfg_inc.wells[0].schedule = [
        PumpingStepEvent(time_days=0.10, rate_m3_per_day=180.0),
        PumpingStepEvent(time_days=0.45, rate_m3_per_day=0.0),
    ]
    c_inc = DigitalTwinController(cfg_inc, "D01_REC_INC")
    c_inc.run_complete()
    evs_inc = c_inc.get_operational_events("aq_deep_confined")
    assert all(e.event_state != SegmentedEventState.EVENT_COMPLETED for e in evs_inc)
    rec_inc = next(e for e in evs_inc if e.event_state == SegmentedEventState.RECOVERY)
    assert rec_inc.completion_status == "SIMULATION_END"
    assert rec_inc.resolution_status == "TRUNCATED_AT_SIMULATION_END"
    assert rec_inc.recovery_status == "UNRESOLVED_AT_SIMULATION_END"
    assert rec_inc.incomplete_recovery is True

    cfg_ok = _make_clean_two_aquifer(duration_days=2.5, timestep_days=0.05)
    cfg_ok.wells[0].schedule = [
        PumpingStepEvent(time_days=0.10, rate_m3_per_day=180.0),
        PumpingStepEvent(time_days=0.40, rate_m3_per_day=0.0),
    ]
    c_ok = DigitalTwinController(cfg_ok, "D01_REC_OK")
    c_ok.run_complete()
    evs_ok = c_ok.get_operational_events("aq_deep_confined")
    comps = [e for e in evs_ok if e.event_state == SegmentedEventState.EVENT_COMPLETED]
    assert len(comps) == 1
    assert comps[0].completion_status == "RECOVERED"
    assert comps[0].resolution_status == "RESOLVED_RECOVERED"
    assert comps[0].recovery_status == "CONFIRMED_RECOVERED"
    assert comps[0].incomplete_recovery is False


def test_d01_simulation_end_during_unexplained_ambiguous_dropout_restart_and_repeat_finalize() -> None:
    cfg_u = _make_clean_two_aquifer(duration_days=1.2, timestep_days=0.025)
    cfg_u.wells[2].schedule = [PumpingStepEvent(time_days=0.20, rate_m3_per_day=240.0)]
    cu = DigitalTwinController(cfg_u, "D01_UNEXP")
    cu.run_complete()
    evs_u = cu.get_operational_events("aq_deep_confined")
    assert all(e.event_state != SegmentedEventState.EVENT_COMPLETED for e in evs_u)
    unexp = next(e for e in evs_u if e.event_state == SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION)
    assert unexp.resolution_status == "TRUNCATED_AT_SIMULATION_END"
    assert unexp.recovery_status == "NOT_APPLICABLE"
    assert unexp.incomplete_recovery is False
    assert cu.finalize_events() == []
    assert cu.finalize_events() == []

    cfg_a = _make_clean_two_aquifer(duration_days=0.50, timestep_days=0.025)
    cfg_a.wells[2].schedule = [PumpingStepEvent(time_days=0.20, rate_m3_per_day=10.5)]
    ca = DigitalTwinController(cfg_a, "D01_AMBIG")
    ca.run_complete()
    evs_a = ca.get_operational_events("aq_deep_confined")
    assert all(e.event_state != SegmentedEventState.EVENT_COMPLETED for e in evs_a)
    amb = next(e for e in evs_a if e.event_state == SegmentedEventState.AMBIGUOUS_RESPONSE)
    assert amb.incomplete_recovery is False
    assert amb.recovery_status == "NOT_APPLICABLE"

    cfg_s = _make_clean_two_aquifer(duration_days=0.50, timestep_days=0.05)
    cfg_s.wells[0].schedule = [PumpingStepEvent(time_days=0.10, rate_m3_per_day=180.0)]
    cfg_s.piezometers[0].faults = VirtualSensorConfig(dropout_start_days=0.25, dropout_end_days=0.60)
    cs = DigitalTwinController(cfg_s, "D01_DROP")
    cs.run_complete()
    evs_s = cs.get_operational_events("aq_deep_confined")
    assert all(e.event_state != SegmentedEventState.EVENT_COMPLETED for e in evs_s)
    sq = next(e for e in evs_s if e.event_state == SegmentedEventState.SENSOR_QUALITY_WARNING)
    assert sq.incomplete_recovery is False
    assert sq.resolution_status == "TRUNCATED_AT_SIMULATION_END"

    cfg_r = _make_clean_two_aquifer(duration_days=1.0, timestep_days=0.05)
    cfg_r.wells[0].schedule = [
        PumpingStepEvent(time_days=0.10, rate_m3_per_day=180.0),
        PumpingStepEvent(time_days=0.35, rate_m3_per_day=0.0),
        PumpingStepEvent(time_days=0.55, rate_m3_per_day=160.0),
    ]
    cr = DigitalTwinController(cfg_r, "D01_RESTART")
    cr.run_complete()
    rec_r = next(e for e in cr.get_operational_events("aq_deep_confined") if e.event_state == SegmentedEventState.RECOVERY)
    assert rec_r.completion_status == "INTERRUPTED"
    assert rec_r.resolution_status == "INTERRUPTED_BY_PUMP_RESTART"
    assert rec_r.recovery_status == "INTERRUPTED"
    assert rec_r.incomplete_recovery is True


# =============================================================================
# D-02: Noise-resistant pumping transition detection
# =============================================================================


@pytest.mark.parametrize("seed", [101, 202, 303, 404, 505])
def test_d02_quiescent_gaussian_noise_zero_false_pumping_transitions(seed: int) -> None:
    cfg = load_scenario("S02").model_copy(deep=True)
    cfg.random_seed = seed
    cfg.wells[0].schedule = []
    ctrl = DigitalTwinController(cfg, f"D02_QUIET_{seed}")
    ctrl.run_complete()
    evs = ctrl.get_operational_events()
    assert not any(
        e.event_state in (
            SegmentedEventState.PUMPING_STARTED,
            SegmentedEventState.PUMPING_STOPPED,
            SegmentedEventState.ACTIVE_PUMPING,
            SegmentedEventState.RECOVERY,
        )
        for e in evs
    )


def test_d02_bias_drift_low_rate_flow_only_missing_stale_and_multi_aquifer() -> None:
    # 1. Quiescent positive bias +1.2 m3/d with motor OFF -> SENSOR_QUALITY_WARNING, never PUMPING_STARTED
    cfg_bias = _make_clean_two_aquifer(duration_days=0.8, timestep_days=0.025)
    cfg_bias.wells[0].flow_sensor = VirtualSensorConfig(noise_std=0.1, bias=1.2, precision_decimals=2, zero_cutoff=0.0)
    c_bias = DigitalTwinController(cfg_bias, "D02_BIAS")
    c_bias.run_complete()
    b_evs = c_bias.get_operational_events("aq_deep_confined")
    assert not any(e.event_state == SegmentedEventState.PUMPING_STARTED for e in b_evs)
    assert any(e.event_state == SegmentedEventState.SENSOR_QUALITY_WARNING for e in b_evs)

    # 2. Slow flow drift while motor is OFF -> never PUMPING_STARTED
    cfg_drift = _make_clean_two_aquifer(duration_days=0.8, timestep_days=0.025)
    cfg_drift.wells[0].flow_sensor = VirtualSensorConfig(noise_std=0.05, drift_per_day=4.0, drift_start_days=0.10, zero_cutoff=0.0)
    c_drift = DigitalTwinController(cfg_drift, "D02_DRIFT")
    c_drift.run_complete()
    assert not any(e.event_state == SegmentedEventState.PUMPING_STARTED for e in c_drift.get_operational_events("aq_deep_confined"))

    # 3. Genuine low-rate pumping (3.5 m3/d) with electrical corroboration -> confirmed
    cfg_low_e = _make_clean_two_aquifer(duration_days=0.8, timestep_days=0.025)
    cfg_low_e.wells[0].schedule = [PumpingStepEvent(time_days=0.10, rate_m3_per_day=3.5)]
    cfg_low_e.wells[0].flow_sensor = VirtualSensorConfig(noise_std=0.2, precision_decimals=2, zero_cutoff=1.0)
    c_low_e = DigitalTwinController(cfg_low_e, "D02_LOW_ELEC")
    c_low_e.run_complete()
    assert any(e.event_state == SegmentedEventState.PUMPING_STARTED for e in c_low_e.get_operational_events("aq_deep_confined"))

    # 4. Genuine low-rate pumping (4.0 m3/d) in flow-only mode (current MISSING) -> confirmed via persistence
    cfg_low_fo = _make_clean_two_aquifer(duration_days=0.8, timestep_days=0.025)
    cfg_low_fo.wells[0].schedule = [PumpingStepEvent(time_days=0.10, rate_m3_per_day=4.0)]
    cfg_low_fo.wells[0].flow_sensor = VirtualSensorConfig(noise_std=0.2, precision_decimals=2, zero_cutoff=1.0)
    cfg_low_fo.wells[0].current_sensor = VirtualSensorConfig(dropout_start_days=0.0, dropout_end_days=1.0)
    c_low_fo = DigitalTwinController(cfg_low_fo, "D02_LOW_FO")
    c_low_fo.run_complete()
    assert any(e.event_state == SegmentedEventState.PUMPING_STARTED for e in c_low_fo.get_operational_events("aq_deep_confined"))

    # 5. Flow-only transient spike (single-step 2.0 m3/d with current MISSING) -> AMBIGUOUS_RESPONSE, NOT PUMPING_STARTED
    cfg_spk = _make_clean_two_aquifer(duration_days=0.5, timestep_days=0.025)
    for p in cfg_spk.piezometers:
        p.faults = VirtualSensorConfig(noise_std=0.005, precision_decimals=4)
    cfg_spk.wells[0].flow_sensor = VirtualSensorConfig(noise_std=0.0, spike_times_days=[0.20], spike_magnitude=2.0, zero_cutoff=0.0)
    cfg_spk.wells[0].current_sensor = VirtualSensorConfig(dropout_start_days=0.0, dropout_end_days=1.0)
    c_spk = DigitalTwinController(cfg_spk, "D02_SPIKE_FO")
    c_spk.run_complete()
    spk_evs = c_spk.get_operational_events("aq_deep_confined")
    assert not any(e.event_state == SegmentedEventState.PUMPING_STARTED for e in spk_evs)
    assert any(e.event_state == SegmentedEventState.AMBIGUOUS_RESPONSE for e in spk_evs)

    # 6. Unavailable flow with active motor current -> SENSOR_QUALITY_WARNING (MISSING_FLOW_ELECTRICAL_ACTIVE)
    cfg_mf = _make_clean_two_aquifer(duration_days=0.6, timestep_days=0.025)
    cfg_mf.wells[0].schedule = [PumpingStepEvent(time_days=0.10, rate_m3_per_day=150.0)]
    cfg_mf.wells[0].flow_sensor = VirtualSensorConfig(dropout_start_days=0.20, dropout_end_days=0.65)
    c_mf = DigitalTwinController(cfg_mf, "D02_MISS_FLOW")
    c_mf.run_complete()
    mf_warns = [e for e in c_mf.get_operational_events("aq_deep_confined") if e.event_state == SegmentedEventState.SENSOR_QUALITY_WARNING]
    assert any(w.sensor_quality_status == "MISSING_FLOW_ELECTRICAL_ACTIVE" for w in mf_warns)

    # 7. Noisy intermittent + simultaneous registered pumps + independent shallow aquifer
    cfg_sim = _make_clean_two_aquifer(duration_days=1.2, timestep_days=0.025)
    for w in cfg_sim.wells:
        if w.monitored:
            w.flow_sensor = VirtualSensorConfig(noise_std=0.5, precision_decimals=2, zero_cutoff=1.0)
    cfg_sim.wells[0].schedule = [PumpingStepEvent(time_days=0.15, rate_m3_per_day=180.0), PumpingStepEvent(time_days=0.60, rate_m3_per_day=0.0)]
    cfg_sim.wells[1].schedule = [PumpingStepEvent(time_days=0.30, rate_m3_per_day=140.0), PumpingStepEvent(time_days=0.80, rate_m3_per_day=0.0)]
    cfg_sim.wells[3].schedule = [PumpingStepEvent(time_days=0.20, rate_m3_per_day=90.0)]
    c_sim = DigitalTwinController(cfg_sim, "D02_SIM")
    c_sim.run_complete()
    deep_starts = [e for e in c_sim.get_operational_events("aq_deep_confined") if e.event_state == SegmentedEventState.PUMPING_STARTED]
    shal_starts = [e for e in c_sim.get_operational_events("aq_shallow_confined") if e.event_state == SegmentedEventState.PUMPING_STARTED]
    assert len(deep_starts) == 2 and deep_starts[0].start_time_days == pytest.approx(0.15)
    assert len(shal_starts) == 1 and shal_starts[0].start_time_days == pytest.approx(0.20)


@pytest.mark.parametrize(
    "sid,expected_starts,expected_stops,first_start_min_t",
    [
        ("S02", 1, 0, 0.25),
        ("S03", 1, 1, 0.10),
        ("S04", 2, 0, 0.10),
        ("S05", 3, 2, 0.10),
        ("S06", 1, 0, 0.10),
        ("S07", 2, 2, 0.25),
        ("S08", 1, 0, 0.20),
        ("S09", 1, 0, 0.10),
        ("S10", 1, 0, 0.10),
    ],
)
def test_d02_legacy_s02_to_s10_exact_confirmed_transitions(
    sid: str, expected_starts: int, expected_stops: int, first_start_min_t: float
) -> None:
    ctrl = DigitalTwinController(load_scenario(sid), sid)
    ctrl.run_complete()
    evs = ctrl.get_operational_events("aq_primary")
    starts = [e for e in evs if e.event_state == SegmentedEventState.PUMPING_STARTED]
    stops = [e for e in evs if e.event_state == SegmentedEventState.PUMPING_STOPPED]
    assert len(starts) == expected_starts
    assert len(stops) == expected_stops
    assert starts[0].start_time_days >= first_start_min_t - 1e-6
    assert not any(
        e.event_state == SegmentedEventState.RECOVERY and e.end_time_days <= first_start_min_t + 1e-6
        for e in evs
    )


# =============================================================================
# D-03: Structural operational report truth isolation
# =============================================================================


def test_d03_strict_report_schema_rejects_nested_gt_and_exporters_enforce_provenance() -> None:
    ctrl = DigitalTwinController(load_scenario("S14"), "S14")
    ctrl.run_complete()
    anom = next(
        e
        for e in ctrl.get_operational_events("aq_deep_confined", include_milestones=False)
        if e.event_state == SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION
    )
    rep = ctrl.generate_operational_event_report(anom.event_id)
    assert all(isinstance(w, RegisteredPumpActivitySummary) for w in rep.registered_pump_activity)

    bad_payloads = [
        {**rep.model_dump(), "registered_pump_activity": [{"well_id": "borewell_a", "label": "A", "water_level_monitored": False, "gt_secret": {"rate": "SENTINEL_RATE_918273"}}]},
        {**rep.model_dump(), "registered_pump_activity": [{"well_id": "borewell_a", "label": "A", "water_level_monitored": False, "leak_list": ["SENTINEL_COORD_445566"]}]},
        {**rep.model_dump(), "registered_pump_activity": [{"well_id": "borewell_a", "label": "A", "water_level_monitored": "bad_bool_type", "start_rate_m3_per_day": "not_a_float"}]},
        {**rep.model_dump(), "expected_hydraulic_response": {"pz_1": {"gt_nested": 1.0}}},
        {**rep.model_dump(), "observed_hydraulic_response": {"pz_1": {"extra_field": 2.0}}},
        {**rep.model_dump(), "residual_and_uncertainty": {"pz_1": {"gt_true_head": 40.0}}},
        {**rep.model_dump(), "gt_hidden_well": "SENTINEL_HIDDEN_WELL_XYZ987"},
    ]
    for bad in bad_payloads:
        with pytest.raises(ValidationError):
            OperationalEventReport.model_validate(bad)

    mutated = rep.model_copy(deep=True)
    mutated.registered_pump_activity[0].well_id = "gt_secret_well_XYZ"
    with pytest.raises(ValueError):
        export_operational_event_json(mutated)
    with pytest.raises(ValueError):
        export_operational_event_markdown(mutated)

    constructed = OperationalEventReport.model_construct(**{**rep.model_dump(), "registered_pump_activity": [{"well_id": "x"}]})
    with pytest.raises((ValidationError, ValueError, TypeError)):
        export_operational_event_markdown(constructed)
    with pytest.raises((ValidationError, ValueError, TypeError)):
        export_operational_event_json(constructed)

    bad_seg = OperationalEventSegment.model_construct(**{**anom.model_dump(), "event_id": "gt_leak_event"})
    with pytest.raises((ValidationError, ValueError, TypeError)):
        export_operational_event_csv(bad_seg, ctrl.observable_context, ctrl.telemetry_frames, ctrl.residual_frames, ctrl.detection_frames)

    gt_snap = ctrl.session.get_ground_truth_history()[0]
    with pytest.raises(TypeError):
        export_operational_event_csv(anom, ctrl.observable_context, [gt_snap], ctrl.residual_frames, ctrl.detection_frames)  # type: ignore[list-item]

    cfg1 = _make_clean_two_aquifer(duration_days=0.4, timestep_days=0.05)
    cfg2 = copy.deepcopy(cfg1)
    cfg2.wells[2].well_id = "SENTINEL_HIDDEN_WELL_XYZ987"
    cfg2.wells[2].label = "SENTINEL_FAULT_778899"
    cfg2.wells[2].x_m = 91.234
    cfg2.wells[2].y_m = -77.654
    cfg2.ground_truth_labels.expected_behavior = "SENTINEL_GT_LABEL_112233"
    c1 = DigitalTwinController(cfg1, "INV1"); c1.run_complete()
    c2 = DigitalTwinController(cfg2, "INV2"); c2.run_complete()
    assert [e.model_dump() for e in c1.get_operational_events()] == [e.model_dump() for e in c2.get_operational_events()]


# =============================================================================
# D-04: Runtime pumping boundary consistency & zero-rate validation
# =============================================================================


def test_d04_runtime_command_boundary_volume_parity_append_and_zero_rate_policy() -> None:
    c_rt = DigitalTwinController(_make_clean_two_aquifer(1.0, 0.05), "D04_RT")
    c_rt.step_n(3)  # emitted 0.00, 0.05, 0.10
    hist_before = [g.true_heads_m["pz_1"] for g in c_rt.session.get_ground_truth_history()]
    assert c_rt.get_earliest_effective_command_time_days() == pytest.approx(0.15)
    cmd1 = c_rt.set_well_pump_state("borewell_a", True, 180.0)
    assert cmd1["applied_at_sim_time_days"] == pytest.approx(0.15)
    # Historical hydraulic outputs preserved identically
    assert [g.true_heads_m["pz_1"] for g in c_rt.session.get_ground_truth_history()] == hist_before

    c_rt.step_n(4)  # emitted 0.15, 0.20, 0.25, 0.30
    cmd2 = c_rt.set_well_pump_state("borewell_a", True, 240.0)
    assert cmd2["applied_at_sim_time_days"] == pytest.approx(0.35)
    c_rt.run_complete()

    cfg_pre = _make_clean_two_aquifer(1.0, 0.05)
    cfg_pre.wells[0].schedule = [
        PumpingStepEvent(time_days=0.15, rate_m3_per_day=180.0),
        PumpingStepEvent(time_days=0.35, rate_m3_per_day=240.0),
    ]
    c_pre = DigitalTwinController(cfg_pre, "D04_PRE")
    c_pre.run_complete()

    for gt_r, gt_p in zip(c_rt.session.get_ground_truth_history(), c_pre.session.get_ground_truth_history()):
        assert gt_r.true_heads_m["pz_1"] == pytest.approx(gt_p.true_heads_m["pz_1"], abs=1e-12)
        assert gt_r.actual_cumulative_volumes_m3["borewell_a"] == pytest.approx(gt_p.actual_cumulative_volumes_m3["borewell_a"], abs=1e-12)
    for tf_r, tf_p in zip(c_rt.telemetry_frames, c_pre.telemetry_frames):
        assert tf_r.measurements["borewell_a"].registered_cumulative_volume_m3 == pytest.approx(
            tf_p.measurements["borewell_a"].registered_cumulative_volume_m3, abs=1e-12
        )

    # Schedule boundary, duplicate timestamps, replace vs append, rapid ON/OFF/ON
    c_bnd = DigitalTwinController(_make_clean_two_aquifer(0.6, 0.05), "D04_BND")
    c_bnd.step_n(3)  # t_now = 0.10 emitted
    with pytest.raises(ValueError):
        c_bnd.apply_runtime_pumping_schedule("borewell_a", [PumpingStepEvent(time_days=0.10, rate_m3_per_day=100.0)])
    c_bnd.apply_runtime_pumping_schedule(
        "borewell_a",
        [
            PumpingStepEvent(time_days=0.12, rate_m3_per_day=200.0),
            PumpingStepEvent(time_days=0.12, rate_m3_per_day=220.0),  # duplicate -> last wins
        ],
        replace_future=True,
    )
    appended = c_bnd.apply_runtime_pumping_schedule(
        "borewell_a",
        [
            PumpingStepEvent(time_days=0.13, rate_m3_per_day=0.0),
            PumpingStepEvent(time_days=0.14, rate_m3_per_day=250.0),
        ],
        replace_future=False,
    )
    assert [(round(e.time_days, 4), e.rate_m3_per_day) for e in appended] == [(0.12, 220.0), (0.13, 0.0), (0.14, 250.0)]

    # Explicit zero rate, omitted rate, invalid rates
    c_zr = DigitalTwinController(_make_clean_two_aquifer(0.6, 0.05), "D04_ZERO")
    for bad_rate in (0.0, -5.0, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            c_zr.set_well_pump_state("borewell_a", True, bad_rate)
    c_zr.set_well_pump_state("borewell_a", True, 215.0)
    c_zr.step_n(2)
    c_zr.set_well_pump_state("borewell_a", False)
    c_zr.step_n(2)
    resumed = c_zr.set_well_pump_state("borewell_a", True, None)
    assert resumed["target_rate_m3_per_day"] == pytest.approx(215.0)


# =============================================================================
# D-05: Spatial interpretation, event resolution, and peak statistics
# =============================================================================


def test_d05_isolated_drift_contradictory_one_pz_unavail_resolution_episodes_and_peaks() -> None:
    # 1. Isolated -0.6 m/day drift on pz_3 -> AMBIGUOUS_RESPONSE (not POSSIBLE_UNEXPLAINED_EXTRACTION)
    cfg_d = _make_clean_two_aquifer(1.2, 0.025)
    cfg_d.piezometers[2].faults = VirtualSensorConfig(noise_std=0.0, precision_decimals=4, drift_per_day=-0.6)
    cd = DigitalTwinController(cfg_d, "D05_DRIFT")
    cd.run_complete()
    d_evs = cd.get_operational_events("aq_deep_confined", include_milestones=False)
    assert all(e.event_state != SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION for e in d_evs)
    assert any(e.event_state == SegmentedEventState.AMBIGUOUS_RESPONSE for e in d_evs)

    # 2. Contradictory residuals (+drift on pz_3, opposing -drift on pz_1) -> CONTRADICTORY_MULTI_PZ_RESPONSE -> AMBIGUOUS_RESPONSE
    cfg_con = _make_clean_two_aquifer(1.2, 0.025)
    cfg_con.piezometers[0].faults = VirtualSensorConfig(noise_std=0.0, precision_decimals=4, drift_per_day=+0.6)
    cfg_con.piezometers[2].faults = VirtualSensorConfig(noise_std=0.0, precision_decimals=4, drift_per_day=-0.6)
    ccon = DigitalTwinController(cfg_con, "D05_CONTRA")
    ccon.run_complete()
    assert ccon.multi_pz_frames[-1]["aq_deep_confined"].spatial_consistency == "CONTRADICTORY_MULTI_PZ_RESPONSE"
    assert all(e.event_state != SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION for e in ccon.get_operational_events("aq_deep_confined"))

    # 3. Only one valid PZ remaining (pz_1 missing) during hidden extraction -> retains local detection with MODERATE strength
    cfg_1v = _make_clean_two_aquifer(1.2, 0.025)
    cfg_1v.wells[2].schedule = [PumpingStepEvent(time_days=0.15, rate_m3_per_day=240.0)]
    cfg_1v.piezometers[0].faults = VirtualSensorConfig(dropout_start_days=0.0, dropout_end_days=1.5)
    c1v = DigitalTwinController(cfg_1v, "D05_1VALID")
    c1v.run_complete()
    unexp_1v = next(e for e in c1v.get_operational_events("aq_deep_confined", False) if e.event_state == SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION)
    assert unexp_1v.evidence_level == "MODERATE"

    # 4. All PZs unavailable -> SENSOR_QUALITY_WARNING / FAULT_DOMINATED
    cfg_0v = _make_clean_two_aquifer(0.5, 0.05)
    cfg_0v.piezometers[0].faults = VirtualSensorConfig(dropout_start_days=0.0, dropout_end_days=0.6)
    cfg_0v.piezometers[2].faults = VirtualSensorConfig(dropout_start_days=0.0, dropout_end_days=0.6)
    c0v = DigitalTwinController(cfg_0v, "D05_0VALID")
    c0v.run_complete()
    assert c0v.multi_pz_frames[-1]["aq_deep_confined"].spatial_consistency == "FAULT_DOMINATED"
    assert any(e.event_state == SegmentedEventState.SENSOR_QUALITY_WARNING for e in c0v.get_operational_events("aq_deep_confined"))

    # 5. Unexplained response resolves while registered pumping continues -> RESOLVED_OBSERVATIONALLY + resumes ACTIVE_PUMPING
    cfg_res = _make_clean_two_aquifer(2.5, 0.025)
    cfg_res.wells[0].schedule = [PumpingStepEvent(time_days=0.05, rate_m3_per_day=180.0)]
    cfg_res.wells[2].schedule = [
        PumpingStepEvent(time_days=0.30, rate_m3_per_day=260.0),
        PumpingStepEvent(time_days=0.55, rate_m3_per_day=0.0),
    ]
    cr = DigitalTwinController(cfg_res, "D05_RES_PUMP")
    cr.run_complete()
    r_evs = cr.get_operational_events("aq_deep_confined", include_milestones=False)
    comp_obs = next(e for e in r_evs if e.event_state == SegmentedEventState.EVENT_COMPLETED)
    assert comp_obs.completion_status == "RESOLVED_OBSERVATIONALLY"
    assert comp_obs.resolution_status == "RESOLVED_OBSERVATIONALLY"
    assert r_evs[-1].event_state == SegmentedEventState.ACTIVE_PUMPING

    # 6. Two distinct anomaly episodes separated by normal interval stay separate
    cfg_two = _make_clean_two_aquifer(4.5, 0.025)
    cfg_two.wells[2].schedule = [
        PumpingStepEvent(time_days=0.20, rate_m3_per_day=260.0),
        PumpingStepEvent(time_days=0.45, rate_m3_per_day=0.0),
        PumpingStepEvent(time_days=2.50, rate_m3_per_day=260.0),
        PumpingStepEvent(time_days=3.00, rate_m3_per_day=0.0),
    ]
    ctwo = DigitalTwinController(cfg_two, "D05_TWO_EP")
    ctwo.run_complete()
    ep_list = [e for e in ctwo.get_operational_events("aq_deep_confined", False) if e.event_state == SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION]
    assert len(ep_list) == 2

    # 7. S14 distinct max_positive_residual vs max_z_score samples
    c14 = DigitalTwinController(load_scenario("S14"), "S14")
    c14.run_complete()
    anom = next(e for e in c14.get_operational_events("aq_deep_confined", False) if e.event_state == SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION)
    assert anom.max_positive_residual_m == pytest.approx(1.2707, abs=1e-3)
    assert anom.z_score_at_max_residual == pytest.approx(10.7439, abs=1e-2)
    assert anom.max_z_score == pytest.approx(10.9174, abs=1e-2)
    assert anom.max_z_step_index == 362
    assert anom.max_residual_step_index == 575
    assert anom.max_z_piezometer_id == "pz_3"
    assert anom.max_residual_piezometer_id == "pz_3"


# =============================================================================
# D-06: Evidence terminology & scientific confounding
# =============================================================================


@pytest.mark.parametrize(
    "case_name,expected_state,expected_strength",
    [
        ("T_mismatch", SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION, "HIGH"),
        ("S_mismatch", SegmentedEventState.AMBIGUOUS_RESPONSE, "LOW"),
        ("H0_mismatch", SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION, "MODERATE"),
        ("flow_bias", SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION, "MODERATE"),
        ("isolated_pz_bias", SegmentedEventState.AMBIGUOUS_RESPONSE, "LOW"),
        ("coherent_pz_bias", SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION, "MODERATE"),
        ("hidden_extraction", SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION, "HIGH"),
    ],
)
def test_d06_confounding_causes_and_undetermined_attribution(
    case_name: str, expected_state: SegmentedEventState, expected_strength: str
) -> None:
    cfg_true = _make_clean_two_aquifer(1.2, 0.025)
    cfg_true.wells[0].schedule = [PumpingStepEvent(time_days=0.10, rate_m3_per_day=180.0)]
    if case_name == "T_mismatch":
        cfg_true.aquifer.solved_aquifers[1].transmissivity_m2_per_day = 75.0
    elif case_name == "S_mismatch":
        cfg_true.aquifer.solved_aquifers[1].storativity = 0.00005
    elif case_name == "H0_mismatch":
        cfg_true.aquifer.solved_aquifers[1].initial_head_m = 41.6
    elif case_name == "flow_bias":
        cfg_true.wells[0].flow_sensor.bias = -60.0
    elif case_name == "isolated_pz_bias":
        cfg_true.piezometers[2].faults.bias = -0.4
    elif case_name == "coherent_pz_bias":
        cfg_true.piezometers[0].faults.bias = -0.4
        cfg_true.piezometers[2].faults.bias = -0.4
    elif case_name == "hidden_extraction":
        cfg_true.wells[2].schedule = [PumpingStepEvent(time_days=0.30, rate_m3_per_day=220.0)]

    sim = SimulationSession(cfg_true)
    sim.run_all()
    cfg_prior = _make_clean_two_aquifer(1.2, 0.025)
    cfg_prior.wells[0].schedule = [PumpingStepEvent(time_days=0.10, rate_m3_per_day=180.0)]
    ctrl = _run_controller_with_frames(cfg_prior, sim.get_telemetry_history(), f"D06_{case_name}")

    evs = ctrl.get_operational_events("aq_deep_confined", include_milestones=False)
    target = next(e for e in evs if e.event_state == expected_state)
    assert target.hydraulic_discrepancy_strength == expected_strength
    assert target.cause_attribution == "UNDETERMINED"
    assert "not a calibrated probability" in target.evidence_scope_note.lower()
    rep = ctrl.generate_operational_event_report(target.event_id)
    assert rep.cause_attribution == "UNDETERMINED"
    assert rep.hydraulic_discrepancy_strength == expected_strength
    assert len(rep.alternative_explanations) >= 6
