"""Stage 1 Site Topology, Aquifer Layering, Screen Validation & Opt-Out Well Monitoring Tests."""

from __future__ import annotations

import math

import numpy as np
import pytest
from pydantic import ValidationError

from aquatrace.detection import ExpectedHydraulicResponseEngine, HybridAnomalyDetector
from aquatrace.features import CausalFeaturePipeline
from aquatrace.hydraulics import evaluate_points_hydraulics, theis_drawdown
from aquatrace.scenarios import list_scenarios, load_scenario
from aquatrace.schemas.aquifer import AquiferConfig, AquiferLayerSpec, GeologicalStratumSpec
from aquatrace.schemas.detection import DetectionState
from aquatrace.schemas.simulation import SimulationConfig
from aquatrace.schemas.telemetry import ChannelStatus, SensorQualityFlag
from aquatrace.schemas.wells import PiezometerConfig, PumpingStepEvent, VirtualSensorConfig, WellConfig
from aquatrace.simulation import (
    SimulationSession,
    evaluate_operational_hydraulic_field,
    extract_observable_inputs,
)


def test_1_valid_two_aquifer_site_configuration_and_decoupling() -> None:
    """Test 1: S13 two-aquifer config loads, solves independently per aquifer, and maintains NORMAL consistency."""
    cfg = load_scenario("S13")
    assert len(cfg.aquifer.get_solved_aquifers()) == 2
    assert len(cfg.aquifer.geological_strata) == 3
    assert all(not s.is_hydraulically_solved for s in cfg.aquifer.geological_strata)
    assert len(cfg.wells) == 4
    assert len(cfg.piezometers) == 3

    sim = SimulationSession(cfg)
    sim.run_all()
    bundle = extract_observable_inputs(sim)
    feats = CausalFeaturePipeline(bundle.context).process_bundle(bundle)
    res = ExpectedHydraulicResponseEngine(bundle.context).evaluate_bundle(bundle, feature_frames=feats)

    det = HybridAnomalyDetector(bundle.context)
    final_res = res[-1].points

    # PZ-1 and PZ-3 (aq_deep_confined) observe Borewells A & B only, never Borewell D (aq_shallow_confined)
    assert set(final_res["pz_1"].per_well_expected_drawdown_m) == {"borewell_a", "borewell_b"}
    assert set(final_res["pz_3"].per_well_expected_drawdown_m) == {"borewell_a", "borewell_b"}
    # PZ-2 (aq_shallow_confined) observes Borewell D only, never Borewells A or B
    assert set(final_res["pz_2"].per_well_expected_drawdown_m) == {"borewell_d"}
    assert final_res["pz_2"].baseline_head_m == 46.5
    assert final_res["pz_1"].baseline_head_m == 42.0

    # Per-aquifer measured_pre_pumping baseline remains unblocked in resting Aquifer 2 even if Aquifer 1 pumps from t=0
    cfg_t0 = cfg.model_copy(deep=True)
    cfg_t0.baseline_mode = "measured_pre_pumping"
    cfg_t0.measured_baseline_window_days = 0.08
    cfg_t0.wells[3].schedule = [PumpingStepEvent(time_days=0.0, rate_m3_per_day=90.0)]  # borewell_d in aq_shallow
    sim_t0 = SimulationSession(cfg_t0)
    sim_t0.run_all()
    b2 = extract_observable_inputs(sim_t0)
    f2 = CausalFeaturePipeline(b2.context).process_bundle(b2)
    r2 = ExpectedHydraulicResponseEngine(b2.context).evaluate_bundle(b2, feature_frames=f2)
    assert r2[-1].points["pz_1"].baseline_head_m is not None
    assert abs(r2[-1].points["pz_1"].baseline_head_m - 42.0) < 0.03
    assert r2[-1].points["pz_2"].baseline_head_m is None  # aq_shallow pumped from t=0 -> unavailable

    # Detector runs cleanly across all 3 piezometers in S13
    for pz_id in ("pz_1", "pz_2", "pz_3"):
        outs = [det.detect_step(pz_id, r, f) for r, f in zip(res, feats)]
        assert outs[-1].state in (DetectionState.NORMAL, DetectionState.RECOVERING)


