"""Stage 6 — End-to-End Functional Audit & Shared-State Integration Tests (Tests A–F)."""

from __future__ import annotations

import math
from pathlib import Path

from streamlit.testing.v1 import AppTest

from aquatrace.schemas.detection import SegmentedEventState
from aquatrace.ui.controls import WORKSPACE_PAGES
from aquatrace.ui.state import DigitalTwinController

APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")


def test_stage6_a_s13_end_to_end_normal_pumping_and_recovery() -> None:
    """Test A: S13 load -> verify 2 aquifers/3 wells/3 PZs -> Play/Run -> shutdown recovery -> operational Reports."""
    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    assert not at.exception

    at.sidebar.selectbox(key="sidebar_scenario_select").set_value("S13").run()
    at.sidebar.button(key="btn_load_scenario").click().run()
    assert not at.exception

    ctrl: DigitalTwinController = at.session_state["aquatrace_controller"]
    assert ctrl.scenario_id == "S13"
    assert len(ctrl.observable_context.aquifer.get_solved_aquifers()) == 2
    assert len(ctrl.observable_context.monitored_wells) == 3
    assert len(ctrl.observable_context.piezometers) == 3

    md_init = "\n".join(m.value for m in at.markdown)
    assert "Two-aquifer monitoring environment" in md_init
    assert "INITIALIZED (IDLE)" in md_init
    assert '<div class="aq-overview-kpi-label">Aquifers</div><div class="aq-overview-kpi-value">2</div>' in md_init
    assert '<div class="aq-overview-kpi-label">Registered wells</div><div class="aq-overview-kpi-value">3</div>' in md_init
    assert '<div class="aq-overview-kpi-label">Piezometers</div><div class="aq-overview-kpi-value">3</div>' in md_init

    # Start via Play then run to completion (registered shutdown at t=1.2 -> recovery to t=2.0)
    at.sidebar.button(key="btn_play").click().run()
    assert not at.exception
    assert len(ctrl.telemetry_frames) > 0
    at.sidebar.button(key="btn_run_all").click().run()
    assert not at.exception
    assert len(ctrl.telemetry_frames) == 577
    assert math.isclose(ctrl.session.clock.current_time_days, 2.0, abs_tol=1e-6)
    assert "COMPLETED" in "\n".join(m.value for m in at.markdown)

    # Check Fingerprints -> Events -> Recovery -> Reports reflect S13 normal behavior
    at.sidebar.button(key="nav_btn_Fingerprints").click().run()
    assert not at.exception
    assert "CONSISTENT_WITH_REGISTERED" in "\n".join(m.value for m in at.markdown)

    at.sidebar.button(key="nav_btn_Events").click().run()
    assert not at.exception
    deep_evs = ctrl.get_operational_events("aq_deep_confined")
    assert any(e.event_state == SegmentedEventState.RECOVERY for e in deep_evs)
    assert all(e.event_state != SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION for e in deep_evs)

    at.sidebar.button(key="nav_btn_Recovery").click().run()
    assert not at.exception
    rec_md = "\n".join(m.value for m in at.markdown)
    assert "ACTIVE_RECOVERY" in rec_md
    assert "UNRESOLVED_AT_SIMULATION_END" in rec_md
    assert "Recovery Duration" in rec_md
    assert "Signed Residual Head" in rec_md

    at.sidebar.button(key="nav_btn_Reports").click().run()
    assert not at.exception
    assert "FINALIZED AT SIMULATION END" in "\n".join(m.value for m in at.markdown)


