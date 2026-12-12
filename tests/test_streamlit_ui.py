"""Streamlit AppTest verification: rerun safety, stepping, reset, scenario switch, and isolation."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from aquatrace.ui.state import DigitalTwinController

APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")


def test_streamlit_app_launches_and_passive_reruns_never_advance_time() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    assert not at.exception
    assert len(at.title) == 1 and "AquaTrace Digital Twin" in at.title[0].value

    ctrl: DigitalTwinController = at.session_state["aquatrace_controller"]
    assert ctrl.scenario_id == "S02"
    assert ctrl.session.clock.current_step_index == -1
    assert len(ctrl.telemetry_frames) == 0

    # Navigate to Digital Twin view, then passive rerun must NOT advance simulation time
    at.radio(key="aquatrace_primary_nav").set_value("Digital Twin").run()
    at.checkbox(key="viz_layers").set_value(False).run()
    assert not at.exception
    assert ctrl.session.clock.current_step_index == -1
    assert len(ctrl.telemetry_frames) == 0


def test_streamlit_step_run_reset_and_scenario_switching() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    assert not at.exception

    # Click Run +10 button
    run10_btn = [b for b in at.button if b.label == "Run +10"][0]
    run10_btn.click().run()
    assert not at.exception
    ctrl: DigitalTwinController = at.session_state["aquatrace_controller"]
    assert len(ctrl.telemetry_frames) == 10
    first_snapshot = ctrl.telemetry_frames[5].model_dump()

    # Passive rerun after Run +10 must leave step count unchanged at 10
    at.radio(key="sidebar_flow_unit").set_value("L/min").run()
    assert len(ctrl.telemetry_frames) == 10

    # Reset button restores 0 frames deterministically
    reset_btn = [b for b in at.button if b.label == "Reset"][0]
    reset_btn.click().run()
    assert not at.exception
    assert len(ctrl.telemetry_frames) == 0
    assert ctrl.session.clock.current_step_index == -1

    # Replay +10 matches prior deterministic telemetry identically
    [b for b in at.button if b.label == "Run +10"][0].click().run()
    assert len(ctrl.telemetry_frames) == 10
    assert ctrl.telemetry_frames[5].model_dump() == first_snapshot

    # Switch scenario to S06 and load cleanly
    at.selectbox(key="sidebar_scenario_select").set_value("S06").run()
    [b for b in at.button if b.key == "btn_load_scenario"][0].click().run()
    assert not at.exception
    ctrl2: DigitalTwinController = at.session_state["aquatrace_controller"]
    assert ctrl2.scenario_id == "S06"
    # Operational context hides unmonitored well_b
    assert [w.well_id for w in ctrl2.observable_context.monitored_wells] == ["well_a"]


def test_recovery_ui_renders_safely_when_forecast_available_with_none_percentage() -> None:
    """Fix 2: Reproduce Stage 3 TypeError crash when forecast_available=True and recovery_percentage=None."""
    from aquatrace.schemas.detection import RecoveryAssessment, RecoveryPhase

    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    assert not at.exception

    [b for b in at.button if b.label == "Run +10"][0].click().run()
    assert not at.exception
    ctrl: DigitalTwinController = at.session_state["aquatrace_controller"]
    pt_id = ctrl.selected_point_id

    ctrl.recovery_frames[-1][pt_id] = RecoveryAssessment(
        timestamp_days=ctrl.telemetry_frames[-1].timestamp_days,
        point_id=pt_id,
        phase=RecoveryPhase.ACTIVE_RECOVERY,
        forecast_available=True,
        recovery_percentage=None,
        time_to_50pct_days=0.25,
        time_to_80pct_days=0.60,
        time_to_90pct_days=None,
    )

    # Navigate to Monitoring & Intelligence -> Hydraulic Fingerprints with injected RecoveryAssessment
    at.radio(key="aquatrace_primary_nav").set_value("Monitoring & Intelligence").run()
    at.radio(key="aquatrace_monitoring_nav").set_value("Hydraulic Fingerprints").run()
    assert not at.exception
    captions = [c.value for c in at.caption]
    assert any("Unavailable (cessation reference absent/negligible)" in cap for cap in captions)
    assert any("ML Detector Status:" in cap for cap in captions)


def test_streamlit_coarse_timestep_config_and_deferred_ml_render() -> None:
    """Fix 3: Coarse timestep / ultra-short simulation runs smoothly in Streamlit UI without crashing."""
    from aquatrace.scenarios.loader import load_scenario

    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    assert not at.exception
    ctrl: DigitalTwinController = at.session_state["aquatrace_controller"]
    cfg_short = load_scenario("S02").model_copy(deep=True, update={"duration_days": 0.10, "timestep_days": 0.05})
    ctrl.load_new_config(cfg_short, fit_ml=False)
    ctrl.run_complete()

    at.radio(key="aquatrace_primary_nav").set_value("Monitoring & Intelligence").run()
    at.radio(key="aquatrace_monitoring_nav").set_value("Hydraulic Fingerprints").run()
    assert not at.exception
    assert ctrl.ml_status.startswith("DEFERRED_INSUFFICIENT_SAMPLES")
    captions = [c.value for c in at.caption]
    assert any("DEFERRED_INSUFFICIENT_SAMPLES" in cap for cap in captions)
