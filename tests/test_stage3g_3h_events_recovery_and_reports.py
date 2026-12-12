"""Stage 3G (Operational Events & Recovery Monitoring) and Stage 3H (Operational Evidence Reports) tests."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from aquatrace.evaluation.exporter import (
    export_operational_event_csv,
    export_operational_event_json,
    export_operational_event_markdown,
)
from aquatrace.scenarios.loader import load_scenario
from aquatrace.schemas.detection import SegmentedEventState
from aquatrace.ui.charts import build_operational_event_timeline_figure
from aquatrace.ui.state import DigitalTwinController

APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")


def test_stage3g_3h_empty_history_apptest() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    assert not at.exception
    at.radio(key="aquatrace_primary_nav").set_value("Monitoring & Intelligence").run()
    at.radio(key="aquatrace_monitoring_nav").set_value("Operational Events").run()
    assert "No Operational Events Yet" in "\n".join(m.value for m in at.markdown)
    at.radio(key="aquatrace_monitoring_nav").set_value("Recovery Monitoring").run()
    assert "Recovery Monitoring Awaiting Steps" in "\n".join(m.value for m in at.markdown)
    at.radio(key="aquatrace_monitoring_nav").set_value("Evidence Reports").run()
    assert "No Reportable History" in "\n".join(m.value for m in at.markdown)


def test_stage3g_3h_s13_and_s14_events_extrema_and_exports() -> None:
    # S13: normal registered pumping, zero unexplained extraction
    ctrl_13 = DigitalTwinController(config=load_scenario("S13"), scenario_id="S13")
    ctrl_13.run_complete()
    events_13 = ctrl_13.get_operational_events(include_milestones=True)
    assert events_13
    assert not any(e.event_state == SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION for e in events_13)

    aq_names_13 = {a.aquifer_id: a.name for a in ctrl_13.observable_context.aquifer.get_solved_aquifers()}
    tl_fig_13 = build_operational_event_timeline_figure(events_13, aq_names_13)
    assert "Operational Event & Transition Timeline" in tl_fig_13.to_json()

    # S14: deep aquifer unexplained drawdown, separate extrema, undetermined cause, clean exports
    ctrl_14 = DigitalTwinController(config=load_scenario("S14"), scenario_id="S14")
    ctrl_14.run_complete()
    events_14 = ctrl_14.get_operational_events(include_milestones=True)
    unexpl = [
        e for e in events_14
        if e.aquifer_id == "aq_deep_confined"
        and e.event_state == SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION
    ]
    assert len(unexpl) == 1
    seg = unexpl[0]
    assert set(seg.affected_piezometers) == {"pz_1", "pz_3"}
    assert seg.cause_attribution == "UNDETERMINED"
    assert seg.max_positive_residual_m is not None
    assert seg.max_z_score is not None
    assert seg.max_residual_timestamp_days is not None
    assert seg.max_z_timestamp_days is not None
    assert seg.resolution_status == "TRUNCATED_AT_SIMULATION_END"

    # Passive report generation & JSON/MD/CSV exports with strict Layer A truth isolation
    count_before = len(ctrl_14.get_operational_events(include_milestones=True))
    rep = ctrl_14.generate_operational_event_report(seg.event_id)
    assert len(ctrl_14.get_operational_events(include_milestones=True)) == count_before
    assert rep.cause_attribution == "UNDETERMINED"
    assert rep.max_positive_residual_m == seg.max_positive_residual_m
    assert rep.max_z_score == seg.max_z_score

    json_bytes = export_operational_event_json(rep)
    md_bytes = export_operational_event_markdown(rep)
    csv_bytes = export_operational_event_csv(
        seg,
        ctrl_14.observable_context,
        ctrl_14.telemetry_frames,
        ctrl_14.residual_frames,
        ctrl_14.detection_frames,
    )
    parsed_json = json.loads(json_bytes.decode("utf-8"))
    assert parsed_json["event_id"] == seg.event_id
    for blob in (json_bytes.decode("utf-8"), md_bytes.decode("utf-8"), csv_bytes.decode("utf-8")):
        assert "borewell_c" not in blob
        assert "220.0" not in blob


def test_stage3g_3h_controlled_s14_sandbox_recovery_experiment_and_passive_provisional_report() -> None:
    """Controlled Section 9 experiment: baseline -> registered pumping -> hidden ON -> discrepancy ->
    hidden OFF -> continued simulation -> observational resolution/recovery -> provisional report.
    """
    ctrl = DigitalTwinController(config=load_scenario("S14"), scenario_id="S14")
    # 1-2. Baseline & registered pumping
    ctrl.step_n(100)
    # 3-4. Activate hidden extraction & advance until discrepancy detected
    ctrl.set_hidden_sandbox_well_state("borewell_c", is_on=True, rate_m3_per_day=220.0, override_future_events=True)
    ctrl.step_n(120)

    mid_events = ctrl.get_operational_events(aquifer_id="aq_deep_confined", include_milestones=True)
    active_unexpl = [
        e for e in mid_events
        if e.is_active and e.event_state == SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION
    ]
    assert active_unexpl, "Expected active unexplained drawdown segment after hidden extraction."
    active_seg = active_unexpl[0]

    # Provisional report during active simulation must NOT finalize the active event or advance time
    t_before_rep = ctrl.session.clock.current_time_days
    rep_prov = ctrl.generate_operational_event_report(active_seg.event_id)
    assert ctrl.session.clock.current_time_days == t_before_rep
    assert active_seg.is_active is True
    assert rep_prov.resolution_status == "ACTIVE"

    # 5-6. Stop hidden extraction & continue simulation within supported horizon
    ctrl.set_hidden_sandbox_well_state("borewell_c", is_on=False, rate_m3_per_day=0.0, override_future_events=True)
    ctrl.step_n(150)

    post_events = ctrl.get_operational_events(aquifer_id="aq_deep_confined", include_milestones=True)
    # After stopping hidden extraction while registered pumping continues, the unexplained segment
    # transitions through observational resolution (without falsely claiming aquifer recovery) and resumes ACTIVE_PUMPING.
    assert any(
        e.event_id == active_seg.event_id and e.resolution_status == "CLOSED_SUPERSEDED"
        for e in post_events
    )
    assert any(
        e.resolution_status == "RESOLVED_OBSERVATIONALLY" and e.recovery_status == "NOT_APPLICABLE"
        for e in post_events
    )
    assert post_events[-1].event_state == SegmentedEventState.ACTIVE_PUMPING
    rep_post = ctrl.generate_operational_event_report(active_seg.event_id)
    assert "borewell_c" not in export_operational_event_json(rep_post).decode("utf-8")


def test_stage3g_3h_apptest_events_recovery_reports_and_reset() -> None:
    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    assert not at.exception

    # Switch to S14 and advance 30 steps
    at.selectbox(key="sidebar_scenario_select").set_value("S14").run()
    at.button(key="btn_load_scenario").click().run()
    [b for b in at.button if b.label == "Run +10"][0].click().run()
    assert not at.exception

    ctrl: DigitalTwinController = at.session_state["aquatrace_controller"]
    assert len(ctrl.telemetry_frames) == 10
    at.radio(key="aquatrace_primary_nav").set_value("Monitoring & Intelligence").run()
    at.radio(key="aquatrace_monitoring_nav").set_value("Evidence Reports").run()
    assert "PROVISIONAL (SIMULATION IN PROGRESS)" in "\n".join(m.value for m in at.markdown)

    # Event selection & passive rerun must not duplicate events or advance time
    at.radio(key="aquatrace_monitoring_nav").set_value("Operational Events").run()
    ev_count_before = len(ctrl.get_operational_events(include_milestones=True))
    first_ev_id = ctrl.get_operational_events(include_milestones=True)[0].event_id
    at.selectbox(key="ev_select_S14").set_value(first_ev_id).run()
    assert not at.exception
    assert len(ctrl.telemetry_frames) == 10
    assert len(ctrl.get_operational_events(include_milestones=True)) == ev_count_before

    # Reset clears event and report history cleanly
    [b for b in at.button if b.label == "Reset"][0].click().run()
    assert not at.exception
    assert len(ctrl.telemetry_frames) == 0
    assert len(ctrl.get_operational_events(include_milestones=True)) == 0