def test_2_valid_one_aquifer_with_strata_and_screens() -> None:
    """Test 2: Valid one-aquifer config with illustrative strata and screen bounds validates and simulates."""
    aq = AquiferConfig(
        transmissivity_m2_per_day=100.0,
        storativity=1.5e-4,
        initial_head_m=44.0,
        thickness_m=20.0,
        default_aquifer_id="aq_single",
        geological_strata=[
            GeologicalStratumSpec(stratum_id="cap", name="Upper Clay", top_depth_m=0.0, bottom_depth_m=15.0)
        ],
        solved_aquifers=[
            AquiferLayerSpec(
                aquifer_id="aq_single",
                name="Main Confined",
                top_depth_m=15.0,
                bottom_depth_m=35.0,
                transmissivity_m2_per_day=100.0,
                storativity=1.5e-4,
                initial_head_m=44.0,
            )
        ],
    )
    cfg = SimulationConfig(
        scenario_id="ONE_AQ",
        name="Single Solved Aquifer Test",
        duration_days=0.5,
        timestep_days=0.05,
        aquifer=aq,
        wells=[
            WellConfig(
                well_id="w1",
                label="W1",
                x_m=0.0,
                y_m=0.0,
                aquifer_layer_id="aq_single",
                screen_top_depth_m=18.0,
                screen_bottom_depth_m=32.0,
                water_level_monitored=False,
                schedule=[PumpingStepEvent(time_days=0.1, rate_m3_per_day=120.0)],
            )
        ],
        piezometers=[
            PiezometerConfig(
                piezometer_id="pz1",
                label="PZ1",
                x_m=25.0,
                y_m=0.0,
                aquifer_layer_id="aq_single",
                observation_depth_m=25.0,
                screen_top_depth_m=22.0,
                screen_bottom_depth_m=28.0,
            )
        ],
    )
    sim = SimulationSession(cfg)
    steps = sim.run_all()
    assert len(steps) == 11
    assert steps[-1][1].true_heads_m["pz1"] < 44.0


def test_3_invalid_aquifer_references_and_excess_layers_rejected() -> None:
    """Test 3: Rejects >2 solved aquifers, overlapping layers/strata, and unknown aquifer_layer_id."""
    # More than 2 solved aquifers rejected
    with pytest.raises(ValidationError):
        AquiferConfig(
            default_aquifer_id="aq1",
            solved_aquifers=[
                AquiferLayerSpec(
                    aquifer_id=f"aq{i}",
                    name=f"A{i}",
                    top_depth_m=float(i * 15),
                    bottom_depth_m=float(i * 15 + 10),
                    transmissivity_m2_per_day=100.0,
                    storativity=2e-4,
                    initial_head_m=45.0,
                )
                for i in (1, 2, 3)
            ],
        )

    # Overlapping geological stratum and solved aquifer rejected
    with pytest.raises(ValidationError):
        AquiferConfig(
            default_aquifer_id="aq1",
            geological_strata=[GeologicalStratumSpec(stratum_id="st", name="Clay", top_depth_m=0.0, bottom_depth_m=20.0)],
            solved_aquifers=[
                AquiferLayerSpec(
                    aquifer_id="aq1",
                    name="Confined",
                    top_depth_m=15.0,
                    bottom_depth_m=35.0,
                    transmissivity_m2_per_day=100.0,
                    storativity=2e-4,
                    initial_head_m=45.0,
                )
            ],
        )

    # Well or piezometer referencing unknown aquifer_layer_id rejected
    base = load_scenario("S13").model_dump()
    bad_well = dict(base)
    bad_well["wells"] = [dict(w) for w in base["wells"]]
    bad_well["wells"][0]["aquifer_layer_id"] = "nonexistent_aquifer"
    with pytest.raises(ValidationError):
        SimulationConfig.model_validate(bad_well)

    bad_pz = dict(base)
    bad_pz["piezometers"] = [dict(p) for p in base["piezometers"]]
    bad_pz["piezometers"][0]["aquifer_layer_id"] = "nonexistent_aquifer"
    with pytest.raises(ValidationError):
        SimulationConfig.model_validate(bad_pz)


