"""Reference-driven UI structure restoration & 9-destination workspace tests."""

from __future__ import annotations

from pathlib import Path
import unittest.mock as mock

from streamlit.testing.v1 import AppTest

import aquatrace.ui.panels as panels
from aquatrace.ui.controls import WORKSPACE_PAGES
from aquatrace.ui.state import DigitalTwinController

APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")


def test_shell_header_and_nine_workspace_navigation() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    assert not at.exception

    sidebar_md = "\n".join(m.value for m in at.sidebar.markdown)
    main_md = "\n".join(m.value for m in at.markdown)
    assert "AQUATRACE" in sidebar_md
    assert "WORKSPACE" in sidebar_md
    assert "SIMULATION" in main_md
    assert not any(r.key in ("aquatrace_primary_nav", "aquatrace_monitoring_nav") for r in at.radio)

    expected = (
        "Overview",
        "Digital Twin",
        "Operations",
        "Monitoring",
        "Fingerprints",
        "Events",
        "Recovery",
        "Reports",
        "Sandbox",
    )
    assert WORKSPACE_PAGES == expected
    btn_keys = {b.key for b in at.sidebar.button}
    for page in expected:
        assert f"nav_btn_{page}" in btn_keys

    # Cycle cleanly through all 9 destinations without advancing clock
    ctrl: DigitalTwinController = at.session_state["aquatrace_controller"]
    for page in expected:
        at.sidebar.button(key=f"nav_btn_{page}").click().run()
        assert not at.exception
        assert at.session_state["aquatrace_active_page"] == page
        assert len(ctrl.telemetry_frames) == 0


def test_overview_dynamic_kpis_and_operational_3d_centerpiece() -> None:
    captured_figs = []
    orig_build_3d = panels.build_aquifer_3d_figure

    def capture_3d(*args, **kwargs):
        fig = orig_build_3d(*args, **kwargs)
        captured_figs.append((kwargs.get("mode"), kwargs.get("truth_config"), fig))
        return fig

    with mock.patch.object(panels, "build_aquifer_3d_figure", capture_3d):
        at = AppTest.from_file(APP_PATH, default_timeout=60).run()
        assert not at.exception

        # Default S02: 1 aquifer, 1 registered well, 1 piezometer
        md_s02 = "\n".join(m.value for m in at.markdown)
        assert "Groundwater Overview" in md_s02
        assert "Single-aquifer monitoring environment" in md_s02
        assert '<div class="aq-overview-kpi-value">1</div>' in md_s02

        # S04 two-well interference: 1 aquifer, 2 registered wells, 1 piezometer
        at.sidebar.selectbox(key="sidebar_scenario_select").set_value("S04").run()
        at.sidebar.button(key="btn_load_scenario").click().run()
        md_s04 = "\n".join(m.value for m in at.markdown)
        assert "Single-aquifer monitoring environment" in md_s04
        assert '<div class="aq-overview-kpi-value">2</div>' in md_s04

        # S13 two-aquifer baseline: 2 aquifers, 3 registered wells, 3 piezometers
        at.sidebar.selectbox(key="sidebar_scenario_select").set_value("S13").run()
        at.sidebar.button(key="btn_load_scenario").click().run()
        md_s13 = "\n".join(m.value for m in at.markdown)
        assert "Two-aquifer monitoring environment" in md_s13
        assert '<div class="aq-overview-kpi-label">Aquifers</div><div class="aq-overview-kpi-value">2</div>' in md_s13
        assert '<div class="aq-overview-kpi-label">Registered wells</div><div class="aq-overview-kpi-value">3</div>' in md_s13
        assert '<div class="aq-overview-kpi-label">Piezometers</div><div class="aq-overview-kpi-value">3</div>' in md_s13

        # S14 hidden extraction: Overview KPIs exclude hidden borewell_c (still 2, 3, 3) & Overview 3D stays operational
        captured_figs.clear()
        at.sidebar.selectbox(key="sidebar_scenario_select").set_value("S14").run()
        at.sidebar.button(key="btn_load_scenario").click().run()
        at.sidebar.button(key="btn_run_10").click().run()
        assert not at.exception
        assert captured_figs
        mode, truth_cfg, fig = captured_figs[-1]
        assert mode == "operational"
        assert truth_cfg is None
        fig_json = fig.to_json()
        assert "borewell_c" not in fig_json
        assert "HIDDEN" not in fig_json

    # Expand icon routes from Overview to Digital Twin cleanly
    at.button(key="btn_overview_open_3d").click().run()
    assert not at.exception
    assert at.session_state["aquatrace_active_page"] == "Digital Twin"
