"""Sidebar controls, scenario metadata, and persistent status shell for AquaTrace Digital Twin."""

from __future__ import annotations

import html
import time
from typing import Iterable

import streamlit as st

from aquatrace.scenarios.loader import list_scenarios, load_scenario
from aquatrace.ui.state import DigitalTwinController

WORKSPACE_NAV_ITEMS: tuple[tuple[str, str], ...] = (
    ("Overview", ":material/grid_view:"),
    ("Digital Twin", ":material/deployed_code:"),
    ("Operations", ":material/tune:"),
    ("Monitoring", ":material/monitor_heart:"),
    ("Fingerprints", ":material/fingerprint:"),
    ("Events", ":material/notifications:"),
    ("Recovery", ":material/trending_up:"),
    ("Reports", ":material/description:"),
    ("Sandbox", ":material/science:"),
)
WORKSPACE_PAGES: tuple[str, ...] = tuple(name for name, _ in WORKSPACE_NAV_ITEMS)

_PRIMARY_NAV_ITEMS: tuple[tuple[str, str, str], ...] = (
    ("Overview", "Groundwater Environment", ":material/grid_view:"),
    ("Monitoring", "Monitoring", ":material/monitor_heart:"),
    ("Reports", "Reports", ":material/description:"),
)
_ADVANCED_NAV_ITEMS: tuple[tuple[str, str], ...] = (
    ("Digital Twin", ":material/deployed_code:"),
    ("Operations", ":material/tune:"),
    ("Fingerprints", ":material/fingerprint:"),
    ("Events", ":material/notifications:"),
    ("Recovery", ":material/trending_up:"),
    ("Sandbox", ":material/science:"),
)
_ADVANCED_PAGE_SET: frozenset[str] = frozenset(name for name, _ in _ADVANCED_NAV_ITEMS)

_AQUATRACE_LOGO_SVG = (
    '<svg width="24" height="24" viewBox="0 0 28 28" fill="none" '
    'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
    '<path d="M14 2.5C14 2.5 5.5 11.4 5.5 17.5C5.5 22.1944 9.30558 26 14 26'
    'C18.6944 26 22.5 22.1944 22.5 17.5C22.5 11.4 14 2.5 14 2.5Z" '
    'stroke="#22D3EE" stroke-width="2.1" fill="rgba(34, 211, 238, 0.12)"/>'
    '<path d="M8.5 18.2C10.1 16.9 11.8 16.9 13.4 18.1C15 19.3 16.7 19.3 18.8 17.7" '
    'stroke="#22D3EE" stroke-width="1.9" stroke-linecap="round"/>'
    '</svg>'
)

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
    """Render slim persistent top header strip matching product layout."""
    clock = ctrl.session.clock
    completed_steps = len(ctrl.telemetry_frames)
    status_label = get_simulation_status_label(ctrl, is_playing=is_playing)
    info = get_operational_scenario_info(ctrl.scenario_id, ctrl.config.name)
    meta_txt = html.escape(
        f"{info['badge']} · {ctrl.scenario_id} · t = {clock.current_time_days:.4f} d "
        f"({completed_steps}/{clock.total_steps}) · {status_label}"
    )
    dot_color = "#22C55E" if status_label == "RUNNING" else ("#F59E0B" if status_label == "PAUSED" else "#22D3EE")
    pres_badge = ' · <span style="color:#38BDF8;font-weight:600;">PRESENTATION</span>' if is_presentation_mode() else ""
    st.markdown(
        f'<div class="aq-topbar-status">'
        f'<span class="aq-topbar-meta">{meta_txt}{pres_badge}</span>'
        f'<span class="aq-sim-badge" style="color:{dot_color};">'
        f'<span class="aq-sim-dot" style="background:{dot_color};"></span>SIMULATION</span>'
        f'</div>',
        unsafe_allow_html=True,
    )


def is_presentation_mode() -> bool:
    """Return True when streamlined Presentation Mode is enabled."""
    return bool(st.session_state.get("aquatrace_presentation_mode", False))


def toggle_presentation_mode() -> None:
    """Flip Presentation Mode while preserving simulation state and keeping non-blocking playback."""
    new_val = not bool(st.session_state.get("aquatrace_presentation_mode", False))
    st.session_state["aquatrace_presentation_mode"] = new_val
    st.session_state["aquatrace_skip_next_tick"] = True
    if new_val and st.session_state.get("aquatrace_active_page") in _ADVANCED_PAGE_SET:
        st.session_state["aquatrace_active_page"] = "Overview"


def _on_presentation_toggle() -> None:
    st.session_state["aquatrace_skip_next_tick"] = True
    if is_presentation_mode() and st.session_state.get("aquatrace_active_page") in _ADVANCED_PAGE_SET:
        st.session_state["aquatrace_active_page"] = "Overview"


def _select_workspace_page(page_id: str) -> None:
    st.session_state["aquatrace_active_page"] = page_id
    st.session_state["aquatrace_skip_next_tick"] = True


