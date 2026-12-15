"""Tests for the presentation-first Groundwater Monitoring Environment UI & physics-tied 3D flow."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from streamlit.testing.v1 import AppTest

from aquatrace.scenarios.loader import load_scenario
from aquatrace.ui.controls import WORKSPACE_PAGES
from aquatrace.ui.plot_3d import build_aquifer_3d_figure
from aquatrace.ui.state import DigitalTwinController

_APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")


def test_presentation_home_layout_controls_and_layer_a_isolation():
    at = AppTest.from_file(_APP_PATH, default_timeout=30.0)
    at.run()
    assert not at.exception

    # Default landing workspace is Groundwater Monitoring Environment (Overview)
    assert at.session_state["aquatrace_active_page"] == "Overview"
    assert any("Groundwater Monitoring Environment" in m.value for m in at.markdown)
    assert any("Groundwater Overview" in m.value for m in at.markdown)

    # Load S14 (two-aquifer site with hidden borewell_c)
    at.sidebar.selectbox(key="sidebar_scenario_select").set_value("S14").run()
    at.sidebar.button(key="btn_load_scenario").click().run()
    assert not at.exception

    # Main-screen pump selector excludes hidden wells (Layer A isolation)
    well_sel = at.selectbox(key="ov_selected_well_S14")
    assert len(well_sel.options) == 3
    joined_opts = " ".join(well_sel.options)
    assert "borewell_a" in joined_opts and "borewell_b" in joined_opts and "borewell_d" in joined_opts
    assert "borewell_c" not in joined_opts

    # Live pump ON/OFF command directly from the unified home panel updates operational queue & steps cleanly
    well_sel.select("borewell_a").run()
    at.number_input(key="pump_rate_ov_S14_borewell_a").set_value(260.0).run()
    at.button(key="btn_ov_pump_on_S14_borewell_a").click().run()
    ctrl: DigitalTwinController = at.session_state["aquatrace_controller"]
    ps_a = next(p for p in ctrl.get_registered_pump_states() if p["well_id"] == "borewell_a")
    assert ps_a["is_on"] is True
    assert float(ps_a["target_rate_m3_per_day"]) == 260.0

    # Advance a few steps so active drawdown & live monitoring trend populate
    at.sidebar.button(key="btn_run_10").click().run()
    assert not at.exception
    assert any("Water Level (Sim.)" in m.value for m in at.markdown)
    assert any("Status / Recovery" in m.value for m in at.markdown)

    # Turn OFF directly from the unified home panel
    at.button(key="btn_ov_pump_off_S14_borewell_a").click().run()
    ps_a_off = next(p for p in ctrl.get_registered_pump_states() if p["well_id"] == "borewell_a")
    assert ps_a_off["is_on"] is False


def test_simplified_navigation_advanced_analysis_and_presentation_mode():
    at = AppTest.from_file(_APP_PATH, default_timeout=30.0)
    at.run()
    assert not at.exception

    # All 9 destinations remain reachable in standard mode (Advanced Analysis + top 3 primary)
    btn_keys = {b.key for b in at.sidebar.button}
    for page in WORKSPACE_PAGES:
        assert f"nav_btn_{page}" in btn_keys

    # Top primary items show presentation-friendly label for Overview
    btn_map = {b.key: b.label for b in at.sidebar.button if b.key}
    assert btn_map["nav_btn_Overview"] == "Groundwater Environment"
    assert btn_map["nav_btn_Monitoring"] == "Monitoring"
    assert btn_map["nav_btn_Reports"] == "Reports"

    # Toggle Presentation Mode ON via main screen button
    at.button(key="btn_overview_presentation").click().run()
    assert not at.exception
    assert bool(at.session_state["aquatrace_presentation_mode"]) is True

    # Advanced analysis buttons are hidden from sidebar clutter in Presentation Mode
    pres_btn_keys = {b.key for b in at.sidebar.button if b.key}
    assert "nav_btn_Overview" in pres_btn_keys
    assert "nav_btn_Monitoring" in pres_btn_keys
    assert "nav_btn_Reports" in pres_btn_keys
    assert "nav_btn_Sandbox" not in pres_btn_keys
    assert "nav_btn_Fingerprints" not in pres_btn_keys
    assert "btn_run_50" not in pres_btn_keys

    # Toggling back to Overview from Monitoring preserves active simulation state
    at.sidebar.button(key="nav_btn_Monitoring").click().run()
    assert at.session_state["aquatrace_active_page"] == "Monitoring"
    at.sidebar.button(key="nav_btn_Overview").click().run()
    assert at.session_state["aquatrace_active_page"] == "Overview"

    # Exit Presentation Mode restores Advanced Analysis routes cleanly
    at.button(key="btn_overview_presentation").click().run()
    assert bool(at.session_state["aquatrace_presentation_mode"]) is False
    restored_keys = {b.key for b in at.sidebar.button if b.key}
    assert "nav_btn_Sandbox" in restored_keys
    assert "nav_btn_Digital Twin" in restored_keys


def test_3d_groundwater_flow_vectors_and_selected_well_highlight():
    cfg = load_scenario("S02")
    ctrl = DigitalTwinController(cfg, scenario_id="S02")

    # Step 0 / baseline at t = 0: zero hydraulic gradient -> zero active flow cones/parcels
    f0 = ctrl.get_3d_field(0, "operational")
    fig_rest = build_aquifer_3d_figure(
        field=f0,
        mode="operational",
        observable_context=ctrl.observable_context,
        show_darcy_flux=True,
        highlight_well_id="well_a",
        flow_step_phase=0,
        simplify_legend=True,
    )
    trace_names_rest = [str(getattr(tr, "name", "") or "") for tr in fig_rest.data]
    assert any(n.startswith("Selected Borewell:") for n in trace_names_rest)
    assert not any(tr.type == "cone" for tr in fig_rest.data)

    # Run through active pumping period (S02 pumps after t=0.25d)
    ctrl.run_complete()
    # Find a pumping step with maximum non-zero gradient
    active_step = next(
        i for i, tf in enumerate(ctrl.telemetry_frames)
        if tf.timestamp_days > 0.5 and tf.timestamp_days < 1.2
    )
    f_pump = ctrl.get_3d_field(active_step, "operational")
    fig_a = build_aquifer_3d_figure(
        field=f_pump,
        mode="operational",
        observable_context=ctrl.observable_context,
        show_darcy_flux=True,
        highlight_well_id="well_a",
        flow_step_phase=0,
        simplify_legend=True,
    )
    fig_b = build_aquifer_3d_figure(
        field=f_pump,
        mode="operational",
        observable_context=ctrl.observable_context,
        show_darcy_flux=True,
        highlight_well_id="well_a",
        flow_step_phase=2,
        simplify_legend=True,
    )

    cones_a = [tr for tr in fig_a.data if tr.type == "cone"]
    assert len(cones_a) >= 1
    parcels_a = next(tr for tr in fig_a.data if str(getattr(tr, "name", "")).startswith("Flow Parcels"))
    parcels_b = next(tr for tr in fig_b.data if str(getattr(tr, "name", "")).startswith("Flow Parcels"))
    # Parcel positions advance deterministically with flow_step_phase along real Darcy vectors
    assert not np.allclose(np.asarray(parcels_a.x, dtype=float), np.asarray(parcels_b.x, dtype=float))
