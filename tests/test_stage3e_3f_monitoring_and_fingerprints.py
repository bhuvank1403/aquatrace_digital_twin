"""Stage 3E (Live Hydraulic Monitoring) and Stage 3F (Multi-Piezometer Fingerprint Intelligence) tests."""

from __future__ import annotations

import math
from pathlib import Path

from streamlit.testing.v1 import AppTest

from aquatrace.evaluation.metrics import build_timeseries_dataframe
from aquatrace.scenarios.loader import load_scenario
from aquatrace.schemas.detection import DetectionState
from aquatrace.schemas.telemetry import ChannelStatus, SensorQualityFlag
from aquatrace.ui.charts import (
    build_drawdown_comparison_figure,
    build_flow_telemetry_figure,
    build_head_comparison_figure,
    build_multi_pz_head_comparison_figure,
    build_multi_pz_residual_comparison_figure,
    build_operational_monitoring_map,
    build_residual_uncertainty_figure,
    build_standardized_residual_figure,
)
from aquatrace.ui.panels import _extract_anomaly_intervals, _extract_transition_times, _spatial_consistency_explanation
from aquatrace.ui.state import DigitalTwinController

APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")


def test_stage3e_empty_history_and_app_rendering() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    assert not at.exception
    at.radio(key="aquatrace_primary_nav").set_value("Monitoring & Intelligence").run()
    assert "Monitoring Awaiting Simulation Steps" in "\n".join(m.value for m in at.markdown)
    at.radio(key="aquatrace_monitoring_nav").set_value("Hydraulic Fingerprints").run()
    assert "Fingerprints Awaiting Simulation Steps" in "\n".join(m.value for m in at.markdown)


def test_stage3e_charts_residual_sign_uncertainty_and_missing_gaps() -> None:
    cfg = load_scenario("S07")  # Includes sensor dropout
    ctrl = DigitalTwinController(config=cfg, scenario_id="S07")
    ctrl.run_complete()

    pt_id = ctrl.selected_point_id
    df = build_timeseries_dataframe(
        point_id=pt_id,
        telemetry_frames=ctrl.telemetry_frames,
        residual_frames=ctrl.residual_frames,
        detections=[d[pt_id] for d in ctrl.detection_frames if pt_id in d],
        ground_truth=None,
    )
    # Inject a guaranteed missing sample copy to verify gap preservation
    df_gap = df.copy()
    df_gap.loc[5, "observed_head_m"] = None
    df_gap.loc[5, "head_residual_m"] = None

    fig_head = build_head_comparison_figure(
        df_gap,
        pt_id,
        include_truth=False,
        show_uncertainty_band=True,
        current_time_days=ctrl.session.clock.current_time_days,
        transition_times=_extract_transition_times(ctrl, ctrl.observable_context.aquifer.default_aquifer_id),
        anomaly_intervals=_extract_anomaly_intervals(ctrl, pt_id),
    )
    head_json = fig_head.to_json()
    assert "Not a 95% CI" in head_json
    assert '"connectgaps":false' in head_json

    fig_dd = build_drawdown_comparison_figure(
        df_gap,
        pt_id,
        baseline_head_m=ctrl.residual_frames[-1].points[pt_id].baseline_head_m,
        baseline_mode=str(ctrl.residual_frames[-1].points[pt_id].baseline_mode),
    )
    assert "increasing drawdown = falling head" in fig_dd.to_json()

    fig_res = build_residual_uncertainty_figure(df_gap, pt_id)
    assert "R_head = H_expected - H_observed" in fig_res.to_json()

    z_ts = [d_map[pt_id].timestamp_days for d_map in ctrl.detection_frames]
    z_vals = [d_map[pt_id].evidence.method_scores.physics_z_score for d_map in ctrl.detection_frames]
    z_states = [d_map[pt_id].state for d_map in ctrl.detection_frames]
    z_pers = [d_map[pt_id].persistence_steps for d_map in ctrl.detection_frames]
    fig_z = build_standardized_residual_figure(z_ts, z_vals, z_states, z_pers, pt_id)
    assert "Standardized Residual" in fig_z.to_json()

    # Check canonical residual sign on valid step
    valid_row = df.dropna(subset=["expected_head_m", "observed_head_m", "head_residual_m"]).iloc[-1]
    assert math.isclose(
        float(valid_row["head_residual_m"]),
        float(valid_row["expected_head_m"]) - float(valid_row["observed_head_m"]),
        abs_tol=1e-9,
    )


