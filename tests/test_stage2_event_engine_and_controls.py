"""Stage 2 tests: Controller cache invalidation, runtime pump controls, multi-PZ fingerprints,
deterministic rule-based event segmentation (16 scenarios), S13/S14 behavior, and report isolation.
"""

from __future__ import annotations

import json
import math

import pytest

from aquatrace.detection import (
    ExpectedHydraulicResponseEngine,
    HybridAnomalyDetector,
    MultiPiezometerFingerprintAssessor,
    OperationalEventSegmenter,
    RecoveryMonitor,
)
from aquatrace.evaluation import (
    build_operational_event_report,
    export_operational_event_csv,
    export_operational_event_json,
    export_operational_event_markdown,
)
from aquatrace.features import CausalFeaturePipeline
from aquatrace.scenarios import load_scenario
from aquatrace.schemas.detection import (
    OperationalEventReport,
    SegmentedEventState,
)
from aquatrace.schemas.wells import PumpingStepEvent, VirtualSensorConfig
from aquatrace.simulation import SimulationSession, extract_observable_inputs
from aquatrace.ui.state import DigitalTwinController


def _make_clean_two_aquifer_base(duration_days: float = 2.0, timestep_days: float = 0.025):
    cfg = load_scenario("S13").model_copy(deep=True)
    cfg.duration_days = duration_days
    cfg.timestep_days = timestep_days
    for w in cfg.wells:
        w.schedule = []
        w.flow_sensor = VirtualSensorConfig(noise_std=0.0, precision_decimals=3, zero_cutoff=0.0)
        w.current_sensor = VirtualSensorConfig(noise_std=0.0, precision_decimals=2)
        w.voltage_sensor = VirtualSensorConfig(noise_std=0.0, precision_decimals=1)
    for p in cfg.piezometers:
        p.faults = VirtualSensorConfig(noise_std=0.0, precision_decimals=4)
    return cfg


def test_01_02_03_05_startup_continuous_shutdown_recovery_and_completion() -> None:
    """Tests 1, 2, 3, 5, 14: Runtime startup -> continuous pumping -> shutdown -> recovery -> EVENT_COMPLETED."""
    cfg = _make_clean_two_aquifer_base(duration_days=2.5, timestep_days=0.05)
    ctrl = DigitalTwinController(cfg, "STAGE2_CYCLE")

    # Initial quiescent steps (BASELINE)
    ctrl.step_n(4)  # t = 0.15 d
    assert ctrl.event_snapshots[-1]["aq_deep_confined"].active_state == SegmentedEventState.BASELINE

    # Test 1: Runtime Pump A ON at t=0.15 -> PUMPING_STARTED + ACTIVE_PUMPING
    ctrl.set_well_pump_state("borewell_a", is_on=True, rate_m3_per_day=180.0)
    assert ctrl.get_registered_pump_states()[0]["is_on"] is True
    assert ctrl.session.clock.current_time_days == pytest.approx(0.15)  # Interactive toggle never advances time
    ctrl.step_n(10)  # t = 0.65 d (Test 3: continuous pumping stays single ACTIVE_PUMPING segment)
    active_deep = [
        e
        for e in ctrl.get_operational_events("aq_deep_confined", include_milestones=False)
        if e.event_state == SegmentedEventState.ACTIVE_PUMPING
    ]
    assert len(active_deep) == 1
    assert any(
        e.event_state == SegmentedEventState.PUMPING_STARTED and e.transition_markers[0].well_id == "borewell_a"
        for e in ctrl.get_operational_events("aq_deep_confined")
    )

    # Test 2 & 5: Runtime Pump A OFF at t=0.65 -> PUMPING_STOPPED + RECOVERY -> EVENT_COMPLETED
    ctrl.set_well_pump_state("borewell_a", is_on=False)
    ctrl.run_complete()
    evs = ctrl.get_operational_events("aq_deep_confined")
    states = [e.event_state for e in evs]
    assert SegmentedEventState.PUMPING_STOPPED in states
    assert SegmentedEventState.RECOVERY in states
    assert SegmentedEventState.EVENT_COMPLETED in states
    rec_seg = next(e for e in evs if e.event_state == SegmentedEventState.RECOVERY)
    assert rec_seg.duration_days > 0.5
    # Test 14: Recovery completed cleanly back to BASELINE or closed cleanly at end
    comp = [e for e in evs if e.event_state == SegmentedEventState.EVENT_COMPLETED]
    assert len(comp) >= 1


