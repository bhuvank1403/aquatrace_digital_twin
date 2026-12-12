"""Tests for causal features, detrended noise, step-wise flow uncertainty, ML splits, and S01-S12 detection."""

from __future__ import annotations

import math

import pytest

from aquatrace.detection import (
    ExpectedHydraulicResponseEngine,
    FingerprintEngine,
    HybridAnomalyDetector,
    RecoveryMonitor,
    generate_varied_normal_episodes,
    propagate_expected_response_uncertainty,
    split_episodes_by_group,
)
from aquatrace.detection.expected_response import _ObservableWellScheduleTracker
from aquatrace.detection.ml_models import AnomalyModelBundle, extract_ml_feature_vector
from aquatrace.evaluation import evaluate_detection_run
from aquatrace.features import CausalDetrendedNoiseEstimator, CausalFeaturePipeline
from aquatrace.hydraulics import evaluate_points_hydraulics
from aquatrace.scenarios import list_scenarios, load_scenario
from aquatrace.schemas.detection import (
    DetectionState,
    ExpectedResponseStatus,
    ExpectedResponseUncertaintyConfig,
    RecoveryPhase,
)
from aquatrace.schemas.telemetry import ChannelStatus, SyntheticElectricalTelemetry
from aquatrace.schemas.wells import PumpingStepEvent, VirtualSensorConfig, WellConfig
from aquatrace.simulation import SimulationSession, extract_observable_inputs


def test_detrended_noise_and_step_down_flow_uncertainty() -> None:
    # 1. Noiseless pumping S02 must NOT inflate observed_head_uncertainty_m from physical drawdown slope
    cfg_nl = load_scenario("S02")
    cfg_nl.duration_days = 0.6
    cfg_nl.timestep_days = 0.05
    cfg_nl.wells[0].flow_sensor.noise_std = 0.0
    cfg_nl.piezometers[0].faults = VirtualSensorConfig(noise_std=0.0, precision_decimals=6)
    sim_nl = SimulationSession(cfg_nl)
    sim_nl.run_all()
    b_nl = extract_observable_inputs(sim_nl)
    feats_nl = CausalFeaturePipeline(b_nl.context).process_bundle(b_nl)
    res_nl = ExpectedHydraulicResponseEngine(b_nl.context).evaluate_bundle(b_nl, feature_frames=feats_nl)
    last_nl = res_nl[-1].points["pz_1"]
    assert last_nl.observed_head_uncertainty_m is not None
    # Smooth Theis curvature gives near-zero second differences -> obs_unc stays < 0.01 (not 0.05+ raw rolling std!)
    assert last_nl.observed_head_uncertainty_m < 0.01

    # At standard 5-min timestep (dt=5/1440), second-difference curvature term vanishes near 0.005 m floor
    cfg_fine = load_scenario("S02")
    cfg_fine.duration_days = 0.6
    cfg_fine.wells[0].flow_sensor.noise_std = 0.0
    cfg_fine.piezometers[0].faults = VirtualSensorConfig(noise_std=0.0, precision_decimals=6)
    sim_f = SimulationSession(cfg_fine)
    sim_f.run_all()
    b_f = extract_observable_inputs(sim_f)
    res_f = ExpectedHydraulicResponseEngine(b_f.context).evaluate_bundle(b_f)
    assert (res_f[-1].points["pz_1"].observed_head_uncertainty_m or 1.0) < 0.0052

    # 2. Step-down schedule (200 -> 1.0 m^3/d) must NOT amplify additive flow uncertainty across old step
    aq = b_nl.context.aquifer
    w_sd = WellConfig(
        well_id="well_a",
        label="A",
        x_m=-35.0,
        y_m=0.0,
        schedule=[
            PumpingStepEvent(time_days=0.0, rate_m3_per_day=200.0),
            PumpingStepEvent(time_days=0.9, rate_m3_per_day=1.0),
        ],
    )
    dd_sd = float(evaluate_points_hydraulics([w_sd], [5.0], [10.0], 1.0, aq)["total_drawdown_m"][0])  # type: ignore[index]
    unc_sd, bd_sd = propagate_expected_response_uncertainty(
        [w_sd], [5.0], [10.0], 1.0, aq, [dd_sd], ExpectedResponseUncertaintyConfig()
    )
    # 2% of ~0.307 m drawdown ~ 0.006 m + tiny additive segments (< 0.02 m, nowhere near old 0.15 m blowup)
    assert bd_sd[0].flow_std_m is not None and bd_sd[0].flow_std_m < 0.02
    assert unc_sd[0] < 0.06

    # 3. Direct detrended estimator check on linear ramp
    est = CausalDetrendedNoiseEstimator(window_days=1.0)
    for i, t in enumerate([0.0, 0.07, 0.15, 0.31, 0.50]):
        v = est.update(t, 45.0 - 2.5 * t)
    assert v is not None and v < 1e-12