def clear_dynamic_ui_state() -> None:
    """Clear dynamic widget state keys on Reset, Load Scenario, or Config Apply so no stale values linger."""
    st.session_state["aquatrace_is_playing"] = False
    st.session_state["aquatrace_skip_next_tick"] = False
    st.session_state.pop("aquatrace_play_epoch", None)
    st.session_state.pop("aquatrace_last_tick_ts", None)
    st.session_state.pop("sidebar_hist_idx", None)
    st.session_state.pop("aquatrace_cmd_feedback", None)
    st.session_state.pop("aquatrace_sandbox_feedback", None)
    stale_prefixes = (
        "pump_action_",
        "pump_rate_",
        "sched_",
        "sandbox_",
        "mon_",
        "fp_",
        "ev_select_",
        "rep_ev_select_",
    )
    for key in list(st.session_state.keys()):
        if isinstance(key, str) and key.startswith(stale_prefixes):
            st.session_state.pop(key, None)


def _on_load_scenario(ctrl: DigitalTwinController) -> None:
    selected_scen = str(st.session_state.get("sidebar_scenario_select") or ctrl.scenario_id)
    clear_dynamic_ui_state()
    cfg = load_scenario(selected_scen)
    ctrl.load_new_config(cfg)


def _on_play(ctrl: DigitalTwinController) -> None:
    clock = ctrl.session.clock
    steps_per_tick = int(st.session_state.get("sidebar_playback_speed", 4))
    ctrl.is_paused = False
    st.session_state["aquatrace_is_playing"] = True
    st.session_state["aquatrace_play_epoch"] = ctrl.lifecycle_epoch
    st.session_state["aquatrace_skip_next_tick"] = True
    st.session_state["aquatrace_last_tick_ts"] = time.monotonic()
    if clock.has_next():
        ctrl.step_n(steps_per_tick, allow_async_ml=True)
        st.session_state.pop("sidebar_hist_idx", None)
    if not clock.has_next():
        st.session_state["aquatrace_is_playing"] = False


def _on_pause(ctrl: DigitalTwinController) -> None:
    ctrl.is_paused = True
    st.session_state["aquatrace_is_playing"] = False
    st.session_state["aquatrace_skip_next_tick"] = False


def _on_step_once(ctrl: DigitalTwinController) -> None:
    st.session_state["aquatrace_is_playing"] = False
    st.session_state["aquatrace_skip_next_tick"] = False
    ctrl.step_once(allow_async_ml=True)
    st.session_state.pop("sidebar_hist_idx", None)


def _on_reset(ctrl: DigitalTwinController) -> None:
    clear_dynamic_ui_state()
    ctrl.reset()


def _on_step_batch(ctrl: DigitalTwinController, n_steps: int | None) -> None:
    st.session_state["aquatrace_is_playing"] = False
    st.session_state["aquatrace_skip_next_tick"] = False
    if n_steps is None:
        ctrl.run_complete()
    else:
        ctrl.step_n(int(n_steps), allow_async_ml=True)
    st.session_state.pop("sidebar_hist_idx", None)


def _on_playback_speed_change() -> None:
    st.session_state["aquatrace_skip_next_tick"] = True


