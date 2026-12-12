"""Stage 3C (Registered Pumping Controls) and Stage 3D (Hidden-Extraction Sandbox) tests."""

from __future__ import annotations

import math
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from aquatrace.scenarios.loader import load_scenario
from aquatrace.schemas.wells import PumpingStepEvent
from aquatrace.ui.plot_3d import build_aquifer_3d_figure
from aquatrace.ui.state import DigitalTwinController

APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")


# ---------------------------------------------------------------------------
# Stage 3C — Registered Pumping Controls & Scheduling Tests
# ---------------------------------------------------------------------------

def test_stage3c_dynamic_well_cards_and_pending_vs_confirmed_states() -> None:
    for scen_id, expected_wells in [
        ("S02", ["well_a"]),
        ("S13", ["borewell_a", "borewell_b", "borewell_d"]),
        ("S14", ["borewell_a", "borewell_b", "borewell_d"]),
    ]:
        ctrl = DigitalTwinController(config=load_scenario(scen_id), scenario_id=scen_id)
        states = ctrl.get_registered_pump_states()
        assert [s["well_id"] for s in states] == expected_wells
        assert all(s["operational_status"] == "UNINITIALIZED" for s in states)

    # S13 startup -> pending before step -> confirmed pumping after step
    ctrl = DigitalTwinController(config=load_scenario("S13"), scenario_id="S13")
    ctrl.step_once()
    t_eff = ctrl.get_earliest_effective_command_time_days()
    res = ctrl.set_well_pump_state("borewell_a", is_on=True, rate_m3_per_day=210.0)
    assert math.isclose(float(res["applied_at_sim_time_days"]), t_eff, abs_tol=1e-12)

    pending_map = {s["well_id"]: s for s in ctrl.get_registered_pump_states()}
    assert pending_map["borewell_a"]["command_pending"] is True
    assert pending_map["borewell_a"]["operational_status"] == "PENDING_COMMAND"

    ctrl.step_once()
    confirmed_map = {s["well_id"]: s for s in ctrl.get_registered_pump_states()}
    assert confirmed_map["borewell_a"]["command_pending"] is False
    assert confirmed_map["borewell_a"]["operational_status"] == "CONFIRMED_PUMPING"
    assert confirmed_map["borewell_a"]["latest_measured_flow_m3_per_day"] > 150.0

    # Shutdown -> pending -> confirmed inactive
    ctrl.set_well_pump_state("borewell_a", is_on=False)
    assert {s["well_id"]: s for s in ctrl.get_registered_pump_states()}["borewell_a"]["operational_status"] == "PENDING_COMMAND"
    ctrl.step_once()
    after_stop = {s["well_id"]: s for s in ctrl.get_registered_pump_states()}
    assert after_stop["borewell_a"]["operational_status"] == "CONFIRMED_INACTIVE"


def test_stage3c_invalid_rates_and_hidden_well_rejected() -> None:
    ctrl = DigitalTwinController(config=load_scenario("S14"), scenario_id="S14")
    ctrl.step_once()

    with pytest.raises(ValueError):
        ctrl.set_well_pump_state("borewell_a", is_on=True, rate_m3_per_day=-10.0)
    with pytest.raises(ValueError):
        ctrl.set_well_pump_state("borewell_a", is_on=True, rate_m3_per_day=float("nan"))
    with pytest.raises(ValueError):
        ctrl.set_well_pump_state("borewell_a", is_on=True, rate_m3_per_day=0.0)
    with pytest.raises(ValueError):
        ctrl.set_well_pump_state("nonexistent_well", is_on=True, rate_m3_per_day=100.0)
    with pytest.raises(ValueError):
        ctrl.set_well_pump_state("borewell_c", is_on=True, rate_m3_per_day=100.0)

    # Hidden well schedule getter must reject hidden well
    with pytest.raises(ValueError):
        ctrl.get_registered_well_schedule("borewell_c")