def test_explicit_baseline_mode_separation_and_unavailable_baseline() -> None:
    cfg = load_scenario("S01")
    cfg.duration_days = 0.5
    cfg.timestep_days = 0.05
    cfg.piezometers[0].faults = VirtualSensorConfig(noise_std=0.0, bias=0.4, precision_decimals=4)
    cfg.baseline_mode = "measured_pre_pumping"
    cfg.measured_baseline_window_days = 0.15

    sim = SimulationSession(cfg)
    sim.run_all()
    b = extract_observable_inputs(sim)
    feats = CausalFeaturePipeline(b.context).process_bundle(b)
    res = ExpectedHydraulicResponseEngine(b.context).evaluate_bundle(b, feature_frames=feats)
    p_end = res[-1].points["pz_1"]
    assert p_end.baseline_mode == "measured_pre_pumping"
    assert math.isclose(p_end.baseline_head_m or 0.0, 45.4, abs_tol=1e-4)
    assert abs(p_end.head_residual_m or 0.0) < 1e-4

    # Under configured_initial_head, the +0.4 m sensor bias produces negative residual (-0.4 m) cleanly
    cfg2 = cfg.model_copy(deep=True)
    cfg2.baseline_mode = "configured_initial_head"
    sim2 = SimulationSession(cfg2)
    sim2.run_all()
    b2 = extract_observable_inputs(sim2)
    res2 = ExpectedHydraulicResponseEngine(b2.context).evaluate_bundle(b2)
    assert math.isclose(res2[-1].points["pz_1"].head_residual_m or 0.0, -0.4, abs_tol=1e-4)

    # If water level missing during baseline window -> UNAVAILABLE_BASELINE (no silent swap!)
    frames_miss = [f.model_copy(deep=True) for f in b.telemetry_frames]
    for f in frames_miss[:4]:
        f.measurements["pz_1"].channel_validity.water_level = ChannelStatus.MISSING
        f.measurements["pz_1"].measured_head_m = None
    out_miss = ExpectedHydraulicResponseEngine(b.context).evaluate_frames(frames_miss[:4])
    assert out_miss[-1].points["pz_1"].status == ExpectedResponseStatus.UNAVAILABLE_BASELINE
    assert out_miss[-1].points["pz_1"].residual_available is False


def test_tracker_persistence_zero_chatter_and_cumulative_missing_duration() -> None:
    b = extract_observable_inputs(SimulationSession(load_scenario("S02")))
    tr = _ObservableWellScheduleTracker(
        b.context.monitored_wells[0],
        deadband_abs_m3_per_day=0.5,
        deadband_rel=0.01,
        max_flow_gap_days=0.2,
    )
    # Zero chatter hysteresis prevents tiny <0.5 m^3/d noise around zero from creating fake starts
    for t, r in ((0.0, 0.0), (0.05, 0.1), (0.10, 0.0), (0.15, 0.2)):
        tr.update(t, ChannelStatus.VALID, r)
    assert len(tr.events) == 1 and tr.latched_rate == 0.0

    # Startup -> VALID -> MISSING -> NOT_SAMPLED -> VALID
    tr.update(0.20, ChannelStatus.VALID, 180.0)
    tr.update(0.25, ChannelStatus.MISSING, None)
    tr.update(0.28, ChannelStatus.NOT_SAMPLED, None)
    assert tr.has_unresolved_missing_flow is True
    assert tr.current_missing_flow_duration_days > 0.05
    tr.update(0.32, ChannelStatus.VALID, 180.0)
    assert tr.has_unresolved_missing_flow is False
    assert tr.current_missing_flow_duration_days == 0.0
    cum_after_1 = tr.cumulative_missing_flow_duration_days
    assert math.isclose(cum_after_1, 0.12, abs_tol=1e-9)

    # Second missing outage accumulates monotonically (never drops below cum_after_1)
    tr.update(0.40, ChannelStatus.MISSING, None)
    assert tr.cumulative_missing_flow_duration_days >= cum_after_1