def test_4_invalid_and_out_of_range_screen_intervals_rejected() -> None:
    """Test 4: Rejects partial screen definitions, inverted bounds, and screens outside aquifer intervals."""
    # Only screen_top provided without screen_bottom
    with pytest.raises(ValidationError):
        WellConfig(well_id="w1", label="W1", x_m=0.0, y_m=0.0, screen_top_depth_m=10.0)

    # Inverted bounds
    with pytest.raises(ValidationError):
        WellConfig(well_id="w1", label="W1", x_m=0.0, y_m=0.0, screen_top_depth_m=30.0, screen_bottom_depth_m=20.0)

    # Piezometer observation_depth_m outside its own screen interval
    with pytest.raises(ValidationError):
        PiezometerConfig(
            piezometer_id="pz1",
            label="PZ1",
            x_m=0.0,
            y_m=0.0,
            observation_depth_m=15.0,
            screen_top_depth_m=20.0,
            screen_bottom_depth_m=30.0,
        )

    # Well screen protruding outside assigned aquifer [32.0, 57.0]
    base = load_scenario("S13").model_dump()
    bad_well_screen = dict(base)
    bad_well_screen["wells"] = [dict(w) for w in base["wells"]]
    bad_well_screen["wells"][0]["screen_top_depth_m"] = 25.0  # Shallow aquitard top < 32.0 m!
    with pytest.raises(ValidationError):
        SimulationConfig.model_validate(bad_well_screen)

    # Piezometer screen protruding outside assigned shallow aquifer [12.0, 24.0]
    bad_pz_screen = dict(base)
    bad_pz_screen["piezometers"] = [dict(p) for p in base["piezometers"]]
    bad_pz_screen["piezometers"][1]["screen_bottom_depth_m"] = 28.0  # > 24.0 m!
    with pytest.raises(ValidationError):
        SimulationConfig.model_validate(bad_pz_screen)


def test_5_and_6_opt_out_well_water_level_and_not_applicable_behavior() -> None:
    """Tests 5 & 6: Pumping well with water_level_monitored=False emits NOT_APPLICABLE head & skips WL detection."""
    sim = SimulationSession(load_scenario("S13"))
    steps = sim.run_steps(40)
    tf_last, _ = steps[-1]

    for w_id in ("borewell_a", "borewell_b", "borewell_d"):
        meas = tf_last.measurements[w_id]
        assert meas.channel_validity.water_level == ChannelStatus.NOT_APPLICABLE
        assert meas.measured_head_m is None
        assert meas.measured_depth_to_water_m is None
        assert meas.channel_validity.flow == ChannelStatus.VALID
        assert meas.registered_pumping_rate_m3_per_day is not None
        assert meas.quality_flags == [SensorQualityFlag.VALID]

    # Flow sensor dropout still marks flow MISSING while water_level stays NOT_APPLICABLE
    cfg_drop = load_scenario("S13").model_copy(deep=True)
    cfg_drop.duration_days = 0.25
    cfg_drop.timestep_days = 0.05
    cfg_drop.wells[0].flow_sensor = VirtualSensorConfig(dropout_start_days=0.1, dropout_end_days=0.15)
    sim_drop = SimulationSession(cfg_drop)
    r_drop = sim_drop.run_all()
    tf_drop = next(tf for tf, _ in r_drop if abs(tf.timestamp_days - 0.1) < 1e-6)
    assert tf_drop.measurements["borewell_a"].channel_validity.water_level == ChannelStatus.NOT_APPLICABLE
    assert tf_drop.measurements["borewell_a"].channel_validity.flow == ChannelStatus.MISSING
    assert tf_drop.measurements["borewell_a"].quality_flags == [SensorQualityFlag.MISSING]

    # Features & ExpectedResponse treat flow-only wells as pumping sources, not residual observation targets
    bundle = extract_observable_inputs(sim)
    feats = CausalFeaturePipeline(bundle.context).process_bundle(bundle)
    res = ExpectedHydraulicResponseEngine(bundle.context).evaluate_bundle(bundle, feature_frames=feats)
    assert "borewell_a" in feats[-1]
    assert feats[-1]["borewell_a"].coverage_metadata.water_level_status == ChannelStatus.NOT_APPLICABLE
    assert feats[-1]["borewell_a"].feature_validity["registered_pumping_rate_m3_per_day"] is True
    assert set(res[-1].points.keys()) == {"pz_1", "pz_2", "pz_3"}