def test_stage6_b_s14_anomalous_extraction_and_truth_isolation() -> None:
    """Test B: S14 full run -> Monitoring anomaly -> Fingerprints coherence -> Events -> leak-free Reports."""
    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    at.sidebar.selectbox(key="sidebar_scenario_select").set_value("S14").run()
    at.sidebar.button(key="btn_load_scenario").click().run()
    at.sidebar.button(key="btn_run_all").click().run()
    assert not at.exception

    ctrl: DigitalTwinController = at.session_state["aquatrace_controller"]
    assert "borewell_c" not in "\n".join(m.value for m in at.markdown)

    at.sidebar.button(key="nav_btn_Monitoring").click().run()
    assert not at.exception
    assert "DISCREPANCY DETECTED" in "\n".join(m.value for m in at.markdown)

    at.sidebar.button(key="nav_btn_Fingerprints").click().run()
    assert not at.exception
    assert "COHERENT_MULTI_PZ_EXCESS" in "\n".join(m.value for m in at.markdown)

    at.sidebar.button(key="nav_btn_Events").click().run()
    assert not at.exception
    assert "POSSIBLE_UNEXPLAINED_EXTRACTION" in "\n".join(m.value for m in at.markdown)
    assert "UNDETERMINED" in "\n".join(m.value for m in at.markdown)

    at.sidebar.button(key="nav_btn_Reports").click().run()
    assert not at.exception
    rep_md = "\n".join(m.value for m in at.markdown)
    assert "borewell_c" not in rep_md
    assert "POSSIBLE_UNEXPLAINED_EXTRACTION" in rep_md

    # Verify Sandbox holds isolated Layer A truth separately
    at.sidebar.button(key="nav_btn_Sandbox").click().run()
    assert not at.exception
    assert "SIMULATION SANDBOX — GROUND TRUTH AND EXPERIMENT CONTROLS" in "\n".join(m.value for m in at.markdown)
    assert "borewell_c" in "\n".join(m.value for m in at.markdown)


def test_stage6_c_manual_operations_start_rate_change_stop_and_recovery() -> None:
    """Test C: Manual registered pump ON -> rate change -> confirmed response -> pump OFF -> recovery."""
    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    at.sidebar.selectbox(key="sidebar_scenario_select").set_value("S13").run()
    at.sidebar.button(key="btn_load_scenario").click().run()
    at.sidebar.button(key="btn_run_10").click().run()
    assert not at.exception

    ctrl: DigitalTwinController = at.session_state["aquatrace_controller"]
    at.sidebar.button(key="nav_btn_Operations").click().run()
    assert not at.exception

    # Start / raise borewell_a rate to 260 m3/d
    at.radio(key="pump_action_S13_borewell_a").set_value("Start Pump (ON)").run()
    at.number_input(key="pump_rate_S13_borewell_a").set_value(260.0).run()
    at.button(key="btn_apply_pump_S13_borewell_a").click().run()
    assert not at.exception
    assert "PENDING COMMAND" in "\n".join(m.value for m in at.markdown)

    # Step forward -> confirmed pumping near 260 m3/d and measurable deep drawdown
    at.sidebar.button(key="btn_run_50").click().run()
    assert not at.exception
    pump_map = {p["well_id"]: p for p in ctrl.get_registered_pump_states()}
    assert pump_map["borewell_a"]["operational_status"] == "CONFIRMED_PUMPING"
    assert float(pump_map["borewell_a"]["latest_measured_flow_m3_per_day"]) > 230.0
    assert ctrl.residual_frames[-1].points["pz_1"].observed_drawdown_m > 0.25

    # Stop both deep wells (borewell_a, borewell_b) -> advance -> confirmed inactive & active recovery
    at.radio(key="pump_action_S13_borewell_a").set_value("Stop Pump (OFF)").run()
    at.button(key="btn_apply_pump_S13_borewell_a").click().run()
    at.radio(key="pump_action_S13_borewell_b").set_value("Stop Pump (OFF)").run()
    at.button(key="btn_apply_pump_S13_borewell_b").click().run()
    at.sidebar.button(key="btn_run_10").click().run()
    assert not at.exception
    pump_map_after = {p["well_id"]: p for p in ctrl.get_registered_pump_states()}
    assert pump_map_after["borewell_a"]["operational_status"] == "CONFIRMED_INACTIVE"
    assert pump_map_after["borewell_b"]["operational_status"] == "CONFIRMED_INACTIVE"

    at.sidebar.button(key="nav_btn_Recovery").click().run()
    assert not at.exception
    rec_md = "\n".join(m.value for m in at.markdown)
    assert ("ACTIVE_RECOVERY" in rec_md) or ("RECOVERED" in rec_md)