def test_ml_episode_group_separation_and_core_scenarios_s01_s02_s04_s06() -> None:
    # 1. ML episode-group split integrity & missingness withholding
    ctx2 = extract_observable_inputs(SimulationSession(load_scenario("S02"))).context
    episodes = generate_varied_normal_episodes(ctx2, base_seed=500, n_episodes=8, step_days=0.05)
    train_eps, test_eps = split_episodes_by_group(episodes, train_fraction=0.75, seed=42)
    assert {e.group_id for e in train_eps}.isdisjoint({e.group_id for e in test_eps})
    models = AnomalyModelBundle.fit_on_training_episodes(train_eps, seed=42)
    vec_miss, ok_miss = extract_ml_feature_vector(None, None)
    assert vec_miss is None and not ok_miss

    # Helper to run full pipeline + hybrid detector
    def run_scenario_full(sid: str):
        sim = SimulationSession(load_scenario(sid))
        sim.run_all()
        bundle = extract_observable_inputs(sim)
        feats = CausalFeaturePipeline(bundle.context).process_bundle(bundle)
        res = ExpectedHydraulicResponseEngine(bundle.context).evaluate_bundle(bundle, feature_frames=feats)
        fp = FingerprintEngine()
        fp.fit_from_episodes(
            bundle.context,
            [(ep.feature_frames, ep.residual_frames) for ep in train_eps],
            target_point_id="pz_1",
        )
        det = HybridAnomalyDetector(bundle.context, anomaly_models=models, fingerprint_engine=fp)
        rec_mon = RecoveryMonitor(bundle.context)
        outs = []
        for f_map, r_fr in zip(feats, res):
            rec = rec_mon.assess(r_fr.timestamp_days, f_map.get("pz_1"), r_fr.points.get("pz_1"), [])
            outs.append(det.detect_step("pz_1", r_fr, f_map, recovery=rec))
        ev = evaluate_detection_run("pz_1", outs, sim.get_ground_truth_history())
        return outs, res, ev

    # S01, S02, S04 must avoid false-positive unexplained extraction alerts
    for normal_sid in ("S01", "S02", "S04"):
        outs, _, ev = run_scenario_full(normal_sid)
        assert ev["false_positive_rate"] == 0.0, f"{normal_sid} had false positives: {ev}"
        assert outs[-1].state == DetectionState.NORMAL

    # S06: unregistered extraction must trigger POSSIBLE_UNEXPLAINED_DRAWDOWN after onset with explainable evidence
    outs6, res6, ev6 = run_scenario_full("S06")
    assert ev6["recall"] is not None and ev6["recall"] > 0.75
    assert ev6["false_positive_rate"] == 0.0
    assert outs6[-1].state == DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN
    assert res6[-1].points["pz_1"].head_residual_m is not None and res6[-1].points["pz_1"].head_residual_m > 1.0
    assert "illegal extraction confirmed" not in outs6[-1].evidence.summary.lower()
    assert len(outs6[-1].evidence.alternative_explanations) >= 2


@pytest.mark.parametrize("scenario_id", list_scenarios())
def test_all_twelve_scenarios_end_to_end_safety(scenario_id: str) -> None:
    sim = SimulationSession(load_scenario(scenario_id))
    sim.run_all()
    bundle = extract_observable_inputs(sim)
    feats = CausalFeaturePipeline(bundle.context).process_bundle(bundle)
    res = ExpectedHydraulicResponseEngine(bundle.context).evaluate_bundle(bundle, feature_frames=feats)
    det = HybridAnomalyDetector(bundle.context)
    outs = [det.detect_step("pz_1", r, f) for r, f in zip(res, feats)]
    assert len(outs) == len(bundle.telemetry_frames)

    if scenario_id == "S10":
        assert any(o.state == DetectionState.SENSOR_FAULT for o in outs)
    elif scenario_id == "S11":
        assert any(o.state == DetectionState.INSUFFICIENT_EVIDENCE and o.stale_alert for o in outs)
    elif scenario_id == "S03":
        rec = RecoveryMonitor(bundle.context).assess(
            res[-1].timestamp_days, feats[-1].get("pz_1"), res[-1].points.get("pz_1"), []
        )
        assert rec.phase in (RecoveryPhase.ACTIVE_RECOVERY, RecoveryPhase.RECOVERED)


