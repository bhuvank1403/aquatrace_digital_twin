"""Sidebar controls for scenario loading, deterministic clock stepping, and unit preferences."""

from __future__ import annotations

import streamlit as st

from aquatrace.hydraulics.units import m3_per_day_to_lpm
from aquatrace.scenarios.loader import list_scenarios, load_scenario
from aquatrace.ui.state import DigitalTwinController


def render_sidebar_controls(ctrl: DigitalTwinController) -> tuple[str, str]:
    """Render sidebar controls and return `(selected_unit, history_step_idx)`."""
    with st.sidebar:
        st.header("Simulation Controls")

        avail_ids = list_scenarios()
        current_idx = avail_ids.index(ctrl.scenario_id) if ctrl.scenario_id in avail_ids else 0
        chosen_id = st.selectbox(
            "Scenario Preset",
            options=avail_ids,
            index=current_idx,
            key="sidebar_scenario_select",
        )
        if chosen_id != ctrl.scenario_id:
            if st.button("Load Selected Scenario", use_container_width=True, key="btn_load_scenario"):
                ctrl.load_new_config(load_scenario(chosen_id), fit_ml=True)
                st.rerun()
            st.caption(f"Pending switch to {chosen_id} — click Load Selected Scenario.")

        st.divider()
        st.subheader("Deterministic Clock")
        c1, c2 = st.columns(2)
        if c1.button("Step (+1)", use_container_width=True, disabled=not ctrl.session.clock.has_next()):
            ctrl.step_once()
        if c2.button("Run +10", use_container_width=True, disabled=not ctrl.session.clock.has_next()):
            ctrl.step_n(10)

        c3, c4 = st.columns(2)
        if c3.button("Run +50", use_container_width=True, disabled=not ctrl.session.clock.has_next()):
            ctrl.step_n(50)
        if c4.button("Run All", use_container_width=True, type="primary", disabled=not ctrl.session.clock.has_next()):
            ctrl.run_complete()

        c5, c6 = st.columns(2)
        if c5.button("Pause", use_container_width=True):
            ctrl.session.clock.pause()
            ctrl.is_paused = True
        if c6.button("Reset", use_container_width=True):
            ctrl.reset()

        st.metric("Clock State", ctrl.session.clock.state.value)
        st.metric(
            "Simulation Time",
            f"{ctrl.session.clock.current_time_days:.4f} / {ctrl.config.duration_days:.2f} d",
        )
        st.metric("Steps Executed", f"{len(ctrl.telemetry_frames)} / {ctrl.session.clock.total_steps}")

        st.divider()
        if len(ctrl.telemetry_frames) > 1:
            hist_idx = st.slider(
                "Inspect Step History",
                min_value=0,
                max_value=ctrl.telemetry_frames[-1].step_index,
                value=ctrl.telemetry_frames[-1].step_index,
                key="sidebar_history_slider",
            )
        elif len(ctrl.telemetry_frames) == 1:
            hist_idx = ctrl.telemetry_frames[0].step_index
        else:
            hist_idx = 0

        pt_options = [p.piezometer_id for p in ctrl.observable_context.piezometers] + [
            w.well_id for w in ctrl.observable_context.monitored_wells
        ]
        if pt_options:
            sel_pt = st.selectbox(
                "Monitored Point",
                options=pt_options,
                index=pt_options.index(ctrl.selected_point_id) if ctrl.selected_point_id in pt_options else 0,
                key="sidebar_point_select",
            )
            ctrl.selected_point_id = sel_pt

        flow_unit = st.radio(
            "Display Flow Unit",
            options=["m³/day", "L/min"],
            index=0,
            horizontal=True,
            key="sidebar_flow_unit",
        )

        st.divider()
        st.caption(
            f"Baseline Mode: `{ctrl.observable_context.baseline_mode}`\n\n"
            "Passive Streamlit reruns NEVER advance simulation time."
        )

    return flow_unit, str(hist_idx)


def format_flow_rate(rate_m3_per_day: float | None, unit: str) -> str:
    if rate_m3_per_day is None:
        return "MISSING"
    if unit == "L/min":
        return f"{m3_per_day_to_lpm(rate_m3_per_day):.2f} L/min"
    return f"{rate_m3_per_day:.2f} m³/day"