def test_04_intermittent_pumping_and_runtime_schedule() -> None:
    """Test 4: Intermittent ON/OFF/ON/OFF schedule cycles without losing transitions."""
    cfg = _make_clean_two_aquifer_base(duration_days=2.0, timestep_days=0.05)
    ctrl = DigitalTwinController(cfg, "STAGE2_INTERMITTENT")
    ctrl.apply_runtime_pumping_schedule(
        "borewell_a",
        [
            PumpingStepEvent(time_days=0.10, rate_m3_per_day=160.0),
            PumpingStepEvent(time_days=0.45, rate_m3_per_day=0.0),
            PumpingStepEvent(time_days=0.85, rate_m3_per_day=200.0),
            PumpingStepEvent(time_days=1.20, rate_m3_per_day=0.0),
        ],
    )
    ctrl.run_complete()
    evs = ctrl.get_operational_events("aq_deep_confined")
    starts = [e for e in evs if e.event_state == SegmentedEventState.PUMPING_STARTED]
    stops = [e for e in evs if e.event_state == SegmentedEventState.PUMPING_STOPPED]
    assert len(starts) == 2
    assert len(stops) == 2
    assert starts[1].start_time_days > stops[0].start_time_days


def test_06_07_simultaneous_pumping_and_independent_aquifer_isolation() -> None:
    """Tests 6 & 7: Simultaneous A+B in Deep Aquifer vs independent Borewell D in Shallow Aquifer."""
    cfg = _make_clean_two_aquifer_base(duration_days=1.5, timestep_days=0.025)
    ctrl = DigitalTwinController(cfg, "STAGE2_SIMUL_ISO")
    ctrl.set_well_pump_state("borewell_a", True, 180.0)
    ctrl.step_n(6)  # t = 0.125
    ctrl.set_well_pump_state("borewell_b", True, 140.0)
    ctrl.step_n(8)  # t = 0.325 (both active simultaneously)

    # Stop Borewell B while A stays ON -> partial shutdown marker; stays ACTIVE_PUMPING (not full RECOVERY)
    ctrl.set_well_pump_state("borewell_b", False)
    ctrl.step_n(6)  # t = 0.475
    deep_evs = ctrl.get_operational_events("aq_deep_confined")
    partial_stops = [
        e
        for e in deep_evs
        if e.event_state == SegmentedEventState.PUMPING_STOPPED and e.transition_markers[0].partial_aquifer_shutdown
    ]
    assert len(partial_stops) == 1
    assert ctrl.event_snapshots[-1]["aq_deep_confined"].active_state == SegmentedEventState.ACTIVE_PUMPING

    # Test 7: Shallow aquifer stayed completely BASELINE during all Deep Aquifer pumping & partial shutdown
    shallow_evs = ctrl.get_operational_events("aq_shallow_confined")
    assert all(e.event_state == SegmentedEventState.BASELINE for e in shallow_evs)

    # Now turn on Borewell D in Shallow Aquifer and inject hidden Borewell C in Deep Aquifer
    ctrl.set_well_pump_state("borewell_d", True, 90.0)
    ctrl.set_hidden_sandbox_well_state("borewell_c", True, 240.0)
    ctrl.run_complete()

    deep_final_states = {e.event_state for e in ctrl.get_operational_events("aq_deep_confined")}
    shallow_final_states = {e.event_state for e in ctrl.get_operational_events("aq_shallow_confined")}
    assert SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION in deep_final_states
    assert SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION not in shallow_final_states
    assert SegmentedEventState.ACTIVE_PUMPING in shallow_final_states

    # Confirm multi-PZ assessment cleanly separates deep affected (pz_1, pz_3) vs shallow unaffected (pz_2)
    last_mpz = ctrl.multi_pz_frames[-1]
    assert set(last_mpz["aq_deep_confined"].affected_piezometers) == {"pz_1", "pz_3"}
    assert last_mpz["aq_deep_confined"].spatial_consistency == "COHERENT_MULTI_PZ_EXCESS"
    assert last_mpz["aq_shallow_confined"].unaffected_piezometers == ["pz_2"]


