"""Sidebar controls, scenario metadata, and persistent status shell for AquaTrace Digital Twin."""

from __future__ import annotations

import time
from typing import Iterable

import streamlit as st

from aquatrace.scenarios.loader import list_scenarios, load_scenario
from aquatrace.ui.components import render_kpi_row, render_metadata_grid, status_pill_html
from aquatrace.ui.state import DigitalTwinController

# Operational-safe scenario titles and descriptions (Layer A hidden-source truth excluded).
_OPERATIONAL_SCENARIO_CATALOG: dict[str, dict[str, str]] = {
    "S01": {
        "title": "S01 — Quiescent Baseline",
        "operational_desc": "Single-aquifer baseline monitoring without active pumping or hydraulic anomalies.",
        "badge": "Single-Aquifer Baseline",
    },
    "S02": {
        "title": "S02 — Registered Pumping Baseline",
        "operational_desc": "Single-aquifer registered extraction with normal expected drawdown and recovery.",
        "badge": "Single-Aquifer",
    },
    "S03": {
        "title": "S03 — Unexplained Drawdown (Single-Aquifer)",
        "operational_desc": "Single-aquifer monitoring scenario exhibiting unexplained excess drawdown.",
        "badge": "Single-Aquifer Anomaly",
    },
    "S04": {
        "title": "S04 — Ramp Extraction Response",
        "operational_desc": "Single-aquifer monitoring scenario with gradually developing hydraulic discrepancy.",
        "badge": "Single-Aquifer Anomaly",
    },
    "S05": {
        "title": "S05 — Intermittent Extraction Cycles",
        "operational_desc": "Single-aquifer scenario with intermittent hydraulic discrepancies across cycles.",
        "badge": "Single-Aquifer Anomaly",
    },
    "S06": {
        "title": "S06 — Sensor Positive Drift Fault",
        "operational_desc": "Single-aquifer monitoring with suspected piezometer sensor drift behavior.",
        "badge": "Sensor Quality",
    },
    "S07": {
        "title": "S07 — Sensor Dropout / Missing Data",
        "operational_desc": "Single-aquifer monitoring with intermittent telemetry dropout.",
        "badge": "Sensor Quality",
    },
    "S08": {
        "title": "S08 — Flow Meter Bias Condition",
        "operational_desc": "Single-aquifer monitoring with registered flow-measurement discrepancy.",
        "badge": "Flow Telemetry",
    },
    "S09": {
        "title": "S09 — Transmissivity Uncertainty Test",
        "operational_desc": "Single-aquifer monitoring under aquifer transmissivity parameter mismatch.",
        "badge": "Model Uncertainty",
    },
    "S10": {
        "title": "S10 —Storativity Uncertainty Test",
        "operational_desc": "Single-aquifer monitoring under aquifer storativity parameter mismatch.",
        "badge": "Model Uncertainty",
    },
    "S11": {
        "title": "S11 — Multi-Piezometer Monitoring (2-PZ)",
        "operational_desc": "Single-aquifer monitoring across multiple observation piezometers.",
        "badge": "Multi-Piezometer",
    },
    "S12": {
        "title": "S12 — Post-Pumping Recovery Monitoring",
        "operational_desc": "Single-aquifer pumping followed by hydraulic recovery assessment.",
        "badge": "Recovery",
    },
    "S13": {
        "title": "S13 — Two-Aquifer Baseline (Recommended Multi-Aquifer Demo)",
        "operational_desc": (
            "Recommended multi-aquifer demonstration: two hydraulically independent confined aquifers "
            "(Shallow and Deep) with normal registered pumping and no unexplained extraction."
        ),
        "badge": "Recommended Multi-Aquifer Demo",
    },
    "S14": {
        "title": "S14 — Two-Aquifer Anomaly (Recommended Unexplained-Drawdown Demo)",
        "operational_desc": (
            "Recommended anomaly demonstration: two independent confined aquifers monitored by three "
            "piezometers where deep-aquifer observations diverge from expected registered drawdown."
        ),
        "badge": "Recommended Anomaly Demo",
    },
}


def get_operational_scenario_info(scenario_id: str, fallback_name: str = "") -> dict[str, str]:
    """Return operational-safe title, description, and badge without exposing Layer A hidden truth."""
    if scenario_id in _OPERATIONAL_SCENARIO_CATALOG:
        return dict(_OPERATIONAL_SCENARIO_CATALOG[scenario_id])
    return {
        "title": f"{scenario_id} — {fallback_name or 'Groundwater Scenario'}",
        "operational_desc": "Simulated groundwater monitoring scenario (operational view; hidden truth excluded).",
        "badge": "Simulated Scenario",
    }


