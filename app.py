"""AquaTrace Digital Twin — Main Streamlit Control Room."""

from __future__ import annotations

import streamlit as st

from aquatrace.ui.controls import render_sidebar_controls
from aquatrace.ui.panels import (
    render_3d_view,
    render_configuration_view,
    render_detection_view,
    render_evaluation_view,
    render_overview_view,
    render_sensor_monitoring_view,
)
from aquatrace.ui.state import get_or_init_controller

st.set_page_config(
    page_title="AquaTrace Digital Twin",
    page_icon="💧",
    layout="wide",
)

st.title("AquaTrace Digital Twin")
st.caption(
    "Python-Only Confined-Aquifer Groundwater Simulation & Explainable Extraction Monitoring "
    "(Independent synthetic demonstration; hardware excluded)"
)

controller = get_or_init_controller(st.session_state)
flow_unit, hist_idx_str = render_sidebar_controls(controller)
hist_idx = int(hist_idx_str)

tabs = st.tabs(
    [
        "1. Overview",
        "2. Simulation Configuration",
        "3. 3D Aquifer Visualization",
        "4. Sensor Monitoring",
        "5. Extraction Detection",
        "6. Evaluation and Reporting",
    ]
)

with tabs[0]:
    render_overview_view(controller, flow_unit)
with tabs[1]:
    render_configuration_view(controller, flow_unit)
with tabs[2]:
    render_3d_view(controller, hist_idx)
with tabs[3]:
    render_sensor_monitoring_view(controller, flow_unit)
with tabs[4]:
    render_detection_view(controller)
with tabs[5]:
    render_evaluation_view(controller)