def test_7_existing_s01_to_s12_backward_compatibility() -> None:
    """Test 7: Preserves S01-S12 behavior, schedules, and Stage 3 S06 detection milestones."""
    ids = set(list_scenarios())
    assert {f"S{i:02d}" for i in range(1, 13)}.issubset(ids)

    sim6 = SimulationSession(load_scenario("S06"))
    sim6.run_all()
    b6 = extract_observable_inputs(sim6)
    assert b6.context.monitored_wells[0].water_level_monitored is True
    f6 = CausalFeaturePipeline(b6.context).process_bundle(b6)
    r6 = ExpectedHydraulicResponseEngine(b6.context).evaluate_bundle(b6, feature_frames=f6)
    d6 = HybridAnomalyDetector(b6.context)
    outs6 = [d6.detect_step("pz_1", r, f) for r, f in zip(r6, f6)]
    assert outs6[-1].state == DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN
    assert abs((r6[-1].points["pz_1"].head_residual_m or 0.0) - 1.2692) < 0.01


def test_8_hidden_borewell_c_isolation_in_s14() -> None:
    """Test 8: S14 hides borewell_c completely from operational telemetry/fields while PZ-3/PZ-1 respond cleanly."""
    sim = SimulationSession(load_scenario("S14"))
    sim.run_all()
    bundle = extract_observable_inputs(sim)

    ctx_json = bundle.context.model_dump_json()
    assert "borewell_c" not in ctx_json
    assert "220.0" not in ctx_json
    assert "ground_truth" not in ctx_json
    assert [w.well_id for w in bundle.context.monitored_wells] == ["borewell_a", "borewell_b", "borewell_d"]

    feats = CausalFeaturePipeline(bundle.context).process_bundle(bundle)
    res = ExpectedHydraulicResponseEngine(bundle.context).evaluate_bundle(bundle, feature_frames=feats)
    det = HybridAnomalyDetector(bundle.context)

    outs_pz1 = [det.detect_step("pz_1", r, f) for r, f in zip(res, feats)]
    outs_pz2 = [det.detect_step("pz_2", r, f) for r, f in zip(res, feats)]
    outs_pz3 = [det.detect_step("pz_3", r, f) for r, f in zip(res, feats)]

    # PZ-3 (18.0 m from hidden borewell_c in aq_deep) and PZ-1 (80.6 m) both detect unexplained drawdown
    assert outs_pz3[-1].state == DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN
    assert outs_pz1[-1].state == DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN
    # PZ-3 onset occurs earlier and with larger residual than PZ-1
    t_pz3 = next(o.timestamp_days for o in outs_pz3 if o.state == DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN)
    t_pz1 = next(o.timestamp_days for o in outs_pz1 if o.state == DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN)
    assert t_pz3 < t_pz1
    assert (res[-1].points["pz_3"].head_residual_m or 0.0) > (res[-1].points["pz_1"].head_residual_m or 0.0)

    # PZ-2 (aq_shallow_confined) stays completely unaffected and NORMAL
    assert all(o.state == DetectionState.NORMAL for o in outs_pz2)
    assert abs(res[-1].points["pz_2"].head_residual_m or 0.0) < 0.05

    # Operational spatial fields per aquifer exclude borewell_c
    eng = ExpectedHydraulicResponseEngine(bundle.context)
    eng.evaluate_bundle(bundle, feature_frames=feats)
    recon = eng.get_reconstructed_well_configs()
    op_deep = evaluate_operational_hydraulic_field(bundle.context, recon, 2.0, 576, aquifer_id="aq_deep_confined")
    op_shallow = evaluate_operational_hydraulic_field(bundle.context, recon, 2.0, 576, aquifer_id="aq_shallow_confined")
    assert set(op_deep.per_well_drawdown_m.keys()) == {"borewell_a", "borewell_b"}
    assert set(op_shallow.per_well_drawdown_m.keys()) == {"borewell_d"}