def test_stage3e_3f_s13_baseline_and_s14_two_aquifer_behavior() -> None:
    # S13 baseline: no unexplained drawdown, independent shallow & deep
    ctrl_13 = DigitalTwinController(config=load_scenario("S13"), scenario_id="S13")
    ctrl_13.run_complete()
    assert ctrl_13.ml_status == "DEFERRED_MULTI_AQUIFER"
    assert not _extract_anomaly_intervals(ctrl_13, "pz_1")
    assert not _extract_anomaly_intervals(ctrl_13, "pz_2")
    assert not _extract_anomaly_intervals(ctrl_13, "pz_3")
    mpz_13 = ctrl_13.multi_pz_frames[-1]
    assert mpz_13["aq_deep_confined"].spatial_consistency == "CONSISTENT_WITH_REGISTERED"
    assert mpz_13["aq_shallow_confined"].spatial_consistency == "CONSISTENT_WITH_REGISTERED"

    # S14 anomaly: deep PZ-1 and PZ-3 coherent excess, shallow PZ-2 unaffected, cause undetermined
    ctrl_14 = DigitalTwinController(config=load_scenario("S14"), scenario_id="S14")
    ctrl_14.run_complete()
    assert ctrl_14.ml_status == "DEFERRED_MULTI_AQUIFER"
    mpz_14 = ctrl_14.multi_pz_frames[-1]
    assert mpz_14["aq_deep_confined"].spatial_consistency == "COHERENT_MULTI_PZ_EXCESS"
    assert set(mpz_14["aq_deep_confined"].affected_piezometers) == {"pz_1", "pz_3"}
    assert mpz_14["aq_shallow_confined"].spatial_consistency == "CONSISTENT_WITH_REGISTERED"
    assert _extract_anomaly_intervals(ctrl_14, "pz_1")
    assert _extract_anomaly_intervals(ctrl_14, "pz_3")
    assert not _extract_anomaly_intervals(ctrl_14, "pz_2")

    deep_events = [
        e for e in ctrl_14.get_operational_events(aquifer_id="aq_deep_confined", include_milestones=False)
        if e.cause_attribution == "UNDETERMINED"
    ]
    assert deep_events


def test_stage3f_spatial_consistency_explanations_and_operational_map() -> None:
    txt_iso, tone_iso, _ = _spatial_consistency_explanation("SINGLE_PZ_ISOLATED_ANOMALY")
    assert "not sufficient" in txt_iso
    assert tone_iso == "warning"

    txt_con, tone_con, _ = _spatial_consistency_explanation("CONTRADICTORY_MULTI_PZ_RESPONSE")
    assert "contradictory" in txt_con.lower()
    assert tone_con == "warning"

    ctrl = DigitalTwinController(config=load_scenario("S14"), scenario_id="S14")
    ctrl.step_n(20)
    fig_map = build_operational_monitoring_map(
        ctrl.observable_context,
        ctrl.residual_frames[-1],
        ctrl.detection_frames[-1],
    )
    map_json = fig_map.to_json()
    assert "pz_1" in map_json and "pz_2" in map_json and "pz_3" in map_json
    assert "borewell_c" not in map_json


def test_stage3e_3f_paired_truth_isolation_and_future_invariance() -> None:
    ctrl_a = DigitalTwinController(config=load_scenario("S14"), scenario_id="S14")
    ctrl_b = DigitalTwinController(config=load_scenario("S14"), scenario_id="S14")
    ctrl_a.step_n(15)
    ctrl_b.step_n(15)
    # Diverge future hidden rate after step 15
    ctrl_b.set_hidden_sandbox_well_state("borewell_c", is_on=True, rate_m3_per_day=500.0)

    df_a = build_timeseries_dataframe("pz_1", ctrl_a.telemetry_frames, ctrl_a.residual_frames, [d["pz_1"] for d in ctrl_a.detection_frames], ground_truth=None)
    df_b = build_timeseries_dataframe("pz_1", ctrl_b.telemetry_frames, ctrl_b.residual_frames, [d["pz_1"] for d in ctrl_b.detection_frames], ground_truth=None)

    fig_a = build_head_comparison_figure(df_a, "pz_1", include_truth=False)
    fig_b = build_head_comparison_figure(df_b, "pz_1", include_truth=False)
    assert fig_a.to_json() == fig_b.to_json()
    assert "borewell_c" not in fig_b.to_json()

    flow_fig = build_flow_telemetry_figure(df_b, [w.well_id for w in ctrl_b.observable_context.monitored_wells], include_truth=False)
    assert "borewell_c" not in flow_fig.to_json()

    # Future invariance: stepping ctrl_b further must not mutate previously emitted frames 0..14
    snap_14_before = ctrl_b.residual_frames[14].model_dump()
    ctrl_b.step_n(20)
    assert ctrl_b.residual_frames[14].model_dump() == snap_14_before


def test_stage3e_3f_apptest_monitoring_fingerprints_selection_and_reset() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    assert not at.exception

    # Switch to S14, advance 30 steps
    at.selectbox(key="sidebar_scenario_select").set_value("S14").run()
    at.button(key="btn_load_scenario").click().run()
    [b for b in at.button if b.label == "Run +10"][0].click().run()
    assert not at.exception
    ctrl: DigitalTwinController = at.session_state["aquatrace_controller"]
    assert len(ctrl.telemetry_frames) == 10

    # Navigate to Hydraulic Fingerprints to verify ML deferral message
    at.radio(key="aquatrace_primary_nav").set_value("Monitoring & Intelligence").run()
    at.radio(key="aquatrace_monitoring_nav").set_value("Hydraulic Fingerprints").run()
    info_txt = "\n".join(i.value for i in at.info)
    assert "Multi-aquifer ML assessment is currently deferred" in info_txt

    # Navigate to Piezometer Monitoring; changing selection must not advance time or mutate controller history
    at.radio(key="aquatrace_monitoring_nav").set_value("Piezometer Monitoring").run()
    steps_before = len(ctrl.telemetry_frames)
    at.selectbox(key="mon_pz_select_S14").set_value("pz_2").run()
    assert not at.exception
    assert len(ctrl.telemetry_frames) == steps_before
    assert ctrl.selected_point_id == "pz_2"

    # Reset clears history cleanly
    [b for b in at.button if b.label == "Reset"][0].click().run()
    assert not at.exception
    assert len(ctrl.telemetry_frames) == 0