def format_flow_rate(q_m3_per_day: float | None, unit: str) -> str:
    """Format volumetric flow rate from canonical m^3/day to user-selected display unit."""
    if q_m3_per_day is None:
        return "Unavailable"
    if unit == "L/min":
        return f"{q_m3_per_day * 1000.0 / 1440.0:.2f} L/min"
    if unit == "L/s":
        return f"{q_m3_per_day * 1000.0 / 86400.0:.2f} L/s"
    if unit == "m3/h":
        return f"{q_m3_per_day / 24.0:.2f} m3/h"
    return f"{q_m3_per_day:.1f} m3/d"


def get_simulation_status_label(ctrl: DigitalTwinController, is_playing: bool = False) -> str:
    """Return human-readable simulation lifecycle status."""
    clock = ctrl.session.clock
    if not ctrl.telemetry_frames:
        return "INITIALIZED (IDLE)"
    if not clock.has_next():
        return "COMPLETED"
    if is_playing:
        return "RUNNING"
    if ctrl.is_paused:
        return "PAUSED"
    return "ACTIVE (READY)"


def render_status_header(ctrl: DigitalTwinController, is_playing: bool = False) -> None:
    """Render persistent application shell header and simulated-only status strip."""
    st.title("AquaTrace Digital Twin")
    st.caption(
        "SYNTHETIC SIMULATION — Groundwater Monitoring & Hydraulic Anomaly Digital Twin | "
        "All sensor readings, heads, and events are simulated (not live field measurements)."
    )

    info = get_operational_scenario_info(ctrl.scenario_id, ctrl.config.name)
    clock = ctrl.session.clock
    total_steps = max(clock.total_steps, 1)
    completed_steps = len(ctrl.telemetry_frames)
    progress = min(max(completed_steps / total_steps, 0.0), 1.0)
    status_label = get_simulation_status_label(ctrl, is_playing=is_playing)
    aquifer_count = len(ctrl.observable_context.aquifer.get_solved_aquifers())

    tone = "info" if status_label == "RUNNING" else ("normal" if status_label == "COMPLETED" else ("warning" if status_label == "PAUSED" else "neutral"))
    sym = "●" if status_label in ("RUNNING", "ACTIVE (READY)") else ("✓" if status_label == "COMPLETED" else "⏸" if status_label == "PAUSED" else "○")
    pill = status_pill_html(status_label, tone=tone, symbol=sym)

    render_metadata_grid(
        [
            ("Active Scenario", info["title"]),
            ("Hydrogeological Topology", f"{aquifer_count} Confined Aquifer(s)"),
            ("Operational Context", info["operational_desc"]),
        ]
    )
    st.markdown(f"<div style='margin:4px 0 8px 0;'>Simulation State: {pill}</div>", unsafe_allow_html=True)
    render_kpi_row(
        [
            {"label": "Simulated Time", "value": f"{clock.current_time_days:.4f} d"},
            {"label": "Recorded Steps", "value": f"{completed_steps} / {clock.total_steps}", "secondary": True},
            {"label": "Completion", "value": f"{progress * 100.0:.0f}%", "secondary": True},
        ]
    )
    st.progress(progress)

    if not clock.has_next() and completed_steps > 0:
        st.info(
            f"End of simulation reached at t = {clock.current_time_days:.4f} d "
            f"({completed_steps} steps recorded). Use **Reset** to replay or switch scenarios."
        )