def test_08_12_13_s14_persistent_hidden_drawdown_prevents_duplicates() -> None:
    """Tests 8, 12, 13: S14 hidden extraction triggers exactly ONE persistent POSSIBLE_UNEXPLAINED_EXTRACTION segment."""
    ctrl = DigitalTwinController(load_scenario("S14"), "S14")
    ctrl.run_complete()
    assert ctrl.ml_status == "DEFERRED_MULTI_AQUIFER"  # No cross-aquifer ML pooling!

    deep_anom = [
        e
        for e in ctrl.get_operational_events("aq_deep_confined", include_milestones=False)
        if e.event_state == SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION
    ]
    assert len(deep_anom) == 1  # Test 13: no duplicate segments across >400 anomalous steps
    seg = deep_anom[0]
    assert seg.start_time_days > 0.60
    assert seg.peak_residual_m is not None and seg.peak_residual_m > 1.0
    assert set(seg.affected_piezometers) == {"pz_1", "pz_3"}
    assert len(seg.alternative_explanations) >= 2
    assert "illegal extraction confirmed" not in seg.explanation.lower()

    # Shallow aquifer must show zero unexplained extraction alerts
    shallow_evs = ctrl.get_operational_events("aq_shallow_confined")
    assert all(e.event_state != SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION for e in shallow_evs)

    # Reproduce S13 clean baseline + recovery without unexplained extraction
    ctrl13 = DigitalTwinController(load_scenario("S13"), "S13")
    ctrl13.run_complete()
    deep13 = [e.event_state for e in ctrl13.get_operational_events("aq_deep_confined")]
    assert SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION not in deep13
    assert SegmentedEventState.RECOVERY in deep13


def test_09_isolated_piezometer_sensor_anomaly_distinguished_from_aquifer_stress() -> None:
    """Test 9: Frozen WL on pz_3 alone while pz_1 is normal triggers SENSOR_QUALITY_WARNING, not extraction."""
    cfg = _make_clean_two_aquifer_base(duration_days=1.2, timestep_days=0.025)
    cfg.wells[0].schedule = [PumpingStepEvent(time_days=0.10, rate_m3_per_day=180.0)]
    cfg.piezometers[2].faults = VirtualSensorConfig(  # pz_3 frozen after pumping begins
        noise_std=0.002,
        precision_decimals=3,
        frozen_start_days=0.25,
        frozen_end_days=1.20,
    )
    ctrl = DigitalTwinController(cfg, "STAGE2_ISOLATED_FAULT")
    ctrl.run_complete()

    deep_evs = ctrl.get_operational_events("aq_deep_confined", include_milestones=False)
    states = {e.event_state for e in deep_evs}
    assert SegmentedEventState.SENSOR_QUALITY_WARNING in states
    assert SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION not in states

    last_mpz = ctrl.multi_pz_frames[-1]["aq_deep_confined"]
    assert "pz_3" in last_mpz.faulted_or_missing_piezometers
    assert "pz_1" in last_mpz.unaffected_piezometers
    assert last_mpz.spatial_consistency == "FAULT_DOMINATED"


