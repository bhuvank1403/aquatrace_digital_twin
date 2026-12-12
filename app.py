"""AquaTrace Digital Twin — Main Streamlit Control Room (Lazy Single-Active-View Routing)."""

from __future__ import annotations

import streamlit as st

from aquatrace.ui.controls import render_sidebar_controls, render_status_header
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
flow_unit, hist_idx_str = render_sidebar_controls(controller)
hist_idx = int(hist_idx_str)

render_status_header(controller, is_playing=bool(st.session_state.get("aquatrace_is_playing", False)))

PRIMARY_SECTIONS = [
    "Overview",
    "Digital Twin",
    "Operations",
    "Monitoring & Intelligence",
    "Simulation Sandbox",
]
MONITORING_SUBVIEWS = [
    "Piezometer Monitoring",
    "Hydraulic Fingerprints",
    "Operational Events",
    "Recovery Monitoring",
    "Evidence Reports",
]

primary_nav = st.radio(
    "Primary Navigation",
    options=PRIMARY_SECTIONS,
    horizontal=True,
    label_visibility="collapsed",
    key="aquatrace_primary_nav",
)

if primary_nav == "Overview":
    render_overview_view(controller, flow_unit)
    with st.expander("Site & Hydraulic Configuration", expanded=False):
        render_configuration_view(controller, flow_unit)
elif primary_nav == "Digital Twin":
    render_3d_view(controller, hist_idx)
elif primary_nav == "Operations":
    render_registered_pumping_controls(controller, flow_unit)
elif primary_nav == "Monitoring & Intelligence":
    monitoring_nav = st.radio(
        "Monitoring & Intelligence View",
        options=MONITORING_SUBVIEWS,
        horizontal=True,
        label_visibility="collapsed",
        key="aquatrace_monitoring_nav",
    )
    if monitoring_nav == "Piezometer Monitoring":
        render_sensor_monitoring_view(controller, flow_unit)
    elif monitoring_nav == "Hydraulic Fingerprints":
        render_detection_view(controller)
    elif monitoring_nav == "Operational Events":
        render_operational_events_view(controller)
    elif monitoring_nav == "Recovery Monitoring":
        render_recovery_monitoring_view(controller)
    elif monitoring_nav == "Evidence Reports":
        render_evidence_reports_view(controller)
elif primary_nav == "Simulation Sandbox":
    render_hidden_extraction_sandbox(controller)
    st.divider()
    render_evaluation_view(controller)
