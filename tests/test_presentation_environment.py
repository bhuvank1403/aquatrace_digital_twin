"""Tests for the simplified permanent two-aquifer Groundwater Monitoring Environment."""

from __future__ import annotations

from pathlib import Path
import unittest.mock as mock

import numpy as np
from streamlit.testing.v1 import AppTest

import aquatrace.ui.panels as panels
from aquatrace.scenarios.loader import list_scenarios, load_scenario
from aquatrace.ui.plot_3d import build_aquifer_3d_figure
from aquatrace.ui.state import DigitalTwinController

_APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")


def test_simplified_navigation_three_destinations_only_and_presets_preserved():
    at = AppTest.from_file(_APP_PATH, default_timeout=30.0).run()
    assert not at.exception

    # Sidebar exposes ONLY Groundwater Environment, Monitoring, Reports
    nav_btns = {b.key: b.label for b in at.sidebar.button if b.key and b.key.startswith("nav_btn_")}
    assert nav_btns == {
        "nav_btn_Overview": "Groundwater Environment",
        "nav_btn_Monitoring": "Monitoring",
        "nav_btn_Reports": "Reports",
    }
    for removed in ("Fingerprints", "Events", "Recovery", "Sandbox", "Digital Twin", "Operations"):
        assert f"nav_btn_{removed}" not in nav_btns

    # Large scenario selector (S01-S13) is NOT shown on main dashboard/sidebar
    assert not any(sb.key == "sidebar_scenario_select" for sb in at.sidebar.selectbox)
    assert not any(b.key == "btn_load_scenario" for b in at.sidebar.button)

    # All S01-S14 scenario presets remain intact internally for testing and advanced use
    assert len(list_scenarios()) >= 14
    assert load_scenario("S02").scenario_id == "S02"
    assert load_scenario("S14").scenario_id == "S14"

    # Navigation between remaining 3 pages preserves state without advancing time
    ctrl: DigitalTwinController = at.session_state["aquatrace_controller"]
    for key in ("nav_btn_Monitoring", "nav_btn_Reports", "nav_btn_Overview"):
        at.sidebar.button(key=key).click().run()
        assert not at.exception
        assert len(ctrl.telemetry_frames) == 0


def test_permanent_two_aquifer_pump_abc_on_off_monitoring_and_recovery():
    captured_figs = []
    orig_3d = panels.build_aquifer_3d_figure

    def spy_3d(*args, **kwargs):
        fig = orig_3d(*args, **kwargs)
        captured_figs.append((kwargs.get("mode"), kwargs.get("truth_config"), kwargs.get("highlight_well_id"), fig))
        return fig

    with mock.patch.object(panels, "build_aquifer_3d_figure", spy_3d):
        at = AppTest.from_file(_APP_PATH, default_timeout=45.0).run()
        assert not at.exception

        ctrl: DigitalTwinController = at.session_state["aquatrace_controller"]
        assert ctrl.scenario_id == "S13"
        assert len(ctrl.observable_context.aquifer.get_solved_aquifers()) == 2
        assert len(ctrl.observable_context.piezometers) == 3
        assert at.session_state["aquatrace_active_page"] == "Overview"

        # Pump Controls shows Pump A, Pump B, Pump C (strictly registered wells — never hidden borewell_c)
        pump_btns = [b for b in at.button if b.key and b.key.startswith("btn_select_pump_")]
        assert len(pump_btns) == 3
        assert all("borewell_c" not in str(b.key) for b in pump_btns)
        assert "Pump A" in pump_btns[0].label
        assert "Pump B" in pump_btns[1].label
        assert "Pump C" in pump_btns[2].label

        # Top operational 3D model omits hidden truth & shows both aquifers + borewells
        mode, truth_cfg, highlight_id, fig0 = captured_figs[-1]
        assert mode == "operational"
        assert truth_cfg is None
        assert highlight_id == "borewell_a"
        fig_json = fig0.to_json()
        assert "borewell_c" not in fig_json
        assert "Shallow Aquifer" in fig_json and "Deep Aquifer" in fig_json

        # Select Pump C (shallow borewell_d) -> highlights in 3D, Turn ON -> step -> active pumping
        at.button(key="btn_select_pump_S13_borewell_d").click().run()
        assert captured_figs[-1][2] == "borewell_d"
        at.number_input(key="pump_rate_ov_S13_borewell_d").set_value(160.0).run()
        at.button(key="btn_ov_pump_on_S13_borewell_d").click().run()
        ps_d = next(p for p in ctrl.get_registered_pump_states() if p["well_id"] == "borewell_d")
        assert ps_d["is_on"] is True

        # Step simulation forward so Pump C active flow & PZ-2 response appear in Live Monitoring
        for _ in range(5):
            at.sidebar.button(key="btn_step_once").click().run()
        assert not at.exception
        assert len(ctrl.telemetry_frames) == 5

        md_live = "\n".join(m.value for m in at.markdown)
        assert "Live Monitoring" in md_live
        assert "Groundwater Depletion" in md_live
        assert "Recovery Status" in md_live
        assert "PZ-1" in md_live and "PZ-2" in md_live and "PZ-3" in md_live

        # Turn Pump C OFF and step forward to verify shutdown & recovery state transition
        at.button(key="btn_ov_pump_off_S13_borewell_d").click().run()
        ps_d_off = next(p for p in ctrl.get_registered_pump_states() if p["well_id"] == "borewell_d")
        assert ps_d_off["is_on"] is False
        for _ in range(3):
            at.sidebar.button(key="btn_step_once").click().run()
        assert not at.exception