def test_stage3c_future_schedule_validation_replace_append_and_history_preservation() -> None:
    ctrl = DigitalTwinController(config=load_scenario("S13"), scenario_id="S13")
    ctrl.step_n(5)
    t_eff = ctrl.get_earliest_effective_command_time_days()

    # Past timestamp rejected
    with pytest.raises(ValueError):
        ctrl.apply_runtime_pumping_schedule(
            "borewell_d",
            [PumpingStepEvent(time_days=0.0, rate_m3_per_day=120.0)],
            replace_future=True,
        )

    # Replace future schedule
    ctrl.apply_runtime_pumping_schedule(
        "borewell_d",
        [
            PumpingStepEvent(time_days=t_eff + 0.05, rate_m3_per_day=95.0),
            PumpingStepEvent(time_days=t_eff + 0.25, rate_m3_per_day=0.0),
        ],
        replace_future=True,
    )
    sched_1 = ctrl.get_registered_well_schedule("borewell_d")
    assert any(math.isclose(ev.rate_m3_per_day, 95.0) for ev in sched_1)

    # Append preserves existing future entry
    ctrl.apply_runtime_pumping_schedule(
        "borewell_d",
        [PumpingStepEvent(time_days=t_eff + 0.40, rate_m3_per_day=110.0)],
        replace_future=False,
    )
    sched_2 = ctrl.get_registered_well_schedule("borewell_d")
    assert any(math.isclose(ev.rate_m3_per_day, 95.0) for ev in sched_2)
    assert any(math.isclose(ev.rate_m3_per_day, 110.0) for ev in sched_2)


def test_stage3c_independent_aquifer_response_and_3d_well_state_colors() -> None:
    ctrl = DigitalTwinController(config=load_scenario("S13"), scenario_id="S13")
    ctrl.step_n(2)
    # Activate shallow well borewell_d only; deep well borewell_a remains quiescent
    ctrl.set_well_pump_state("borewell_d", is_on=True, rate_m3_per_day=140.0)
    ctrl.step_n(8)

    solved_aqs = ctrl.observable_context.aquifer.get_solved_aquifers()
    op_fields = {aq.aquifer_id: ctrl.get_3d_field(9, "operational", aquifer_id=aq.aquifer_id) for aq in solved_aqs}
    fig = build_aquifer_3d_figure(
        field=next(iter(op_fields.values())),
        mode="operational",
        observable_context=ctrl.observable_context,
        aquifer_fields=op_fields,
        latest_telemetry=ctrl.telemetry_frames[9],
        latest_residuals=ctrl.residual_frames[9],
        latest_detections=ctrl.detection_frames[9],
        reconstructed_wells=ctrl.reconstructed_well_history[9],
        pump_states=ctrl.get_registered_pump_states(),
    )
    fig_json = fig.to_json()
    assert "borewell_d [PUMP ON]" in fig_json
    assert "borewell_a [OFF]" in fig_json
    # Physical elevation ticks disclosed with VE
    assert "VE 5.0x" in fig_json


# ---------------------------------------------------------------------------
# Stage 3D — Hidden-Extraction Sandbox & Truth Isolation Tests
# ---------------------------------------------------------------------------

def test_stage3d_sandbox_activation_shutdown_and_unsupported_scenario() -> None:
    # S02 has no configured hidden sources
    ctrl_s02 = DigitalTwinController(config=load_scenario("S02"), scenario_id="S02")
    assert ctrl_s02.get_sandbox_hidden_well_states() == []

    # S14 has borewell_c
    ctrl_s14 = DigitalTwinController(config=load_scenario("S14"), scenario_id="S14")
    ctrl_s14.step_n(5)
    hs_list = ctrl_s14.get_sandbox_hidden_well_states()
    assert len(hs_list) == 1
    assert hs_list[0]["well_id"] == "borewell_c"

    # Activate early via sandbox, step, then stop via sandbox
    ev_on = ctrl_s14.set_hidden_sandbox_well_state("borewell_c", is_on=True, rate_m3_per_day=240.0)
    assert ev_on.rate_m3_per_day == 240.0
    ctrl_s14.step_n(5)
    hs_after_on = ctrl_s14.get_sandbox_hidden_well_states()[0]
    assert hs_after_on["is_active_effective"] is True
    assert math.isclose(float(hs_after_on["latest_gt_rate_m3_per_day"]), 240.0)

    ev_off = ctrl_s14.set_hidden_sandbox_well_state("borewell_c", is_on=False, rate_m3_per_day=0.0)
    assert ev_off.rate_m3_per_day == 0.0
    ctrl_s14.step_n(3)
    hs_after_off = ctrl_s14.get_sandbox_hidden_well_states()[0]
    assert hs_after_off["is_active_effective"] is False
    assert math.isclose(float(hs_after_off["latest_gt_rate_m3_per_day"]), 0.0)