def test_digital_twin_controller_runs_s04_multiwell_and_s06_with_ml() -> None:
    from aquatrace.ui.state import DigitalTwinController

    for sid, expected_state in (("S04", DetectionState.NORMAL), ("S06", DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN)):
        ctrl = DigitalTwinController(config=load_scenario(sid), scenario_id=sid)
        ctrl.run_complete()
        ev, bench = ctrl.compute_post_hoc_evaluation("pz_1")
        assert ev is not None and bench is not None
        assert ctrl.detection_frames[-1]["pz_1"].state == expected_state
        assert ctrl.detection_frames[-1]["pz_1"].evidence.method_scores.isolation_forest_score is not None


def test_measured_pre_pumping_baseline_excludes_active_pumping_and_handles_insufficient() -> None:
    """Fix 1: Reproduce Stage 3 baseline contamination (window=0.40d, pump starts at t=0.25d)
    and verify active pumping is excluded + unavailable baseline handled safely."""
    base_cfg = load_scenario("S02").model_copy(
        deep=True,
        update={"baseline_mode": "measured_pre_pumping", "measured_baseline_window_days": 0.40},
    )
    sim = SimulationSession(base_cfg)
    sim.run_all()
    bundle = extract_observable_inputs(sim)
    feats = CausalFeaturePipeline(bundle.context).process_bundle(bundle)
    res = ExpectedHydraulicResponseEngine(bundle.context).evaluate_bundle(bundle, feature_frames=feats)

    # Head during pre-pumping [0, 0.25) hovers near 45.0 m; once pumping starts at t=0.25d, head drops
    # Contaminated averaging up to 0.40d produced ~44.8289 m (-0.1711 m bias). Must lock near 45.0 m.
    final_pt = res[-1].points["pz_1"]
    assert final_pt.baseline_head_m is not None
    assert abs(final_pt.baseline_head_m - 45.0) < 0.03
    assert final_pt.head_residual_m is not None
    assert abs(final_pt.head_residual_m) < 0.08
    assert final_pt.status == ExpectedResponseStatus.VALID

    # Causal invariance: baseline & features at t=0.25d must not change if future head readings change
    res_at_quarter = next(r for r in res if abs(r.timestamp_days - 0.25) < 1e-9).points["pz_1"].baseline_head_m
    mutated_bundle = bundle.model_copy(deep=True)
    for tf in mutated_bundle.telemetry_frames:
        if tf.timestamp_days > 0.25:
            tf.measurements["pz_1"].measured_head_m = 20.0
    feats_mut = CausalFeaturePipeline(mutated_bundle.context).process_bundle(mutated_bundle)
    res_mut = ExpectedHydraulicResponseEngine(mutated_bundle.context).evaluate_bundle(
        mutated_bundle, feature_frames=feats_mut
    )
    res_mut_at_quarter = next(r for r in res_mut if abs(r.timestamp_days - 0.25) < 1e-9).points["pz_1"].baseline_head_m
    assert res_at_quarter == res_mut_at_quarter

    # Insufficient baseline: pumping active from t=0.0 -> zero confirmed pre-pumping samples
    wells_t0 = [
        w.model_copy(update={"schedule": [PumpingStepEvent(time_days=0.0, rate_m3_per_day=180.0)]})
        if w.monitored
        else w
        for w in base_cfg.wells
    ]
    cfg_t0 = base_cfg.model_copy(update={"wells": wells_t0})
    sim_t0 = SimulationSession(cfg_t0)
    sim_t0.run_all()
    bundle_t0 = extract_observable_inputs(sim_t0)
    feats_t0 = CausalFeaturePipeline(bundle_t0.context).process_bundle(bundle_t0)
    res_t0 = ExpectedHydraulicResponseEngine(bundle_t0.context).evaluate_bundle(bundle_t0, feature_frames=feats_t0)
    det_t0 = HybridAnomalyDetector(bundle_t0.context)
    out_t0 = det_t0.detect_step("pz_1", res_t0[-1], feats_t0[-1])
    assert res_t0[-1].points["pz_1"].status == ExpectedResponseStatus.UNAVAILABLE_BASELINE
    assert res_t0[-1].points["pz_1"].baseline_head_m is None
    assert out_t0.state == DetectionState.INSUFFICIENT_EVIDENCE


