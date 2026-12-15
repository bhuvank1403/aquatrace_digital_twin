"""Stage 3A (Application Shell & Lifecycle) and Stage 3B (3D Geological Twin) tests."""

from __future__ import annotations

from pathlib import Path
import pytest
from streamlit.testing.v1 import AppTest

from aquatrace.scenarios.loader import load_scenario
from aquatrace.schemas.telemetry import ChannelStatus, SensorQualityFlag
from aquatrace.ui.controls import get_operational_scenario_info
from aquatrace.ui.plot_3d import _STATIC_GEOMETRY_CACHE, build_aquifer_3d_figure
from aquatrace.ui.state import DigitalTwinController

APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")


# ---------------------------------------------------------------------------
# Stage 3A — Application Shell, Scenario Metadata & Lifecycle Tests
# ---------------------------------------------------------------------------

def test_stage3a_operational_scenario_catalog_excludes_hidden_truth() -> None:
    s13_info = get_operational_scenario_info("S13")
    s14_info = get_operational_scenario_info("S14")
    assert "Recommended" in s13_info["title"]
    assert "Recommended" in s14_info["title"]

    s14_cfg = load_scenario("S14")
    for hw in (w for w in s14_cfg.wells if w.role != "registered"):
        assert hw.well_id not in s14_info["title"]
        assert hw.well_id not in s14_info["operational_desc"]
        for ev in hw.schedule:
            if ev.rate_m3_per_day > 0:
                assert str(int(ev.rate_m3_per_day)) not in s14_info["operational_desc"]
    assert "Borewell C" not in s14_info["operational_desc"]


def test_stage3a_app_shell_navigation_and_passive_rerun_invariance() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    assert not at.exception
    assert any("AQUATRACE" in m.value for m in at.sidebar.markdown)
    assert any("SIMULATION" in m.value for m in at.markdown)
    assert any("Groundwater Overview" in m.value for m in at.markdown)

    # Verify 9 WORKSPACE destinations exist in sidebar and zero redundant primary/secondary radio nav bars exist
    expected_pages = [
        "Overview",
        "Digital Twin",
        "Operations",
        "Monitoring",
        "Fingerprints",
        "Events",
        "Recovery",
        "Reports",
        "Sandbox",
    ]
    sidebar_btn_keys = {b.key for b in at.sidebar.button}
    for page_name in expected_pages:
        assert f"nav_btn_{page_name}" in sidebar_btn_keys
    assert not any(r.key in ("aquatrace_primary_nav", "aquatrace_monitoring_nav") for r in at.radio)
    at.sidebar.button(key="nav_btn_Monitoring").click().run()
    assert at.session_state["aquatrace_active_page"] == "Monitoring"

    ctrl = at.session_state["aquatrace_controller"]
    ctrl_id = id(ctrl)

    # Step once, then trigger passive reruns (e.g. switching flow unit)
    [b for b in at.button if b.label == "Step (+1)"][0].click().run()
    step_count_before = len(ctrl.telemetry_frames)
    events_before = len(ctrl.get_operational_events())

    at.radio(key="sidebar_flow_unit").set_value("L/min").run()
    assert not at.exception
    assert id(at.session_state["aquatrace_controller"]) == ctrl_id
    assert len(at.session_state["aquatrace_controller"].telemetry_frames) == step_count_before
    assert len(at.session_state["aquatrace_controller"].get_operational_events()) == events_before


def test_stage3a_play_pause_reset_and_scenario_switch() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    assert not at.exception

    # Play triggers bounded stepping; Pause stops it cleanly
    at.button(key="btn_play").click().run()
    assert not at.exception
    ctrl = at.session_state["aquatrace_controller"]
    assert len(ctrl.telemetry_frames) >= 1

    at.button(key="btn_pause").click().run()
    assert not at.exception
    assert at.session_state["aquatrace_is_playing"] is False
    assert ctrl.is_paused is True

    # Scenario switch to S13 resets incompatible state
    at.selectbox(key="sidebar_scenario_select").set_value("S13").run()
    at.button(key="btn_load_scenario").click().run()
    assert not at.exception
    ctrl_s13 = at.session_state["aquatrace_controller"]
    assert ctrl_s13.scenario_id == "S13"
    assert len(ctrl_s13.telemetry_frames) == 0
    assert at.session_state["aquatrace_is_playing"] is False


# ---------------------------------------------------------------------------
# Stage 3B — 3D Geological & Hydraulic Digital Twin Tests
# ---------------------------------------------------------------------------