def test_9_no_unintended_changes_to_existing_hydraulic_calculations() -> None:
    """Test 9: Two-aquifer routing preserves exact analytical Theis drawdown & point/grid superposition."""
    cfg = load_scenario("S14")
    sim = SimulationSession(cfg)
    steps = sim.run_all()
    _, gt_last = steps[-1]
    t_end = gt_last.timestamp_days

    deep_spec = cfg.aquifer.as_aquifer_config_for_layer("aq_deep_confined")
    shallow_spec = cfg.aquifer.as_aquifer_config_for_layer("aq_shallow_confined")
    deep_wells = [w for w in cfg.wells if w.aquifer_layer_id == "aq_deep_confined"]
    shallow_wells = [w for w in cfg.wells if w.aquifer_layer_id == "aq_shallow_confined"]

    hyd_deep = evaluate_points_hydraulics(deep_wells, [-25.0, 40.0], [5.0, 5.0], t_end, deep_spec)
    hyd_shallow = evaluate_points_hydraulics(shallow_wells, [5.0], [-15.0], t_end, shallow_spec)

    assert math.isclose(gt_last.true_heads_m["pz_1"], float(hyd_deep["head_m"][0]), rel_tol=1e-12)  # type: ignore[index]
    assert math.isclose(gt_last.true_heads_m["pz_3"], float(hyd_deep["head_m"][1]), rel_tol=1e-12)  # type: ignore[index]
    assert math.isclose(gt_last.true_heads_m["pz_2"], float(hyd_shallow["head_m"][0]), rel_tol=1e-12)  # type: ignore[index]

    # Single shallow well analytical check on pz_2: borewell_d @ 90 m^3/d starting t=0.20d
    r_d_pz2 = math.hypot(5.0 - 15.0, -15.0 - (-55.0))
    s_ref_pz2 = float(theis_drawdown(90.0, r_d_pz2, t_end - 0.20, 65.0, 0.00035))
    assert math.isclose(gt_last.true_drawdowns_m["pz_2"], s_ref_pz2, rel_tol=1e-12)
    assert math.isclose(gt_last.true_heads_m["pz_2"], 46.5 - s_ref_pz2, rel_tol=1e-12)

    # Spatial grid field for aq_deep includes borewell_a + borewell_b + borewell_c, while aq_shallow has borewell_d only
    gt_deep_grid = sim.get_hydraulic_field(step_index=gt_last.step_index, aquifer_id="aq_deep_confined")
    gt_shallow_grid = sim.get_hydraulic_field(step_index=gt_last.step_index, aquifer_id="aq_shallow_confined")
    assert gt_deep_grid is not None and gt_shallow_grid is not None
    assert set(gt_deep_grid.per_well_drawdown_m.keys()) == {"borewell_a", "borewell_b", "borewell_c"}
    assert set(gt_shallow_grid.per_well_drawdown_m.keys()) == {"borewell_d"}
    assert np.all(np.asarray(gt_shallow_grid.head_m) <= 46.5 + 1e-12)