def test_coarse_timestep_and_deferred_ml_training_never_crash() -> None:
    """Fix 3: Reproduce Stage 3 coarse dt=0.05d ML starvation crash and verify ultra-short deferral."""
    from aquatrace.ui.state import DigitalTwinController

    cfg_coarse = load_scenario("S02").model_copy(deep=True, update={"timestep_days": 0.05})
    ctrl_coarse = DigitalTwinController(config=cfg_coarse, scenario_id="S02")
    ctrl_coarse.run_complete()
    assert ctrl_coarse.ml_status.startswith("READY")
    assert ctrl_coarse.anomaly_models is not None
    assert ctrl_coarse.detection_frames[-1]["pz_1"].state == DetectionState.NORMAL

    # Ultra-short duration has fewer than MIN_ML_TRAINING_SAMPLES -> deferred cleanly, physics/stat continue
    cfg_short = load_scenario("S02").model_copy(deep=True, update={"duration_days": 0.10, "timestep_days": 0.05})
    ctrl_short = DigitalTwinController(config=cfg_short, scenario_id="S02")
    ctrl_short.run_complete()
    assert ctrl_short.ml_status.startswith("DEFERRED_INSUFFICIENT_SAMPLES")
    assert ctrl_short.anomaly_models is None
    assert len(ctrl_short.detection_frames) == 3
    assert ctrl_short.detection_frames[-1]["pz_1"].evidence.method_scores.isolation_forest_score is None
    assert ctrl_short.detection_frames[-1]["pz_1"].state == DetectionState.NORMAL


def test_ml_three_way_group_split_and_broad_normal_generalization() -> None:
    """Fix 4: Disjoint train/val/test episode groups and low false-positive rate under broader normal conditions."""
    from aquatrace.detection import split_episodes_train_val_test
    from aquatrace.detection.ml_models import MIN_ML_TRAINING_SAMPLES
    from aquatrace.ui.state import DigitalTwinController

    s02 = load_scenario("S02")
    sim0 = SimulationSession(s02)
    ctx0 = sim0.get_observable_context()
    eps = generate_varied_normal_episodes(ctx0, n_episodes=15, base_seed=42, step_days=0.02)
    tr, val, te = split_episodes_train_val_test(eps)
    tr_g = {e.group_id for e in tr}
    val_g = {e.group_id for e in val}
    te_g = {e.group_id for e in te}
    assert tr and val and te
    assert tr_g.isdisjoint(val_g) and tr_g.isdisjoint(te_g) and val_g.isdisjoint(te_g)

    bundle, status_msg = AnomalyModelBundle.try_fit_on_training_episodes(
        train_episodes=tr,
        val_episodes=val,
        seed=42,
        min_samples=MIN_ML_TRAINING_SAMPLES,
    )
    assert status_msg.startswith("READY") and bundle is not None

    # Elevated noise (0.025m) & broader T/S (95 m2/d, 1.5e-4) must not flood false positives
    cfg_broad = s02.model_copy(
        deep=True,
        update={
            "random_seed": 22,
            "aquifer": s02.aquifer.model_copy(update={"transmissivity_m2_per_day": 95.0, "storativity": 1.5e-4}),
            "piezometers": [
                p.model_copy(update={"faults": p.faults.model_copy(update={"noise_std": 0.025})})
                for p in s02.piezometers
            ],
        },
    )
    ctrl = DigitalTwinController(config=cfg_broad, scenario_id="S02")
    ctrl.run_complete()
    recs = [f["pz_1"] for f in ctrl.detection_frames]
    ml_fpr = sum(1 for r in recs if r.evidence.method_scores.isolation_forest_flagged is True) / len(recs)
    hyb_fpr = sum(
        1 for r in recs if r.state in (DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN, DetectionState.RECOVERY_DEVIATION)
    ) / len(recs)
    assert ml_fpr <= 0.05
    assert hyb_fpr <= 0.02