def test_stage3b_single_and_two_aquifer_3d_geometry_and_screens() -> None:
    for scen_id, expected_aq_count in [("S02", 1), ("S13", 2)]:
        cfg = load_scenario(scen_id)
        ctrl = DigitalTwinController(config=cfg, scenario_id=scen_id)
        ctrl.step_n(5)

        solved_aqs = ctrl.observable_context.aquifer.get_solved_aquifers()
        assert len(solved_aqs) == expected_aq_count

        aq_fields = {
            aq.aquifer_id: ctrl.get_3d_field(4, "operational", aquifer_id=aq.aquifer_id)
            for aq in solved_aqs
        }
        fig = build_aquifer_3d_figure(
            field=next(iter(aq_fields.values())),
            mode="operational",
            observable_context=ctrl.observable_context,
            aquifer_fields=aq_fields,
            latest_telemetry=ctrl.telemetry_frames[4],
            latest_residuals=ctrl.residual_frames[4],
            latest_detections=ctrl.detection_frames[4],
            reconstructed_wells=ctrl.reconstructed_well_history[4],
        )

        trace_names = [tr.name or "" for tr in fig.data]
        assert any("Ground Surface" in n for n in trace_names)
        for aq in solved_aqs:
            assert any(f"Potentiometric Surface — {aq.name}" in n for n in trace_names)
        for w in ctrl.observable_context.monitored_wells:
            assert any(f"Registered Well: {w.well_id}" in n for n in trace_names)
        for p in ctrl.observable_context.piezometers:
            assert any(f"Piezometer: {p.piezometer_id}" in n for n in trace_names)


def test_stage3b_unmonitored_well_not_applicable_and_missing_pz_unavailable() -> None:
    cfg = load_scenario("S13")
    ctrl = DigitalTwinController(config=cfg, scenario_id="S13")
    ctrl.step_n(3)

    # Confirm unmonitored well displays NOT_APPLICABLE
    unmonitored = [w for w in ctrl.observable_context.monitored_wells if not w.water_level_monitored]
    assert unmonitored

    # Inject an invalid piezometer measurement copy to verify UNAVAILABLE display
    tel = ctrl.telemetry_frames[2].model_copy(deep=True)
    first_pz = ctrl.observable_context.piezometers[0].piezometer_id
    orig_meas = tel.measurements[first_pz]
    tel.measurements[first_pz] = orig_meas.model_copy(
        update={
            "measured_head_m": None,
            "channel_validity": orig_meas.channel_validity.model_copy(update={"water_level": ChannelStatus.MISSING}),
            "quality_flags": [SensorQualityFlag.MISSING],
        }
    )

    solved_aqs = ctrl.observable_context.aquifer.get_solved_aquifers()
    aq_fields = {aq.aquifer_id: ctrl.get_3d_field(2, "operational", aquifer_id=aq.aquifer_id) for aq in solved_aqs}
    fig = build_aquifer_3d_figure(
        field=next(iter(aq_fields.values())),
        mode="operational",
        observable_context=ctrl.observable_context,
        aquifer_fields=aq_fields,
        latest_telemetry=tel,
        latest_residuals=ctrl.residual_frames[2],
        latest_detections=ctrl.detection_frames[2],
        reconstructed_wells=ctrl.reconstructed_well_history[2],
    )
    fig_json = fig.to_json()
    assert "NOT_APPLICABLE" in fig_json
    assert "UNAVAILABLE" in fig_json


def test_stage3b_operational_mode_ignores_truth_config_and_isolates_hidden_wells() -> None:
    cfg = load_scenario("S14")
    ctrl = DigitalTwinController(config=cfg, scenario_id="S14")
    ctrl.step_n(10)

    solved_aqs = ctrl.observable_context.aquifer.get_solved_aquifers()
    op_fields = {aq.aquifer_id: ctrl.get_3d_field(9, "operational", aquifer_id=aq.aquifer_id) for aq in solved_aqs}

    # Even if truth_config is accidentally passed in operational mode, it must be strictly ignored.
    op_fig_with_truth_arg = build_aquifer_3d_figure(
        field=next(iter(op_fields.values())),
        mode="operational",
        observable_context=ctrl.observable_context,
        truth_config=cfg,
        aquifer_fields=op_fields,
    )
    op_json_with_truth_arg = op_fig_with_truth_arg.to_json()
    for hw in (w for w in cfg.wells if w.role != "registered"):
        assert hw.well_id not in op_json_with_truth_arg
        assert "HIDDEN TRUTH ONLY" not in op_json_with_truth_arg

    op_fig = build_aquifer_3d_figure(
        field=next(iter(op_fields.values())),
        mode="operational",
        observable_context=ctrl.observable_context,
        truth_config=None,
        aquifer_fields=op_fields,
        latest_telemetry=ctrl.telemetry_frames[9],
        latest_residuals=ctrl.residual_frames[9],
        latest_detections=ctrl.detection_frames[9],
        reconstructed_wells=ctrl.reconstructed_well_history[9],
    )
    op_json = op_fig.to_json()
    for hw in (w for w in cfg.wells if w.role != "registered"):
        assert hw.well_id not in op_json
        assert "HIDDEN TRUTH ONLY" not in op_json

    truth_fields = {aq.aquifer_id: ctrl.get_3d_field(9, "simulation_truth", aquifer_id=aq.aquifer_id) for aq in solved_aqs}
    truth_fig = build_aquifer_3d_figure(
        field=next(iter(truth_fields.values())),
        mode="simulation_truth",
        observable_context=ctrl.observable_context,
        truth_config=cfg,
        aquifer_fields=truth_fields,
    )
    assert "[HIDDEN TRUTH ONLY]" in truth_fig.to_json()


