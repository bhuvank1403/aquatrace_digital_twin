"""Stage 3D.1 — Global UI/UX Design System, 5-Section Navigation & Stale Schedule Regression Tests."""

from __future__ import annotations

from pathlib import Path
import tomllib

from streamlit.testing.v1 import AppTest

from aquatrace.scenarios.loader import load_scenario
from aquatrace.ui.components import status_pill_html
from aquatrace.ui.plot_3d import build_aquifer_3d_figure
from aquatrace.ui.state import DigitalTwinController
from aquatrace.ui.theme import THEME_TOKENS, get_plotly_theme_layout

APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")
THEME_TOML = Path(__file__).resolve().parents[1] / ".streamlit" / "config.toml"


def test_stage3d1_theme_config_and_tokens() -> None:
    assert THEME_TOML.exists()
    parsed = tomllib.loads(THEME_TOML.read_text(encoding="utf-8"))
    theme = parsed["theme"]
    assert theme["backgroundColor"] == "#0B1220"
    assert theme["secondaryBackgroundColor"] == "#142033"
    assert theme["primaryColor"] == "#22D3EE"
    assert theme["textColor"] == "#E2E8F0"

    assert THEME_TOKENS["colors"]["bg"] == "#0B1220"
    assert THEME_TOKENS["colors"]["panel"] == "#142033"
    assert THEME_TOKENS["colors"]["border"] == "#26364B"
    assert THEME_TOKENS["colors"]["accent"] == "#22D3EE"

    pill_html = status_pill_html("CONFIRMED PUMPING", tone="normal", symbol="●")
    assert "●" in pill_html
    assert "CONFIRMED PUMPING" in pill_html
    assert "aq-pill-normal" in pill_html


def test_stage3d1_3d_figure_matches_global_plotly_theme() -> None:
    cfg = load_scenario("S13")
    ctrl = DigitalTwinController(config=cfg, scenario_id="S13")
    ctrl.step_n(3)
    solved_aqs = ctrl.observable_context.aquifer.get_solved_aquifers()
    op_fields = {aq.aquifer_id: ctrl.get_3d_field(2, "operational", aquifer_id=aq.aquifer_id) for aq in solved_aqs}
    fig = build_aquifer_3d_figure(
        field=next(iter(op_fields.values())),
        mode="operational",
        observable_context=ctrl.observable_context,
        aquifer_fields=op_fields,
    )
    pt = get_plotly_theme_layout()
    assert fig.layout.paper_bgcolor == pt["paper_bgcolor"]
    assert fig.layout.scene.bgcolor == "#0B1220"


def test_stage3d1_s14_sandbox_command_updates_schedule_and_effective_state_immediately() -> None:
    """Regression test for Section 10: clicking Activate Hidden Extraction must immediately
    refresh the UI state, remove future t=0.6 preset event when override=True, and show ACTIVE before first step.
    """
    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    assert not at.exception

    at.selectbox(key="sidebar_scenario_select").set_value("S14").run()
    at.button(key="btn_load_scenario").click().run()
    assert not at.exception
    ctrl: DigitalTwinController = at.session_state["aquatrace_controller"]
    assert ctrl.scenario_id == "S14"

    # Before command: STOPPED and t=0.6 preset schedule
    hs_before = ctrl.get_sandbox_hidden_well_states()[0]
    assert hs_before["is_active_effective"] is False
    assert [ev.time_days for ev in hs_before["runtime_schedule"]] == [0.6]

    # Navigate to Simulation Sandbox and activate Hidden Extraction at 220 m3/d
    at.radio(key="aquatrace_primary_nav").set_value("Simulation Sandbox").run()
    at.number_input(key="sandbox_rate_S14_borewell_c").set_value(220.0).run()
    at.button(key="btn_sandbox_start_S14_borewell_c").click().run()
    assert not at.exception

    # Immediately after click (before stepping): runtime schedule replaced t=0.6 with t=0.0, state ACTIVE
    hs_after = ctrl.get_sandbox_hidden_well_states()[0]
    assert hs_after["is_active_effective"] is True
    assert hs_after["effective_rate_m3_per_day"] == 220.0
    assert [(ev.time_days, ev.rate_m3_per_day) for ev in hs_after["runtime_schedule"]] == [(0.0, 220.0)]

    # Rendered UI must also show ACTIVE (220.0 m3/d) and confirmation message (no stale STOPPED)
    md_text = "\n".join(m.value for m in at.markdown)
    assert "ACTIVE (220.0 m3/d)" in md_text
    assert any("Hidden source `borewell_c` scheduled ON at 220.0 m3/d" in s.value for s in at.success)

    # First emitted simulation step reflects 220.0 m3/d in Layer A truth
    [b for b in at.button if b.label == "Step (+1)"][0].click().run()
    assert not at.exception
    hs_step1 = ctrl.get_sandbox_hidden_well_states()[0]
    assert hs_step1["latest_gt_rate_m3_per_day"] == 220.0


def test_stage3d1_registered_pump_command_refreshes_pending_pill_immediately() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    assert not at.exception

    at.selectbox(key="sidebar_scenario_select").set_value("S13").run()
    at.button(key="btn_load_scenario").click().run()
    assert not at.exception

    at.radio(key="aquatrace_primary_nav").set_value("Operations").run()
    at.number_input(key="pump_rate_S13_borewell_a").set_value(205.0).run()
    at.button(key="btn_apply_pump_S13_borewell_a").click().run()
    assert not at.exception

    md_text = "\n".join(m.value for m in at.markdown)
    assert "PENDING COMMAND" in md_text
    assert any("Command accepted for `borewell_a`" in s.value for s in at.success)