def render_sidebar_controls(ctrl: DigitalTwinController) -> tuple[str, str]:
    """Render simulation clock, scenario selector, playback controls, and telemetry selectors."""
    if "aquatrace_is_playing" not in st.session_state:
        st.session_state["aquatrace_is_playing"] = False

    with st.sidebar:
        st.header("AquaTrace Controls")
        st.caption("Simulated Digital Twin — Local Runtime")

        scenarios: Iterable[str] = list_scenarios()
        scenario_list = list(scenarios)
        current_idx = scenario_list.index(ctrl.scenario_id) if ctrl.scenario_id in scenario_list else 0

        selected_scen = st.selectbox(
            "Scenario Preset (S01–S14)",
            options=scenario_list,
            index=current_idx,
            format_func=lambda sid: get_operational_scenario_info(sid)["title"],
            key="sidebar_scenario_select",
        )
        st.caption("Recommended demos: **S13** (2-aquifer baseline), **S14** (2-aquifer anomaly).")

        if st.button("Load Scenario", width="stretch", key="btn_load_scenario"):
            st.session_state["aquatrace_is_playing"] = False
            cfg = load_scenario(selected_scen)
            ctrl.load_new_config(cfg)
            st.rerun()

        st.divider()
        st.subheader("Simulation Lifecycle")
        st.caption(
            f"Time: **{ctrl.session.clock.current_time_days:.4f} d** | "
            f"Status: **{get_simulation_status_label(ctrl, bool(st.session_state['aquatrace_is_playing']))}**"
        )

        steps_per_tick = st.slider(
            "Playback Speed (steps / tick)",
            min_value=1,
            max_value=20,
            value=4,
            step=1,
            key="sidebar_playback_speed",
        )

        p1, p2 = st.columns(2)
        if p1.button(
            "Play",
            type="primary",
            width="stretch",
            disabled=bool(st.session_state["aquatrace_is_playing"]) or not ctrl.session.clock.has_next(),
            key="btn_play",
        ):
            ctrl.is_paused = False
            st.session_state["aquatrace_is_playing"] = True
            st.session_state["aquatrace_play_skip_first_tick"] = True
            if ctrl.session.clock.has_next():
                ctrl.step_n(int(steps_per_tick))
            if not ctrl.session.clock.has_next():
                st.session_state["aquatrace_is_playing"] = False
        if p2.button("Pause", width="stretch", key="btn_pause"):
            ctrl.is_paused = True
            st.session_state["aquatrace_is_playing"] = False
            st.session_state["aquatrace_play_skip_first_tick"] = False

        c1, c2 = st.columns(2)
        if c1.button("Step (+1)", width="stretch", disabled=not ctrl.session.clock.has_next()):
            st.session_state["aquatrace_is_playing"] = False
            ctrl.step_once()
        if c2.button("Reset", width="stretch"):
            st.session_state["aquatrace_is_playing"] = False
            ctrl.reset()

        with st.expander("Batch Stepping & Telemetry Focus", expanded=False):
            b1, b2, b3 = st.columns(3)
            if b1.button("Run +10", width="stretch", disabled=not ctrl.session.clock.has_next()):
                st.session_state["aquatrace_is_playing"] = False
                ctrl.step_n(10)
            if b2.button("Run +50", width="stretch", disabled=not ctrl.session.clock.has_next()):
                st.session_state["aquatrace_is_playing"] = False
                ctrl.step_n(50)
            if b3.button("Run All", width="stretch", disabled=not ctrl.session.clock.has_next()):
                st.session_state["aquatrace_is_playing"] = False
                ctrl.run_complete()

            point_ids = [p.piezometer_id for p in ctrl.observable_context.piezometers]
            pt_idx = point_ids.index(ctrl.selected_point_id) if ctrl.selected_point_id in point_ids else 0
            ctrl.selected_point_id = st.selectbox(
                "Selected Piezometer",
                options=point_ids,
                index=pt_idx,
                key="sidebar_point_select",
            )

            flow_unit = st.radio(
                "Flow Rate Display Unit",
                options=["m3/d", "L/min", "m3/h"],
                index=0,
                horizontal=True,
                key="sidebar_flow_unit",
            )

            max_step = max(len(ctrl.telemetry_frames) - 1, 0)
            hist_idx = 0
            if len(ctrl.telemetry_frames) > 1:
                hist_idx = st.slider(
                    "3D Snapshot Step Index",
                    min_value=0,
                    max_value=max_step,
                    value=max_step,
                    key="sidebar_hist_idx",
                )

        @st.fragment(run_every=0.5 if st.session_state.get("aquatrace_is_playing") else None)
        def _playback_ticker() -> None:
            if not st.session_state.get("aquatrace_is_playing"):
                return
            if st.session_state.pop("aquatrace_play_skip_first_tick", False):
                return
            if ctrl.session.clock.has_next():
                ctrl.step_n(int(steps_per_tick))
                if not ctrl.session.clock.has_next():
                    st.session_state["aquatrace_is_playing"] = False
                st.rerun(scope="app")
            else:
                st.session_state["aquatrace_is_playing"] = False

        _playback_ticker()

    return flow_unit, str(hist_idx)