def test_stage3b_static_geometry_cache_and_camera_uirevision() -> None:
    _STATIC_GEOMETRY_CACHE.clear()
    cfg = load_scenario("S13")
    ctrl = DigitalTwinController(config=cfg, scenario_id="S13")
    ctrl.step_n(4)
    solved_aqs = ctrl.observable_context.aquifer.get_solved_aquifers()

    fields_t1 = {aq.aquifer_id: ctrl.get_3d_field(1, "operational", aquifer_id=aq.aquifer_id) for aq in solved_aqs}
    fig_t1 = build_aquifer_3d_figure(
        field=next(iter(fields_t1.values())),
        mode="operational",
        observable_context=ctrl.observable_context,
        aquifer_fields=fields_t1,
        camera_preset="default",
        uirevision_key="S13:default:0",
    )
    cache_size_after_t1 = len(_STATIC_GEOMETRY_CACHE)
    assert cache_size_after_t1 == 1

    fields_t3 = {aq.aquifer_id: ctrl.get_3d_field(3, "operational", aquifer_id=aq.aquifer_id) for aq in solved_aqs}
    fig_t3 = build_aquifer_3d_figure(
        field=next(iter(fields_t3.values())),
        mode="operational",
        observable_context=ctrl.observable_context,
        aquifer_fields=fields_t3,
        camera_preset="default",
        uirevision_key="S13:default:0",
    )
    # Static geometry cache should hit without adding a new entry
    assert len(_STATIC_GEOMETRY_CACHE) == cache_size_after_t1
    assert fig_t1.layout.uirevision == fig_t3.layout.uirevision == "S13:default:0"


# ---------------------------------------------------------------------------
# Stage 3B.1 — Volumetric Mesh3d, Schematic Wells, Labels & View Modes
# ---------------------------------------------------------------------------

def test_stage3b1_volumetric_mesh3d_blocks_view_modes_and_labels() -> None:
    cfg = load_scenario("S14")
    ctrl = DigitalTwinController(config=cfg, scenario_id="S14")
    ctrl.step_n(20)
    solved_aqs = ctrl.observable_context.aquifer.get_solved_aquifers()
    op_fields = {aq.aquifer_id: ctrl.get_3d_field(19, "operational", aquifer_id=aq.aquifer_id) for aq in solved_aqs}

    fig_cut = build_aquifer_3d_figure(
        field=next(iter(op_fields.values())),
        mode="operational",
        observable_context=ctrl.observable_context,
        aquifer_fields=op_fields,
        view_style="cutaway",
        hydraulic_metric="head",
        latest_telemetry=ctrl.telemetry_frames[19],
        latest_residuals=ctrl.residual_frames[19],
        latest_detections=ctrl.detection_frames[19],
        reconstructed_wells=ctrl.reconstructed_well_history[19],
    )
    mesh_traces_cut = [tr for tr in fig_cut.data if tr.type == "mesh3d"]
    # Volumetric strata + aquifers + well casings/screens/wellheads + pz casings/screens
    assert len(mesh_traces_cut) >= 12
    assert any(tr.name == "Geological Layer Labels" for tr in fig_cut.data)
    cut_json = fig_cut.to_json()
    assert "Upper Confined Sand Aquifer" in cut_json
    assert "Main Deep Confined Aquifer" in cut_json
    assert "Middle Impermeable Shale Aquitard" in cut_json
    assert "PZ-1" in cut_json and "PZ-2" in cut_json and "PZ-3" in cut_json
    assert "schematic for 3D visibility" in cut_json
    assert "Uncertainty:" in cut_json
    for hw in (w for w in cfg.wells if w.role != "registered"):
        assert hw.well_id not in cut_json

    # Hydraulic view hides volumetric overburden/aquitard meshes & supports drawdown metric
    fig_hyd = build_aquifer_3d_figure(
        field=next(iter(op_fields.values())),
        mode="operational",
        observable_context=ctrl.observable_context,
        aquifer_fields=op_fields,
        view_style="hydraulic",
        hydraulic_metric="drawdown",
        latest_telemetry=ctrl.telemetry_frames[19],
        latest_residuals=ctrl.residual_frames[19],
        latest_detections=ctrl.detection_frames[19],
    )
    hyd_json = fig_hyd.to_json()
    assert "Expected Drawdown s:" in hyd_json
    for hw in (w for w in cfg.wells if w.role != "registered"):
        assert hw.well_id not in hyd_json

