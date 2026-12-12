"""Adversarial ground-truth isolation, operational 3D isolation, and causality invariance tests."""

from __future__ import annotations

import numpy as np
import pytest
from pydantic import ValidationError

from aquatrace.detection import ExpectedHydraulicResponseEngine, HybridAnomalyDetector
from aquatrace.features import CausalFeaturePipeline
from aquatrace.scenarios import load_scenario
from aquatrace.schemas.ground_truth import GroundTruthSnapshot
from aquatrace.schemas.telemetry import ObservableMeasurement
from aquatrace.simulation import SimulationSession, extract_observable_inputs
from aquatrace.ui.plot_3d import build_aquifer_3d_figure
from aquatrace.ui.state import DigitalTwinController


def test_runtime_boundary_guards_and_deep_copy_isolation() -> None:
    sim = SimulationSession(load_scenario("S06"))
    sim.run_all()
    bundle = extract_observable_inputs(sim)
    gt = sim.get_ground_truth_history()[0]
    field = sim.get_hydraulic_field()

    for bad_obj in (sim, sim.config, gt, field):
        with pytest.raises(TypeError):
            CausalFeaturePipeline(bad_obj)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            ExpectedHydraulicResponseEngine(bad_obj)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            HybridAnomalyDetector(bad_obj)  # type: ignore[arg-type]

    pipe = CausalFeaturePipeline(bundle.context)
    eng = ExpectedHydraulicResponseEngine(bundle.context)
    for bad_step in (gt, field, sim.config):
        with pytest.raises(TypeError):
            pipe.process_frame(bad_step)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            eng.evaluate_step(bad_step)  # type: ignore[arg-type]

    # Observable context must NEVER contain unmonitored hidden Well B or schedules
    ctx_json = bundle.context.model_dump_json()
    assert "well_b" not in ctx_json
    assert "schedule" not in ctx_json
    assert "ground_truth" not in ctx_json
    assert "240.0" not in ctx_json

    # Schemas forbid smuggling ground-truth attributes via dict/JSON deserialization
    with pytest.raises(ValidationError):
        ObservableMeasurement.model_validate(
            {
                "timestamp_days": 0.0,
                "point_id": "pz_1",
                "point_kind": "piezometer",
                "channel_validity": {"water_level": "VALID"},
                "actual_well_rates_m3_per_day": {"well_b": 240.0},
            }
        )

    # Mutating extracted bundle must NOT mutate SimulationSession Layer A/B internal copies
    orig_head = sim.get_telemetry_history()[0].measurements["pz_1"].measured_head_m
    bundle.telemetry_frames[0].measurements["pz_1"].measured_head_m = -999.0
    assert sim.get_telemetry_history()[0].measurements["pz_1"].measured_head_m == orig_head


def test_operational_3d_mode_cannot_reveal_hidden_well_or_true_cone_on_s06() -> None:
    cfg = load_scenario("S06")
    ctrl = DigitalTwinController(config=cfg, scenario_id="S06")
    ctrl.step_n(200)
    last_step = ctrl.telemetry_frames[-1].step_index

    op_field = ctrl.get_3d_field(last_step, "operational")
    gt_field = ctrl.get_3d_field(last_step, "simulation_truth")
    assert op_field is not None and gt_field is not None

    # Operational field must ONLY contain monitored well_a, NEVER hidden well_b
    assert set(op_field.per_well_drawdown_m.keys()) == {"well_a"}
    assert set(gt_field.per_well_drawdown_m.keys()) == {"well_a", "well_b"}
    assert not op_field.is_ground_truth
    assert gt_field.is_ground_truth

    # True drawdown at end of run includes Well B (deep cone at (30, 15)) while operational does not
    assert np.max(gt_field.total_drawdown_m) > np.max(op_field.total_drawdown_m) + 0.5

    # Plotly Operational figure traces must contain zero hidden well text/traces
    fig_op = build_aquifer_3d_figure(op_field, "operational", ctrl.observable_context, truth_config=ctrl.config)
    trace_names = " | ".join(str(tr.name) for tr in fig_op.data)
    assert "well_b" not in trace_names
    assert "HIDDEN" not in trace_names

    fig_gt = build_aquifer_3d_figure(gt_field, "simulation_truth", ctrl.observable_context, truth_config=ctrl.config)
    gt_trace_names = " | ".join(str(tr.name) for tr in fig_gt.data)
    assert "well_b" in gt_trace_names and "HIDDEN" in gt_trace_names


def test_strict_causal_future_data_invariance() -> None:
    sim = SimulationSession(load_scenario("S06"))
    sim.run_all()
    bundle = extract_observable_inputs(sim)
    k = 200

    p1 = CausalFeaturePipeline(bundle.context)
    e1 = ExpectedHydraulicResponseEngine(bundle.context)
    d1 = HybridAnomalyDetector(bundle.context)
    f_orig = p1.process_bundle(bundle)
    r_orig = e1.evaluate_bundle(bundle, feature_frames=f_orig)
    det_orig = [d1.detect_step("pz_1", r, f) for r, f in zip(r_orig, f_orig)]

    mutated = bundle.model_copy(deep=True)
    for frame in mutated.telemetry_frames[k + 1 :]:
        for m in frame.measurements.values():
            m.measured_head_m = -10.0
            if m.registered_pumping_rate_m3_per_day is not None:
                m.registered_pumping_rate_m3_per_day = 9999.0

    p2 = CausalFeaturePipeline(mutated.context)
    e2 = ExpectedHydraulicResponseEngine(mutated.context)
    d2 = HybridAnomalyDetector(mutated.context)
    f_mut = p2.process_bundle(mutated)
    r_mut = e2.evaluate_bundle(mutated, feature_frames=f_mut)
    det_mut = [d2.detect_step("pz_1", r, f) for r, f in zip(r_mut, f_mut)]

    for i in range(k + 1):
        assert {pt: fs.model_dump() for pt, fs in f_orig[i].items()} == {
            pt: fs.model_dump() for pt, fs in f_mut[i].items()
        }
        assert r_orig[i].model_dump() == r_mut[i].model_dump()
        assert det_orig[i].model_dump() == det_mut[i].model_dump()