def test_stage3d_paired_operational_invariance_and_sandbox_3d_separation() -> None:
    # Two S14 runs with different future hidden rates must have identical operational 3D figures
    # before the hidden extraction takes effect.
    ctrl_a = DigitalTwinController(config=load_scenario("S14"), scenario_id="S14")
    ctrl_b = DigitalTwinController(config=load_scenario("S14"), scenario_id="S14")
    ctrl_a.step_n(10)
    ctrl_b.step_n(10)
    ctrl_b.set_hidden_sandbox_well_state("borewell_c", is_on=True, rate_m3_per_day=450.0)

    solved_aqs = ctrl_a.observable_context.aquifer.get_solved_aquifers()
    op_a = {aq.aquifer_id: ctrl_a.get_3d_field(9, "operational", aquifer_id=aq.aquifer_id) for aq in solved_aqs}
    op_b = {aq.aquifer_id: ctrl_b.get_3d_field(9, "operational", aquifer_id=aq.aquifer_id) for aq in solved_aqs}

    fig_op_a = build_aquifer_3d_figure(
        field=next(iter(op_a.values())),
        mode="operational",
        observable_context=ctrl_a.observable_context,
        aquifer_fields=op_a,
        latest_telemetry=ctrl_a.telemetry_frames[9],
        latest_residuals=ctrl_a.residual_frames[9],
        latest_detections=ctrl_a.detection_frames[9],
        reconstructed_wells=ctrl_a.reconstructed_well_history[9],
        pump_states=ctrl_a.get_registered_pump_states(),
    )
    fig_op_b = build_aquifer_3d_figure(
        field=next(iter(op_b.values())),
        mode="operational",
        observable_context=ctrl_b.observable_context,
        aquifer_fields=op_b,
        latest_telemetry=ctrl_b.telemetry_frames[9],
        latest_residuals=ctrl_b.residual_frames[9],
        latest_detections=ctrl_b.detection_frames[9],
        reconstructed_wells=ctrl_b.reconstructed_well_history[9],
        pump_states=ctrl_b.get_registered_pump_states(),
    )
    assert fig_op_a.to_json() == fig_op_b.to_json()
    assert "borewell_c" not in fig_op_b.to_json()

    # Sandbox truth 3D figure MUST display borewell_c
    truth_b = {aq.aquifer_id: ctrl_b.get_3d_field(9, "simulation_truth", aquifer_id=aq.aquifer_id) for aq in solved_aqs}
    fig_truth = build_aquifer_3d_figure(
        field=next(iter(truth_b.values())),
        mode="simulation_truth",
        observable_context=ctrl_b.observable_context,
        truth_config=ctrl_b.config,
        aquifer_fields=truth_b,
    )
    assert "borewell_c" in fig_truth.to_json()
    assert "[HIDDEN TRUTH ONLY]" in fig_truth.to_json()


def test_stage3c_3d_apptest_controls_sandbox_reset_and_passive_rerun() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    assert not at.exception

    # Switch to S14
    at.selectbox(key="sidebar_scenario_select").set_value("S14").run()
    at.button(key="btn_load_scenario").click().run()
    assert not at.exception
    ctrl = at.session_state["aquatrace_controller"]
    assert ctrl.scenario_id == "S14"

    # Navigate to Operations and apply registered pump command on borewell_a
    at.radio(key="aquatrace_primary_nav").set_value("Operations").run()
    at.number_input(key="pump_rate_S14_borewell_a").set_value(195.0).run()
    at.button(key="btn_apply_pump_S14_borewell_a").click().run()
    assert not at.exception
    assert any("Command accepted for `borewell_a`" in s.value for s in at.success)

    # Navigate to Simulation Sandbox and activate hidden source via sandbox UI
    at.radio(key="aquatrace_primary_nav").set_value("Simulation Sandbox").run()
    assert any("SIMULATION SANDBOX — GROUND TRUTH AND EXPERIMENT CONTROLS" in m.value for m in at.markdown)
    at.button(key="btn_sandbox_start_S14_borewell_c").click().run()
    assert not at.exception
    assert any("Hidden source `borewell_c` scheduled ON" in s.value for s in at.success)

    # Step +10 and verify passive rerun invariance
    [b for b in at.button if b.label == "Run +10"][0].click().run()
    assert not at.exception
    steps_before = len(ctrl.telemetry_frames)
    at.radio(key="sidebar_flow_unit").set_value("L/min").run()
    assert len(ctrl.telemetry_frames) == steps_before

    # Reset restores initial state
    [b for b in at.button if b.label == "Reset"][0].click().run()
    assert not at.exception
    assert len(ctrl.telemetry_frames) == 0