def test_stage6_d_lifecycle_play_pause_step_batch_reset_and_playback_speed() -> None:
    """Test D: Playback speed scales steps/tick without altering physics; Pause/Step/Reset clear stale UI state."""
    # Run with Playback Speed = 2
    at1 = AppTest.from_file(APP_PATH, default_timeout=60).run()
    at1.sidebar.selectbox(key="sidebar_scenario_select").set_value("S02").run()
    at1.sidebar.button(key="btn_load_scenario").click().run()
    at1.sidebar.slider(key="sidebar_playback_speed").set_value(2).run()
    at1.sidebar.button(key="btn_play").click().run()
    ctrl1: DigitalTwinController = at1.session_state["aquatrace_controller"]
    assert len(ctrl1.telemetry_frames) == 2
    assert at1.session_state["aquatrace_is_playing"] is True
    snap_idx1_speed2 = ctrl1.telemetry_frames[1].model_dump()

    # Pause preserves exact time & history
    at1.sidebar.button(key="btn_pause").click().run()
    assert at1.session_state["aquatrace_is_playing"] is False
    assert len(ctrl1.telemetry_frames) == 2
    assert "PAUSED" in "\n".join(m.value for m in at1.markdown)

    # Step (+1) advances exactly one physical timestep
    t_before = ctrl1.session.clock.current_time_days
    dt = ctrl1.observable_context.timestep_days
    at1.sidebar.button(key="btn_step_once").click().run()
    assert len(ctrl1.telemetry_frames) == 3
    assert math.isclose(ctrl1.session.clock.current_time_days, t_before + dt, abs_tol=1e-12)

    # Reset clears telemetry, events, hist slider & preserves S02
    at1.sidebar.button(key="btn_reset_sim").click().run()
    assert ctrl1.scenario_id == "S02"
    assert len(ctrl1.telemetry_frames) == 0
    assert len(ctrl1.get_operational_events()) == 0
    assert "sidebar_hist_idx" not in at1.session_state
    assert "INITIALIZED (IDLE)" in "\n".join(m.value for m in at1.markdown)

    # Playback Speed = 10 advances 10 steps on Play click while preserving exact step-1 telemetry
    at2 = AppTest.from_file(APP_PATH, default_timeout=60).run()
    at2.sidebar.selectbox(key="sidebar_scenario_select").set_value("S02").run()
    at2.sidebar.button(key="btn_load_scenario").click().run()
    at2.sidebar.slider(key="sidebar_playback_speed").set_value(10).run()
    at2.sidebar.button(key="btn_play").click().run()
    ctrl2: DigitalTwinController = at2.session_state["aquatrace_controller"]
    assert len(ctrl2.telemetry_frames) == 10
    assert ctrl2.telemetry_frames[1].model_dump() == snap_idx1_speed2


def test_stage6_e_navigation_persistence_across_all_nine_workspaces() -> None:
    """Test E: Cycling through all 9 workspaces preserves active state, clock, steps, and user commands."""
    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    at.sidebar.selectbox(key="sidebar_scenario_select").set_value("S13").run()
    at.sidebar.button(key="btn_load_scenario").click().run()
    at.sidebar.button(key="btn_run_10").click().run()

    # Apply manual pump command on Operations
    at.sidebar.button(key="nav_btn_Operations").click().run()
    at.radio(key="pump_action_S13_borewell_a").set_value("Start Pump (ON)").run()
    at.number_input(key="pump_rate_S13_borewell_a").set_value(240.0).run()
    at.button(key="btn_apply_pump_S13_borewell_a").click().run()

    ctrl: DigitalTwinController = at.session_state["aquatrace_controller"]
    ctrl_id = id(ctrl)
    t_expected = ctrl.session.clock.current_time_days
    steps_expected = len(ctrl.telemetry_frames)

    for page in WORKSPACE_PAGES:
        at.sidebar.button(key=f"nav_btn_{page}").click().run()
        assert not at.exception
        assert id(at.session_state["aquatrace_controller"]) == ctrl_id
        assert len(ctrl.telemetry_frames) == steps_expected
        assert math.isclose(ctrl.session.clock.current_time_days, t_expected, abs_tol=1e-12)

    # Confirm user pumping override remained preserved
    pump_a = next(p for p in ctrl.get_registered_pump_states() if p["well_id"] == "borewell_a")
    assert pump_a["target_rate_m3_per_day"] == 240.0