def test_3d_groundwater_flow_vectors_and_selected_well_highlight():
    cfg = load_scenario("S13")
    ctrl = DigitalTwinController(cfg, scenario_id="S13")

    # Step 0 / baseline at t = 0: zero hydraulic gradient -> zero active flow cones/parcels
    aqs = ctrl.observable_context.aquifer.get_solved_aquifers()
    f0 = {a.aquifer_id: ctrl.get_3d_field(0, "operational", aquifer_id=a.aquifer_id) for a in aqs}
    fig_rest = build_aquifer_3d_figure(
        field=next(iter(f0.values())),
        aquifer_fields=f0,
        mode="operational",
        observable_context=ctrl.observable_context,
        show_darcy_flux=True,
        highlight_well_id="borewell_a",
        flow_step_phase=0,
        simplify_legend=True,
    )
    trace_names_rest = [str(getattr(tr, "name", "") or "") for tr in fig_rest.data]
    assert any(n.startswith("Selected Borewell:") for n in trace_names_rest)
    assert not any(tr.type == "cone" for tr in fig_rest.data)

    # Run through active pumping period (S13 pumps after t=0.1d)
    ctrl.run_complete()
    active_step = next(
        i for i, tf in enumerate(ctrl.telemetry_frames)
        if 0.45 < tf.timestamp_days < 1.0
    )
    f_pump = {a.aquifer_id: ctrl.get_3d_field(active_step, "operational", aquifer_id=a.aquifer_id) for a in aqs}
    fig_a = build_aquifer_3d_figure(
        field=next(iter(f_pump.values())),
        aquifer_fields=f_pump,
        mode="operational",
        observable_context=ctrl.observable_context,
        show_darcy_flux=True,
        highlight_well_id="borewell_a",
        flow_step_phase=0,
        simplify_legend=True,
    )
    fig_b = build_aquifer_3d_figure(
        field=next(iter(f_pump.values())),
        aquifer_fields=f_pump,
        mode="operational",
        observable_context=ctrl.observable_context,
        show_darcy_flux=True,
        highlight_well_id="borewell_a",
        flow_step_phase=2,
        simplify_legend=True,
    )

    cones_a = [tr for tr in fig_a.data if tr.type == "cone"]
    assert len(cones_a) >= 2  # Both shallow & deep aquifers show flow cones when pumping
    parcels_a = next(tr for tr in fig_a.data if str(getattr(tr, "name", "")).startswith("Flow Parcels"))
    parcels_b = next(tr for tr in fig_b.data if str(getattr(tr, "name", "")).startswith("Flow Parcels"))
    assert not np.allclose(np.asarray(parcels_a.x, dtype=float), np.asarray(parcels_b.x, dtype=float))
