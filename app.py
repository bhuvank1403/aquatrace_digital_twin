"""AquaTrace Digital Twin — Main Streamlit Control Room (9-Destination Workspace Routing)."""

from __future__ import annotations

import time

import streamlit as st

from aquatrace.ui.controls import is_presentation_mode, render_sidebar_controls, render_status_header
from aquatrace.ui.panels import (
    render_3d_view,
    render_configuration_view,
    render_detection_view,
    render_evaluation_view,
    render_evidence_reports_view,
    render_hidden_extraction_sandbox,
    render_operational_events_view,
    render_overview_view,
    render_recovery_monitoring_view,
    render_registered_pumping_controls,
    render_sensor_monitoring_view,
)
from aquatrace.ui.state import get_or_init_controller
from aquatrace.ui.theme import inject_global_theme_css

st.set_page_config(
    page_title="AquaTrace Digital Twin",
    page_icon="💧",
    layout="wide",
    initial_sidebar_state="expanded",
)
inject_global_theme_css()

controller = get_or_init_controller(st.session_state)
active_page, flow_unit, hist_idx_str = render_sidebar_controls(controller)

_PLAYBACK_INTERVAL_SECONDS = 0.80
_MIN_TICK_GAP_SECONDS = 0.60
is_playing_now = bool(st.session_state.get("aquatrace_is_playing", False))


@st.fragment(run_every=_PLAYBACK_INTERVAL_SECONDS if is_playing_now else None)
def _render_live_workspace_fragment() -> None:
    playing = bool(st.session_state.get("aquatrace_is_playing", False))
    page_now = str(st.session_state.get("aquatrace_active_page", active_page))
    if page_now != active_page:
        st.rerun(scope="app")

    if playing:
        skip_step = bool(st.session_state.pop("aquatrace_skip_next_tick", False))
        now_mono = time.monotonic()
        last_tick = float(st.session_state.get("aquatrace_last_tick_ts", 0.0))
        if not skip_step and (now_mono - last_tick) >= _MIN_TICK_GAP_SECONDS:
            speed = int(st.session_state.get("sidebar_playback_speed", 4))
            tick_epoch = st.session_state.get("aquatrace_play_epoch")
            advanced = controller.advance_playback_tick(speed, expected_epoch=tick_epoch)
            st.session_state["aquatrace_last_tick_ts"] = time.monotonic()
            if not advanced or not controller.session.clock.has_next():
                st.session_state["aquatrace_is_playing"] = False
                st.rerun(scope="app")
            st.session_state.pop("sidebar_hist_idx", None)

    playing = bool(st.session_state.get("aquatrace_is_playing", False))
    hist_idx = (
        -1
        if (playing or "sidebar_hist_idx" not in st.session_state)
        else int(st.session_state.get("sidebar_hist_idx", hist_idx_str))
    )

    render_status_header(controller, is_playing=playing)

    if page_now == "Overview":
        render_overview_view(controller, flow_unit, hist_idx=hist_idx)
        if not is_presentation_mode():
            with st.expander("Site & Hydraulic Configuration", expanded=False):
                render_configuration_view(controller, flow_unit)
    elif page_now == "Digital Twin":
        render_3d_view(controller, hist_idx)
    elif page_now == "Operations":
        render_registered_pumping_controls(controller, flow_unit)
    elif page_now == "Monitoring":
        render_sensor_monitoring_view(controller, flow_unit)
    elif page_now == "Fingerprints":
        render_detection_view(controller)
    elif page_now == "Events":
        render_operational_events_view(controller)
    elif page_now == "Recovery":
        render_recovery_monitoring_view(controller)
    elif page_now == "Reports":
        render_evidence_reports_view(controller)
    elif page_now == "Sandbox":
        render_hidden_extraction_sandbox(controller)
        st.divider()
        render_evaluation_view(controller)


_render_live_workspace_fragment()