def test_10_and_11_sensor_dropout_and_invalid_flow_telemetry() -> None:
    """Tests 10 & 11: Piezometer WL dropout and missing flow telemetry emit SENSOR_QUALITY_WARNING safely."""
    # Test 10: WL dropout on both deep piezometers
    cfg_wl = _make_clean_two_aquifer_base(duration_days=0.8, timestep_days=0.025)
    cfg_wl.wells[0].schedule = [PumpingStepEvent(time_days=0.10, rate_m3_per_day=150.0)]
    cfg_wl.piezometers[0].faults = VirtualSensorConfig(dropout_start_days=0.30, dropout_end_days=0.45)
    cfg_wl.piezometers[2].faults = VirtualSensorConfig(dropout_start_days=0.30, dropout_end_days=0.45)
    ctrl_wl = DigitalTwinController(cfg_wl, "STAGE2_WL_DROP")
    ctrl_wl.run_complete()
    assert any(
        e.event_state == SegmentedEventState.SENSOR_QUALITY_WARNING
        for e in ctrl_wl.get_operational_events("aq_deep_confined")
    )

    # Test 11: Invalid / missing flow telemetry on Borewell A must NOT mark aq_shallow invalid
    cfg_fl = _make_clean_two_aquifer_base(duration_days=0.8, timestep_days=0.025)
    cfg_fl.wells[0].schedule = [PumpingStepEvent(time_days=0.10, rate_m3_per_day=150.0)]
    cfg_fl.wells[0].flow_sensor = VirtualSensorConfig(dropout_start_days=0.25, dropout_end_days=0.40)
    ctrl_fl = DigitalTwinController(cfg_fl, "STAGE2_FLOW_DROP")
    ctrl_fl.run_complete()
    deep_warns = [
        e
        for e in ctrl_fl.get_operational_events("aq_deep_confined")
        if e.event_state == SegmentedEventState.SENSOR_QUALITY_WARNING
    ]
    assert len(deep_warns) >= 1
    assert any("MISSING_FLOW" in w.sensor_quality_status for w in deep_warns)
    shallow_warns = [
        e
        for e in ctrl_fl.get_operational_events("aq_shallow_confined")
        if e.event_state == SegmentedEventState.SENSOR_QUALITY_WARNING
    ]
    assert len(shallow_warns) == 0


def test_15_operational_report_excludes_all_layer_a_truth_and_rejects_layer_a_inputs() -> None:
    """Test 15: Operational event reports JSON/MD/CSV never leak borewell_c, gt_*, or injected labels."""
    ctrl = DigitalTwinController(load_scenario("S14"), "S14")
    ctrl.run_complete()
    target = next(
        e
        for e in ctrl.get_operational_events("aq_deep_confined", include_milestones=False)
        if e.event_state == SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION
    )
    report: OperationalEventReport = ctrl.generate_operational_event_report(target.event_id)
    assert report.aquifer_id == "aq_deep_confined"
    assert set(report.affected_piezometers) == {"pz_1", "pz_3"}
    assert "pz_2" not in report.expected_hydraulic_response
    assert all(w["well_id"] in ("borewell_a", "borewell_b") for w in report.registered_pump_activity)

    json_txt = export_operational_event_json(report).decode("utf-8")
    md_txt = export_operational_event_markdown(report).decode("utf-8")
    csv_txt = export_operational_event_csv(
        target, ctrl.observable_context, ctrl.telemetry_frames, ctrl.residual_frames, ctrl.detection_frames
    ).decode("utf-8")

    forbidden = ("borewell_c", "gt_", "true_heads", "actual_well_rates", "injected_sensor_faults", "220.0", "unmonitored")
    for payload in (json_txt, md_txt, csv_txt):
        low = payload.lower()
        for tok in forbidden:
            assert tok not in low, f"Forbidden Layer A token '{tok}' leaked into operational export!"
        assert "illegal extraction confirmed" not in low

    parsed = json.loads(json_txt)
    assert parsed["disclaimer"] and "Synthetic" in parsed["disclaimer"]

    # Runtime Layer A TypeError guards across new Stage 2 APIs
    gt_snap = ctrl.session.get_ground_truth_history()[0]
    field_snap = ctrl.session.get_hydraulic_field()
    for bad in (ctrl.session, ctrl.config, gt_snap, field_snap):
        with pytest.raises(TypeError):
            MultiPiezometerFingerprintAssessor(bad)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            OperationalEventSegmenter(bad)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            build_operational_event_report(
                bad, "S14", target, ctrl.telemetry_frames, ctrl.residual_frames, ctrl.detection_frames, 2.0  # type: ignore[arg-type]
            )