def test_controller_context_signature_retries_ml_across_duration_and_switch_transitions() -> None:
    """Fix 1: Verify short->long, long->short, reset, and scenario transitions never reuse stale deferral/models."""
    from aquatrace.ui.state import DigitalTwinController

    s02 = load_scenario("S02")
    cfg_short = s02.model_copy(deep=True, update={"duration_days": 0.10, "timestep_days": 0.05})
    ctrl = DigitalTwinController(config=cfg_short, scenario_id="S02")
    sig_short = ctrl._context_signature(ctrl.observable_context)
    ctrl.run_complete()
    assert ctrl.ml_status.startswith("DEFERRED_INSUFFICIENT_SAMPLES")
    assert ctrl.anomaly_models is None
    assert not ctrl.ml_status.startswith("READY")

    # Change ONLY duration_days from 0.10 -> 3.0 on the SAME controller; context signature must change and fit ML
    cfg_long = s02.model_copy(deep=True, update={"duration_days": 3.0, "timestep_days": 0.05})
    ctrl.load_new_config(cfg_long, fit_ml=False)
    sig_long = ctrl._context_signature(ctrl.observable_context)
    assert sig_long != sig_short
    assert ctrl.ml_status == "UNINITIALIZED"
    ctrl.step_once()
    assert ctrl.ml_status.startswith("READY")
    assert ctrl.anomaly_models is not None
    trained_ver_long = ctrl.anomaly_models.metadata.model_version

    # Reverse transition: long (3.0) -> short (0.10) must not keep stale READY model
    ctrl.load_new_config(cfg_short, fit_ml=False)
    assert ctrl._context_signature(ctrl.observable_context) == sig_short
    ctrl.step_once()
    assert ctrl.ml_status.startswith("DEFERRED_INSUFFICIENT_SAMPLES")
    assert ctrl.anomaly_models is None

    # Scenario switch to S06 (default timing/geometry) + reset must train fresh context-appropriate model & replay cleanly
    ctrl.load_new_config(load_scenario("S06"), fit_ml=True)
    assert ctrl.ml_status.startswith("READY")
    assert ctrl.anomaly_models is not None
    assert ctrl.anomaly_models.metadata.model_version != trained_ver_long
    ctrl.step_n(5)
    first_det = [f["pz_1"].model_dump() for f in ctrl.detection_frames]
    ctrl.reset()
    ctrl.step_n(5)
    assert [f["pz_1"].model_dump() for f in ctrl.detection_frames] == first_det


def test_iforest_validation_block_bootstrap_threshold_stability_and_s06_sensitivity() -> None:
    """Fix 2: Larger episode-group validation set + block-bootstrap calibration stabilizes S06 recall across seeds."""
    from aquatrace.detection import split_episodes_train_val_test
    from aquatrace.ui.state import DigitalTwinController

    sc06 = load_scenario("S06")
    sim0 = SimulationSession(sc06)
    ctx0 = sim0.get_observable_context()
    eps = generate_varied_normal_episodes(ctx0, base_seed=911, n_episodes=30, step_days=0.025)
    tr, val, te = split_episodes_train_val_test(eps, seed=11)
    assert len(val) == 8
    assert {e.group_id for e in tr}.isdisjoint({e.group_id for e in val})
    assert {e.group_id for e in val}.isdisjoint({e.group_id for e in te})
    assert {e.group_id for e in tr}.isdisjoint({e.group_id for e in te})

    b1 = AnomalyModelBundle.fit_on_training_episodes(tr, val_episodes=val, seed=11)
    b2 = AnomalyModelBundle.fit_on_training_episodes(tr, val_episodes=val, seed=11)
    assert b1.metadata.threshold_calibration_method == "val_block_bootstrap_q96"
    assert b1.metadata.n_val_episodes == 8
    assert b1.metadata.iforest_threshold == b2.metadata.iforest_threshold

    # Verify standalone IsolationForest & Hybrid sensitivity across representative seeds (11, 33, 106)
    for sd in (11, 33, 106):
        c = DigitalTwinController(config=sc06.model_copy(deep=True, update={"random_seed": sd}), scenario_id="S06")
        c.run_complete()
        gts = c.session.get_ground_truth_history()
        outs = [f["pz_1"] for f in c.detection_frames]
        pos = [i for i, g in enumerate(gts) if g.hidden_extraction_active_any]
        neg = [i for i, g in enumerate(gts) if not g.hidden_extraction_active_any]
        if_rec = sum(1 for i in pos if outs[i].evidence.method_scores.isolation_forest_flagged is True) / len(pos)
        if_fpr = sum(1 for i in neg if outs[i].evidence.method_scores.isolation_forest_flagged is True) / len(neg)
        hyb_rec = sum(
            1
            for i in pos
            if outs[i].state in (DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN, DetectionState.RECOVERY_DEVIATION)
        ) / len(pos)
        assert if_rec >= 0.90
        assert if_fpr == 0.0
        assert hyb_rec >= 0.95