def test_stage6_f_single_and_two_aquifer_config_apply_preserves_topology() -> None:
    """Test F: S02 single-aquifer works cleanly and S13 config form submit preserves 2-aquifer topology."""
    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    assert at.session_state["aquatrace_controller"].scenario_id == "S02"
    at.sidebar.button(key="btn_run_50").click().run()
    assert not at.exception
    assert "Single-aquifer monitoring environment" in "\n".join(m.value for m in at.markdown)

    # Switch to S13 and submit configuration form -> 2 aquifers must NOT be stripped to 1
    at.sidebar.selectbox(key="sidebar_scenario_select").set_value("S13").run()
    at.sidebar.button(key="btn_load_scenario").click().run()
    at.sidebar.button(key="nav_btn_Overview").click().run()
    t_num = [n for n in at.number_input if "Transmissivity" in n.label][0]
    t_num.set_value(135.0).run()
    at.button(key="FormSubmitter:sim_config_form-Apply Configuration & Reset Simulation").click().run()
    assert not at.exception

    ctrl: DigitalTwinController = at.session_state["aquatrace_controller"]
    assert len(ctrl.observable_context.aquifer.get_solved_aquifers()) == 2
    assert len(ctrl.observable_context.aquifer.geological_strata) == 3
    assert "Two-aquifer monitoring environment" in "\n".join(m.value for m in at.markdown)