def test_16_controller_cache_invalidation_on_aquifer_and_wl_config_changes() -> None:
    """Test 16: Changing solved_aquifers, aquifer_layer_id, or water_level_monitored invalidates controller cache."""
    # Single-aquifer baseline trains ML cleanly
    cfg_single = load_scenario("S02").model_copy(deep=True)
    ctrl = DigitalTwinController(cfg_single, "S02")
    ctrl.ensure_ml_and_fingerprints()
    assert ctrl.ml_status.startswith("READY")
    sig_single = ctrl._ml_trained_for_signature

    # Change water_level_monitored on well_a -> signature MUST change & invalidate old model
    cfg_no_wl = cfg_single.model_copy(deep=True)
    cfg_no_wl.wells[0].water_level_monitored = False
    ctrl.load_new_config(cfg_no_wl, fit_ml=False)
    assert ctrl._ml_trained_for_signature == sig_single  # signature still old until re-evaluated
    assert ctrl.ml_status == "UNINITIALIZED"
    assert ctrl.anomaly_models is None
    assert ctrl.detector.anomaly_models is None

    # Change to two-aquifer S13 -> cache invalidated and multi-aquifer ML safely deferred
    cfg_two = load_scenario("S13").model_copy(deep=True)
    ctrl.load_new_config(cfg_two, fit_ml=True)
    assert ctrl.ml_status == "DEFERRED_MULTI_AQUIFER"
    assert ctrl.anomaly_models is None

    # Mutate solved aquifer transmissivity -> signature invalidates cleanly
    cfg_two_mod = cfg_two.model_copy(deep=True)
    cfg_two_mod.aquifer.solved_aquifers[0].transmissivity_m2_per_day = 85.0
    sig_before = ctrl._context_signature(ctrl.observable_context)
    ctrl.load_new_config(cfg_two_mod, fit_ml=False)
    sig_after = ctrl._context_signature(ctrl.observable_context)
    assert sig_before != sig_after
    assert ctrl.ml_status == "UNINITIALIZED"

    # Reject operational control of hidden borewell_c
    with pytest.raises(ValueError):
        ctrl.set_well_pump_state("borewell_c", True, 200.0)


def test_stage2_causal_future_invariance_for_segmenter_and_multi_pz() -> None:
    """Strict causality check: mutating frames at t > t_k yields zero change in segments/fingerprints <= t_k."""
    sim = SimulationSession(load_scenario("S14"))
    sim.run_all()
    bundle = extract_observable_inputs(sim)
    k = 200

    def _run_prefix(b):
        feats = CausalFeaturePipeline(b.context).process_bundle(b)
        eng = ExpectedHydraulicResponseEngine(b.context)
        res = eng.evaluate_bundle(b, feature_frames=feats)
        rec = RecoveryMonitor(b.context)
        det = HybridAnomalyDetector(b.context)
        mpz = MultiPiezometerFingerprintAssessor(b.context)
        seg = OperationalEventSegmenter(b.context)
        rw = eng.get_reconstructed_well_configs()
        mpz_list = []
        seg_list = []
        for tf, f_m, r_f in zip(b.telemetry_frames, feats, res):
            rc_m = {p: rec.assess(tf.timestamp_days, f_m.get(p), r_f.points.get(p), rw) for p in r_f.points}
            dt_m = {p: det.detect_step(p, r_f, f_m, recovery=rc_m.get(p)) for p in r_f.points}
            mp_m = mpz.evaluate_step(tf, r_f, dt_m)
            sg_m = seg.process_step(tf, f_m, r_f, dt_m, rc_m, mp_m)
            mpz_list.append({a: v.model_dump() for a, v in mp_m.items()})
            seg_list.append({a: v.model_dump() for a, v in sg_m.items()})
        return mpz_list, seg_list

    mpz1, seg1 = _run_prefix(bundle)
    mut = bundle.model_copy(deep=True)
    for frame in mut.telemetry_frames[k + 1 :]:
        for m in frame.measurements.values():
            if m.measured_head_m is not None:
                m.measured_head_m = -25.0
            if m.registered_pumping_rate_m3_per_day is not None:
                m.registered_pumping_rate_m3_per_day = 999.0
    mpz2, seg2 = _run_prefix(mut)

    assert mpz1[: k + 1] == mpz2[: k + 1]
    assert seg1[: k + 1] == seg2[: k + 1]