def render_sidebar_controls(ctrl: DigitalTwinController) -> tuple[str, str, str]:
    """Render brand lockup, simplified WORKSPACE navigation rail, Presentation Mode toggle, and simulation controls."""
    if "aquatrace_is_playing" not in st.session_state:
        st.session_state["aquatrace_is_playing"] = False
    if "aquatrace_presentation_mode" not in st.session_state:
        st.session_state["aquatrace_presentation_mode"] = False
    if st.session_state.get("aquatrace_active_page") not in WORKSPACE_PAGES:
        st.session_state["aquatrace_active_page"] = "Overview"
    active_page: str = str(st.session_state["aquatrace_active_page"])
    pres_mode = is_presentation_mode()

    with st.sidebar:
        st.markdown(
            f'<div class="aq-topbar-brand">{_AQUATRACE_LOGO_SVG}'
            f'<span class="aq-brand-title">AQUATRACE</span></div>',
            unsafe_allow_html=True,
        )

        st.toggle(
            "Presentation Mode",
            key="aquatrace_presentation_mode",
            on_change=_on_presentation_toggle,
            help="Expand the 3D groundwater environment and hide advanced technical menus for clear project demonstrations.",
        )

        with st.container(border=True):
            st.markdown('<div class="aq-workspace-label">WORKSPACE</div>', unsafe_allow_html=True)
            for page_id, display_label, icon_name in _PRIMARY_NAV_ITEMS:
                st.button(
                    display_label,
                    icon=icon_name,
                    type="primary" if active_page == page_id else "secondary",
                    width="stretch",
                    key=f"nav_btn_{page_id}",
                    on_click=_select_workspace_page,
                    args=(page_id,),
                )
            if not pres_mode:
                with st.expander("Advanced Analysis", expanded=(active_page in _ADVANCED_PAGE_SET)):
                    for page_id, icon_name in _ADVANCED_NAV_ITEMS:
                        st.button(
                            page_id,
                            icon=icon_name,
                            type="primary" if active_page == page_id else "secondary",
                            width="stretch",
                            key=f"nav_btn_{page_id}",
                            on_click=_select_workspace_page,
                            args=(page_id,),
                        )

        scenarios: Iterable[str] = list_scenarios()
        scenario_list = list(scenarios)
        current_idx = scenario_list.index(ctrl.scenario_id) if ctrl.scenario_id in scenario_list else 0
        clock = ctrl.session.clock
        status_label = get_simulation_status_label(ctrl, bool(st.session_state["aquatrace_is_playing"]))

        # Constant expander label preserves widget identity across status/time updates so controls stay open during Play.
        with st.expander("Simulation Controls", expanded=True):
            st.caption(
                f"**{ctrl.scenario_id}** · **{status_label}** · "
                f"`{clock.current_time_days:.4f} d` ({len(ctrl.telemetry_frames)}/{clock.total_steps})"
            )
            st.selectbox(
                "Scenario Preset (S01–S14)",
                options=scenario_list,
                index=current_idx,
                format_func=lambda sid: get_operational_scenario_info(sid)["title"],
                key="sidebar_scenario_select",
                label_visibility="collapsed",
                help="Select a synthetic benchmark scenario (S13: two-aquifer baseline, S14: two-aquifer hidden extraction), then click Load Scenario.",
            )
            st.button(
                "Load Scenario",
                width="stretch",
                key="btn_load_scenario",
                on_click=_on_load_scenario,
                args=(ctrl,),
                help="Initialize the chosen preset, clear previous run history, and reset simulation time to t = 0.",
            )

            p1, p2 = st.columns(2)
            p1.button(
                "Play",
                type="primary",
                width="stretch",
                disabled=bool(st.session_state["aquatrace_is_playing"]) or not clock.has_next(),
                key="btn_play",
                on_click=_on_play,
                args=(ctrl,),
                help="Start continuous automatic simulation stepping across all workspaces.",
            )
            p2.button(
                "Pause",
                width="stretch",
                key="btn_pause",
                on_click=_on_pause,
                args=(ctrl,),
                help="Pause automatic stepping while preserving current time and recorded history.",
            )
            c1, c2 = st.columns(2)
            c1.button(
                "Step (+1)",
                width="stretch",
                disabled=not clock.has_next(),
                key="btn_step_once",
                on_click=_on_step_once,
                args=(ctrl,),
                help="Advance simulation by exactly one deterministic physical timestep.",
            )
            c2.button(
                "Reset",
                width="stretch",
                key="btn_reset_sim",
                on_click=_on_reset,
                args=(ctrl,),
                help="Reset simulation clock, telemetry, and derived detections back to t = 0 for the current scenario.",
            )

            st.slider(
                "Playback Speed (steps / tick)",
                min_value=1,
                max_value=20,
                value=4,
                step=1,
                key="sidebar_playback_speed",
                on_change=_on_playback_speed_change,
                help="Controls how many physical timesteps advance per automatic playback tick (does not alter physics timestep dt).",
            )

        if not pres_mode:
            with st.expander("Batch & Display Options", expanded=False):
                b1, b2, b3 = st.columns(3)
                b1.button(
                    "Run +10",
                    width="stretch",
                    disabled=not clock.has_next(),
                    key="btn_run_10",
                    on_click=_on_step_batch,
                    args=(ctrl, 10),
                    help="Advance 10 deterministic timesteps.",
                )
                b2.button(
                    "Run +50",
                    width="stretch",
                    disabled=not clock.has_next(),
                    key="btn_run_50",
                    on_click=_on_step_batch,
                    args=(ctrl, 50),
                    help="Advance 50 deterministic timesteps.",
                )
                b3.button(
                    "Run All",
                    width="stretch",
                    disabled=not clock.has_next(),
                    key="btn_run_all",
                    on_click=_on_step_batch,
                    args=(ctrl, None),
                    help="Run remaining steps through scenario end duration.",
                )

                point_ids = [p.piezometer_id for p in ctrl.observable_context.piezometers]
                pt_idx = point_ids.index(ctrl.selected_point_id) if ctrl.selected_point_id in point_ids else 0
                ctrl.selected_point_id = st.selectbox(
                    "Selected Piezometer",
                    options=point_ids,
                    index=pt_idx,
                    key="sidebar_point_select",
                    help="Primary piezometer highlighted across Monitoring, Fingerprints, and Recovery views.",
                )

                flow_unit = st.radio(
                    "Flow Rate Display Unit",
                    options=["m3/d", "L/min", "m3/h"],
                    index=0,
                    horizontal=True,
                    key="sidebar_flow_unit",
                    help="Display unit for flow summaries (internal solver always uses canonical m3/d).",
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
                        help="Inspect historical already-computed simulation steps in 3D without rewinding the clock.",
                    )
        else:
            flow_unit = str(st.session_state.get("sidebar_flow_unit", "m3/d"))
            hist_idx = max(len(ctrl.telemetry_frames) - 1, 0)

    return active_page, flow_unit, str(hist_idx)