def test_stage6_g_playback_navigation_resume_reset_and_epoch_concurrency() -> None:
    """Verify Play -> Nav(all 9) -> Pause -> Resume, Scenario switch during Play, Step during Play, and epoch-safe ticks."""
    import concurrent.futures
    import time

    from aquatrace.scenarios.loader import load_scenario

    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    at.sidebar.selectbox(key="sidebar_scenario_select").set_value("S13").run()
    at.sidebar.button(key="btn_load_scenario").click().run()
    at.sidebar.slider(key="sidebar_playback_speed").set_value(3).run()

    # 1. Start Play on Overview -> non-blocking immediate steps + active flag + epoch
    at.sidebar.button(key="btn_play").click().run()
    assert not at.exception
    ctrl: DigitalTwinController = at.session_state["aquatrace_controller"]
    assert at.session_state["aquatrace_is_playing"] is True
    assert len(ctrl.telemetry_frames) == 3
    play_epoch = at.session_state["aquatrace_play_epoch"]
    assert play_epoch == ctrl.lifecycle_epoch

    # 2. Navigate across ALL 9 workspaces while playback remains active (no pause, no duplicate steps)
    for page in WORKSPACE_PAGES:
        steps_before = len(ctrl.telemetry_frames)
        at.sidebar.button(key=f"nav_btn_{page}").click().run()
        assert not at.exception
        assert at.session_state["aquatrace_is_playing"] is True
        assert len(ctrl.telemetry_frames) == steps_before

    # 3. Simulate playback ticks advancing on a workspace (Operations) + Pause from that workspace
    assert ctrl.advance_playback_tick(3, expected_epoch=play_epoch) is True
    assert len(ctrl.telemetry_frames) == 6
    at.sidebar.button(key="btn_pause").click().run()
    assert at.session_state["aquatrace_is_playing"] is False
    assert ctrl.is_paused is True
    assert ctrl.advance_playback_tick(3, expected_epoch=play_epoch) is False
    assert len(ctrl.telemetry_frames) == 6

    # 4. Resume via Play -> continues from exact paused state (6 -> 9, no restart/duplicate)
    at.sidebar.button(key="btn_play").click().run()
    assert at.session_state["aquatrace_is_playing"] is True
    assert len(ctrl.telemetry_frames) == 9

    # 5. Pump rate command while playback is active -> advance tick -> confirmed hydraulic response
    at.sidebar.button(key="nav_btn_Operations").click().run()
    at.radio(key="pump_action_S13_borewell_a").set_value("Start Pump (ON)").run()
    at.number_input(key="pump_rate_S13_borewell_a").set_value(280.0).run()
    at.button(key="btn_apply_pump_S13_borewell_a").click().run()
    assert not at.exception
    assert at.session_state["aquatrace_is_playing"] is True
    for _ in range(15):
        assert ctrl.advance_playback_tick(3, expected_epoch=ctrl.lifecycle_epoch) is True
    pump_a = next(p for p in ctrl.get_registered_pump_states() if p["well_id"] == "borewell_a")
    assert pump_a["operational_status"] == "CONFIRMED_PUMPING"
    assert float(pump_a["latest_measured_flow_m3_per_day"]) > 240.0
    assert ctrl.residual_frames[-1].points["pz_1"].observed_drawdown_m > 0.20

    # 6. Step (+1) while playback active -> cleanly stops Play and advances exact +1 step
    steps_pre_step = len(ctrl.telemetry_frames)
    at.sidebar.button(key="btn_step_once").click().run()
    assert at.session_state["aquatrace_is_playing"] is False
    assert len(ctrl.telemetry_frames) == steps_pre_step + 1

    # 7. Play -> Reset -> stale pre-reset epoch ticks MUST be rejected cleanly
    at.sidebar.button(key="btn_play").click().run()
    pre_reset_epoch = ctrl.lifecycle_epoch
    at.sidebar.button(key="btn_reset_sim").click().run()
    assert len(ctrl.telemetry_frames) == 0
    assert ctrl.lifecycle_epoch > pre_reset_epoch
    assert at.session_state["aquatrace_is_playing"] is False
    assert ctrl.advance_playback_tick(4, expected_epoch=pre_reset_epoch) is False
    assert len(ctrl.telemetry_frames) == 0

    # 8. Scenario switching during active playback (S13 -> S14) clears Play & loads fresh run
    at.sidebar.button(key="btn_play").click().run()
    assert at.session_state["aquatrace_is_playing"] is True
    epoch_before_switch = ctrl.lifecycle_epoch
    at.sidebar.selectbox(key="sidebar_scenario_select").set_value("S14").run()
    at.sidebar.button(key="btn_load_scenario").click().run()
    ctrl_new: DigitalTwinController = at.session_state["aquatrace_controller"]
    assert ctrl_new.scenario_id == "S14"
    assert at.session_state["aquatrace_is_playing"] is False
    assert len(ctrl_new.telemetry_frames) == 0
    assert ctrl_new.advance_playback_tick(4, expected_epoch=epoch_before_switch) is False

    # 9. Thread concurrency: concurrent advance_playback_tick calls serialize safely via _step_lock
    ctrl_conc = DigitalTwinController(config=load_scenario("S13"), scenario_id="S13")
    ep = ctrl_conc.lifecycle_epoch
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        futs = [pool.submit(ctrl_conc.advance_playback_tick, 2, ep) for _ in range(8)]
        assert all(f.result() for f in futs)
    assert len(ctrl_conc.telemetry_frames) == 16
    assert [f.step_index for f in ctrl_conc.telemetry_frames] == list(range(16))

    # 10. Cold single-aquifer async warmup: allow_async_ml=True does not block main thread (~<1s)
    cfg_cold = load_scenario("S02").model_copy(deep=True, update={"random_seed": 777123})
    ctrl_cold = DigitalTwinController(config=cfg_cold, scenario_id="S02")
    t0 = time.perf_counter()
    done = ctrl_cold.step_n(4, allow_async_ml=True)
    dt_cold = time.perf_counter() - t0
    assert done == 4
    assert dt_cold < 2.0
    assert len(ctrl_cold.telemetry_frames) == 4
