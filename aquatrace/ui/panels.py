"""Six dedicated Streamlit control-room views honoring strict operational vs truth isolation."""

from __future__ import annotations

import html
import math

import pandas as pd
import streamlit as st

from aquatrace.evaluation.exporter import (
    export_operational_event_csv,
    export_operational_event_json,
    export_operational_event_markdown,
    export_report_json,
    export_timeseries_csv,
    serialize_scenario_json,
)
from aquatrace.evaluation.metrics import build_timeseries_dataframe
from aquatrace.hydraulics.units import lpm_to_m3_per_day
from aquatrace.schemas.aquifer import AquiferConfig, PrescribedBackgroundTrend
from aquatrace.schemas.detection import DetectionState, SegmentedEventState
from aquatrace.schemas.telemetry import ChannelStatus
from aquatrace.schemas.wells import PumpingStepEvent, VirtualSensorConfig, WellConfig
from aquatrace.simulation.observable import evaluate_operational_hydraulic_field
from aquatrace.ui.charts import (
    build_drawdown_comparison_figure,
    build_fingerprint_figure,
    build_flow_telemetry_figure,
    build_head_comparison_figure,
    build_live_pz_trend_figure,
    build_multi_pz_head_comparison_figure,
    build_multi_pz_residual_comparison_figure,
    build_operational_event_timeline_figure,
    build_operational_monitoring_map,
    build_recovery_figure,
    build_residual_uncertainty_figure,
    build_standardized_residual_figure,
)
from aquatrace.ui.components import (
    StatusTone,
    render_empty_state,
    render_kpi_row,
    render_metadata_grid,
    render_page_header,
    render_persistent_plotly_chart,
    render_section_heading,
    render_well_card_header,
    status_pill_html,
)
from aquatrace.ui.controls import (
    clear_dynamic_ui_state,
    format_flow_rate,
    get_simulation_status_label,
    is_presentation_mode,
    toggle_presentation_mode,
)
from aquatrace.ui.plot_3d import build_aquifer_3d_figure
from aquatrace.ui.state import DigitalTwinController

_DEMO_MAX_RATE_M3_PER_DAY = 5000.0


def _observable_dataframe(ctrl: DigitalTwinController) -> pd.DataFrame:
    return ctrl.get_observable_timeseries_df(ctrl.selected_point_id)


def _open_digital_twin_page() -> None:
    st.session_state["aquatrace_active_page"] = "Digital Twin"
    st.session_state["aquatrace_skip_next_tick"] = True


def _resolve_3d_fields(ctrl: DigitalTwinController, solved_aqs, mode: str, step_idx: int) -> dict:
    """Resolve per-aquifer hydraulic fields for stepped history or baseline H0 equilibrium at t = 0."""
    fields = {}
    if ctrl.telemetry_frames and 0 <= step_idx < len(ctrl.telemetry_frames):
        for aq in solved_aqs:
            snap = ctrl.get_3d_field(step_idx, mode, aquifer_id=aq.aquifer_id)
            if snap is not None:
                fields[aq.aquifer_id] = snap
        return fields
    for aq in solved_aqs:
        fields[aq.aquifer_id] = evaluate_operational_hydraulic_field(
            ctrl.observable_context,
            [],
            0.0,
            0,
            aquifer_id=aq.aquifer_id,
        )
    return fields


def _friendly_recovery_label(latest_rec, has_telemetry: bool) -> str:
    if latest_rec is None:
        return "Standby (t = 0)" if not has_telemetry else "Monitoring"
    phase = latest_rec.phase.value
    if phase in ("RESTING", "PRE_PUMPING", "NOT_RECOVERING"):
        return "Monitoring" if has_telemetry else "Standby (t = 0)"
    if phase in ("ACTIVE_DRAWDOWN", "PUMPING"):
        return "Active Drawdown"
    if phase == "RECOVERING":
        if latest_rec.recovery_percentage is not None:
            return f"Recovering ({latest_rec.recovery_percentage:.0f}%)"
        return "Recovering"
    if phase == "RECOVERED":
        return "Recovered"
    return phase.replace("_", " ").title()


def _select_ov_well(well_id: str, state_key: str) -> None:
    st.session_state[state_key] = well_id
    st.session_state["aquatrace_skip_next_tick"] = True


def _pump_display_alias(idx: int, label: str, aquifer_id: str) -> tuple[str, str]:
    letter = chr(ord("A") + idx) if idx < 26 else str(idx + 1)
    aq_short = "Shallow Aquifer" if "shallow" in aquifer_id.lower() else ("Deep Aquifer" if "deep" in aquifer_id.lower() else aquifer_id)
    return f"Pump {letter}", aq_short


def render_overview_view(ctrl: DigitalTwinController, flow_unit: str, hist_idx: int = -1) -> None:
    """Simplified presentation-first dashboard: Top 75% 3D Environment + 25% Pump Controls; Bottom Live Monitoring."""
    solved_aqs = ctrl.observable_context.aquifer.get_solved_aquifers()
    n_aquifers = len(solved_aqs)

    if n_aquifers == 1:
        env_subtitle = "Single-aquifer monitoring environment"
    elif n_aquifers == 2:
        env_subtitle = "Two-aquifer monitoring environment"
    else:
        env_subtitle = f"{n_aquifers}-aquifer monitoring environment"

    sim_status = get_simulation_status_label(ctrl, is_playing=bool(st.session_state.get("aquatrace_is_playing", False)))
    t_now = ctrl.session.clock.current_time_days
    overview_sub = f"{env_subtitle} · Interactive 3D Digital Twin · Live Monitoring (Simulated)"

    st.markdown(
        f'<div style="margin-bottom:6px;">'
        f'<div class="aq-page-heading">Groundwater Monitoring Environment</div>'
        f'<div class="aq-subtitle">{html.escape(overview_sub)}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    step_i = hist_idx if (0 <= hist_idx < len(ctrl.telemetry_frames)) else (len(ctrl.telemetry_frames) - 1)
    aquifer_fields = _resolve_3d_fields(ctrl, solved_aqs, "operational", step_i)

    latest_tel = ctrl.telemetry_frames[step_i] if 0 <= step_i < len(ctrl.telemetry_frames) else None
    latest_res = ctrl.residual_frames[step_i] if 0 <= step_i < len(ctrl.residual_frames) else None
    latest_det = ctrl.detection_frames[step_i] if 0 <= step_i < len(ctrl.detection_frames) else None
    recon_wells = ctrl.reconstructed_well_history[step_i] if 0 <= step_i < len(ctrl.reconstructed_well_history) else None
    pump_states = ctrl.get_registered_pump_states()

    well_ids = [str(ps["well_id"]) for ps in pump_states]
    selected_well_key = f"ov_selected_well_{ctrl.scenario_id}"
    selected_well_id = st.session_state.get(selected_well_key)
    if selected_well_id not in well_ids:
        selected_well_id = well_ids[0] if well_ids else None
        if selected_well_id is not None:
            st.session_state[selected_well_key] = selected_well_id

    # --- TOP SECTION: ~75% 3D Digital Twin (Left) | ~25% Pump Controls (Right) ---
    main_3d_col, main_pump_col = st.columns([3.0, 1.05], gap="medium")

    with main_pump_col:
        with st.container(border=True):
            st.markdown(
                '<div class="aq-panel-section-title" style="font-size:17px;padding-bottom:8px;'
                'border-bottom:1px solid #1b2d52;margin-bottom:8px;">💧 Pump Controls</div>'
                '<span class="aq-pump-list-marker"></span>',
                unsafe_allow_html=True,
            )
            cmd_fb = st.session_state.pop("aquatrace_cmd_feedback", None)
            if cmd_fb:
                st.success(cmd_fb)

            if not pump_states:
                st.caption("No registered borewells configured.")
            else:
                # Selectable Pump A, Pump B, Pump C rows (strictly registered wells — never hidden Layer A wells)
                alias_map: dict[str, tuple[str, str]] = {}
                with st.container():
                    for idx_w, ps in enumerate(pump_states):
                        w_id = str(ps["well_id"])
                        w_aq = str(ps.get("aquifer_layer_id") or ctrl.observable_context.aquifer.default_aquifer_id)
                        p_name, aq_short = _pump_display_alias(idx_w, str(ps.get("label", w_id)), w_aq)
                        alias_map[w_id] = (p_name, aq_short)

                        op_st = str(ps.get("operational_status", "INITIALIZED"))
                        if op_st == "CONFIRMED_PUMPING":
                            badge_txt = "🟢 ON"
                        elif op_st == "PENDING_COMMAND":
                            badge_txt = "⏳ PENDING"
                        elif op_st == "UNAVAILABLE_TELEMETRY":
                            badge_txt = "⚠ N/A"
                        elif op_st == "CONFIRMED_INACTIVE":
                            badge_txt = "⚪ OFF"
                        else:
                            badge_txt = "🟢 ON" if bool(ps.get("is_on", False)) else "⚪ OFF"

                        aq_tag = "Shallow" if "shallow" in aq_short.lower() else "Deep"
                        is_sel = w_id == selected_well_id
                        st.button(
                            f"{p_name} ({aq_tag})   {badge_txt}",
                            type="primary" if is_sel else "secondary",
                            width="stretch",
                            key=f"btn_select_pump_{ctrl.scenario_id}_{w_id}",
                            on_click=_select_ov_well,
                            args=(w_id, selected_well_key),
                            help=f"Select {p_name} ({ps['label']}) to highlight in 3D and control ON/OFF state.",
                        )

                sel_ps = next(ps for ps in pump_states if str(ps["well_id"]) == selected_well_id)
                sel_name, sel_aq_short = alias_map[str(selected_well_id)]
                req_rate = float(sel_ps.get("target_rate_m3_per_day") or 0.0)
                meas_flow = sel_ps.get("latest_measured_flow_m3_per_day")
                flow_str = format_flow_rate(float(meas_flow), flow_unit) if meas_flow is not None else ("Standby (t = 0)" if latest_tel is None else "Unavailable")

                default_rate = req_rate if req_rate > 0.0 else 180.0
                ov_rate = st.number_input(
                    f"{sel_name} Target Flow (m³/day)",
                    min_value=0.0,
                    max_value=_DEMO_MAX_RATE_M3_PER_DAY,
                    value=float(min(max(default_rate, 0.0), _DEMO_MAX_RATE_M3_PER_DAY)),
                    step=20.0,
                    key=f"pump_rate_ov_{ctrl.scenario_id}_{selected_well_id}",
                )

                has_next = ctrl.session.clock.has_next()
                st.markdown('<span class="aq-pump-acts-marker"></span>', unsafe_allow_html=True)
                b_on, b_off = st.columns(2)
                if b_on.button(
                    "▶ Turn ON",
                    type="primary",
                    width="stretch",
                    disabled=not has_next,
                    key=f"btn_ov_pump_on_{ctrl.scenario_id}_{selected_well_id}",
                ):
                    try:
                        if not math.isfinite(ov_rate) or ov_rate <= 0.0:
                            raise ValueError("Turning pump ON requires a flow rate > 0 m³/day.")
                        res = ctrl.set_well_pump_state(
                            str(selected_well_id),
                            is_on=True,
                            rate_m3_per_day=float(ov_rate),
                            override_future_events=True,
                            max_rate_m3_per_day=_DEMO_MAX_RATE_M3_PER_DAY,
                        )
                        st.session_state["aquatrace_cmd_feedback"] = (
                            f"{sel_name} set ON @ {float(res['target_rate_m3_per_day']):.0f} m³/day "
                            f"(effective at next step t = {float(res['applied_at_sim_time_days']):.3f} d)."
                        )
                        st.session_state["aquatrace_skip_next_tick"] = True
                        st.rerun()
                    except (ValueError, RuntimeError) as exc:
                        st.error(str(exc))

                if b_off.button(
                    "■ Turn OFF",
                    type="secondary",
                    width="stretch",
                    disabled=not has_next,
                    key=f"btn_ov_pump_off_{ctrl.scenario_id}_{selected_well_id}",
                ):
                    try:
                        res = ctrl.set_well_pump_state(
                            str(selected_well_id),
                            is_on=False,
                            rate_m3_per_day=0.0,
                            override_future_events=True,
                            max_rate_m3_per_day=_DEMO_MAX_RATE_M3_PER_DAY,
                        )
                        st.session_state["aquatrace_cmd_feedback"] = (
                            f"{sel_name} set OFF "
                            f"(effective at next step t = {float(res['applied_at_sim_time_days']):.3f} d)."
                        )
                        st.session_state["aquatrace_skip_next_tick"] = True
                        st.rerun()
                    except (ValueError, RuntimeError) as exc:
                        st.error(str(exc))

                if sel_ps.get("command_pending"):
                    st.caption("Pending: takes effect on next Play or Step (+1) timestep.")

                st.markdown(
                    f'<div class="aq-flow-readout-box">'
                    f'<div class="aq-live-k">〰 Pump Flow Rate ({html.escape(sel_name)} · {html.escape(sel_aq_short)})</div>'
                    f'<div class="aq-flow-readout-val">{html.escape(flow_str)}</div>'
                    f'<div class="aq-live-k" style="margin-top:2px;">Simulated pump flow telemetry</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

    with main_3d_col:
        with st.container(border=True):
            st.markdown(
                '<div class="aq-twin-frame-header">'
                '<span class="aq-twin-frame-title">Subsurface Digital Twin</span>'
                '<span class="aq-twin-frame-meta">Two Confined Aquifers · Active Groundwater Flow &amp; Drawdown</span>'
                '</div>',
                unsafe_allow_html=True,
            )

            fig_overview = build_aquifer_3d_figure(
                field=next(iter(aquifer_fields.values()), None),
                mode="operational",
                observable_context=ctrl.observable_context,
                truth_config=None,
                show_darcy_flux=True,
                strata_opacity=0.38,
                aquifer_fields=aquifer_fields,
                camera_preset="default",
                view_style="cutaway",
                show_layer_labels=True,
                uirevision_key=f"overview_twin:{ctrl.scenario_id}",
                latest_telemetry=latest_tel,
                latest_residuals=latest_res,
                latest_detections=latest_det,
                reconstructed_wells=recon_wells,
                pump_states=pump_states,
                height=395,
                show_title=False,
                paper_bgcolor="#0b1731",
                scene_bgcolor="#0b1731",
                highlight_well_id=selected_well_id,
                flow_step_phase=max(step_i, 0),
                simplify_legend=True,
                show_colorbar=False,
            )
            render_persistent_plotly_chart(fig_overview, key="overview_subsurface_3d", height=395)

    # --- BOTTOM SECTION: Full-Width Live Monitoring ---
    with st.container(border=True):
        st.markdown(
            '<div class="aq-twin-frame-header aq-live-mon-marker">'
            '<span class="aq-twin-frame-title">Live Monitoring</span>'
            '<span class="aq-twin-frame-meta">Simulated piezometer observations &amp; aquifer recovery status</span>'
            '</div>',
            unsafe_allow_html=True,
        )
        pzs = ctrl.observable_context.piezometers
        if not pzs:
            st.caption("No observation piezometers configured.")
        else:
            pz_ids = [p.piezometer_id for p in pzs]
            pz_labels = {p.piezometer_id: p.label for p in pzs}
            pz_idx = pz_ids.index(ctrl.selected_point_id) if ctrl.selected_point_id in pz_ids else 0

            c_pz, c_trend, c_depl, c_rec = st.columns([1.22, 1.85, 0.98, 1.0], gap="medium")

            with c_pz:
                pt_id = st.selectbox(
                    "Observation Piezometer",
                    options=pz_ids,
                    index=pz_idx,
                    format_func=lambda pid: pz_labels.get(pid, pid),
                    key=f"ov_pz_select_{ctrl.scenario_id}",
                    label_visibility="collapsed",
                )
                ctrl.selected_point_id = pt_id

                pz_obj = next(p for p in pzs if p.piezometer_id == pt_id)
                pz_aq_id = pz_obj.aquifer_layer_id or ctrl.observable_context.aquifer.default_aquifer_id
                solved_aq = next((a for a in solved_aqs if a.aquifer_id == pz_aq_id), solved_aqs[0])
                latest_rec = ctrl.recovery_frames[step_i].get(pt_id) if (0 <= step_i < len(ctrl.recovery_frames)) else None

                meas_pz = latest_tel.measurements.get(pt_id) if latest_tel else None
                obs_head_val = (
                    float(meas_pz.measured_head_m)
                    if (meas_pz and meas_pz.channel_validity.water_level == ChannelStatus.VALID and meas_pz.measured_head_m is not None)
                    else None
                )
                ref_head_val = (
                    float(latest_rec.pre_pumping_baseline_head_m)
                    if (latest_rec and latest_rec.pre_pumping_baseline_head_m is not None)
                    else float(solved_aq.initial_head_m if solved_aq.initial_head_m is not None else ctrl.observable_context.aquifer.initial_head_m)
                )

                obs_lvl_str = f"{obs_head_val:.2f} m" if obs_head_val is not None else ("Standby (t = 0)" if latest_tel is None else "Unavailable")
                if obs_head_val is not None:
                    delta_h = obs_head_val - ref_head_val
                    delta_str = f"{delta_h:+.2f} m"
                    delta_col = "#22C55E" if delta_h >= 0.0 else "#38BDF8"
                else:
                    delta_h = None
                    delta_str = "0.00 m" if latest_tel is None else "Unavailable"
                    delta_col = "#94A3B8"

                # Compact multi-location piezometer summary strip (all monitored locations at a glance)
                pz_mini_items = []
                for p_item in pzs:
                    p_m = latest_tel.measurements.get(p_item.piezometer_id) if latest_tel else None
                    if p_m and p_m.channel_validity.water_level == ChannelStatus.VALID and p_m.measured_head_m is not None:
                        p_val = f"{p_m.measured_head_m:.2f} m"
                    else:
                        p_val = "t = 0" if latest_tel is None else "N/A"
                    p_short = p_item.piezometer_id.upper().replace("_", "-")
                    pz_mini_items.append(
                        f'<span class="aq-pz-chip"><b>{html.escape(p_short)}:</b> {html.escape(p_val)}</span>'
                    )

                st.markdown(
                    f'<div class="aq-mon-hero-card">'
                    f'<div class="aq-live-k">Piezometer {html.escape(pz_labels.get(pt_id, pt_id))} (Simulated)</div>'
                    f'<div class="aq-mon-hero-val">{html.escape(obs_lvl_str)}</div>'
                    f'<div class="aq-live-k">Ref: {ref_head_val:.2f} m &nbsp;|&nbsp; '
                    f'<span style="color:{delta_col};font-weight:600;">Δ: {html.escape(delta_str)}</span></div>'
                    f'<div class="aq-pz-chip-row">{"".join(pz_mini_items)}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

            with c_trend:
                df_live = ctrl.get_observable_timeseries_df(pt_id)
                if not df_live.empty and 0 <= step_i < len(ctrl.telemetry_frames) - 1:
                    t_cut = ctrl.telemetry_frames[step_i].timestamp_days
                    df_live = df_live[df_live["timestamp_days"] <= t_cut + 1e-12]
                fig_trend = build_live_pz_trend_figure(
                    df_live,
                    pt_id,
                    baseline_head_m=ref_head_val,
                    uirevision=f"ov_live:{ctrl.scenario_id}:{pt_id}",
                    height=138,
                )
                render_persistent_plotly_chart(fig_trend, key="overview_live_trend", height=138)

            with c_depl:
                active_pumps_cnt = sum(1 for ps in pump_states if ps.get("operational_status") == "CONFIRMED_PUMPING")
                total_pumps_cnt = len(pump_states)
                pump_summary_col = "#22C55E" if active_pumps_cnt > 0 else "#94A3B8"
                st.markdown(
                    f'<div class="aq-mon-stat-card">'
                    f'<div class="aq-live-k">Groundwater Depletion</div>'
                    f'<div class="aq-mon-stat-val" style="color:{delta_col};">{html.escape(delta_str)}</div>'
                    f'<div class="aq-live-k" style="margin-top:8px;">Active Pumps</div>'
                    f'<div style="font-size:14px;font-weight:600;color:{pump_summary_col};">{active_pumps_cnt} / {total_pumps_cnt} ON</div>'
                    f'<div class="aq-live-k" style="margin-top:6px;">Simulated readings (not hardware)</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

            with c_rec:
                rec_str = _friendly_recovery_label(latest_rec, latest_tel is not None)
                rem_dd_str = (
                    f"{latest_rec.remaining_drawdown_m:.2f} m"
                    if (latest_rec and latest_rec.remaining_drawdown_m is not None)
                    else ("0.00 m" if latest_tel is None else "Unavailable")
                )
                ring_cls = "drawdown" if ("Drawdown" in rec_str) else ("idle" if latest_tel is None else "")
                rec_col = "#5cf09a" if ("Recover" in rec_str) else ("#f5b83d" if "Drawdown" in rec_str else "#cfe0ff")
                st.markdown(
                    f'<div class="aq-mon-stat-card">'
                    f'<div class="aq-live-k">Recovery Status</div>'
                    f'<div class="aq-rec-row">'
                    f'<svg class="aq-rec-ring {ring_cls}" viewBox="0 0 68 68">'
                    f'<circle cx="34" cy="34" r="24" stroke="#13264a"/>'
                    f'<circle class="arc" cx="34" cy="34" r="24"/>'
                    f'</svg>'
                    f'<div>'
                    f'<div style="font-size:18px;font-weight:700;color:{rec_col};line-height:1.15;">{html.escape(rec_str)}</div>'
                    f'<div class="aq-live-k" style="margin-top:4px;">Remaining: {html.escape(rem_dd_str)}</div>'
                    f'</div></div>'
                    f'<div class="aq-live-k" style="margin-top:8px;">Sim. time: {t_now:.3f} d</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )


def render_configuration_view(ctrl: DigitalTwinController, flow_unit: str) -> None:
    st.subheader("Simulation & Aquifer Configuration")
    st.caption("Parameter changes take effect cleanly upon clicking **Apply Configuration & Reset Simulation**.")
    cfg_fb = st.session_state.pop("aquatrace_config_feedback", None)
    if cfg_fb:
        st.success(cfg_fb)

    cfg = ctrl.config.model_copy(deep=True)
    with st.form("sim_config_form"):
        col_a, col_b = st.columns(2)
        with col_a:
            st.markdown("#### Confined Aquifer Parameters")
            t_val = st.number_input("Transmissivity T (m²/day)", min_value=1.0, max_value=5000.0, value=float(cfg.aquifer.transmissivity_m2_per_day))
            s_val = st.number_input("Storativity S (-)", min_value=1e-6, max_value=0.99, value=float(cfg.aquifer.storativity), format="%.6f")
            h0_val = st.number_input("Initial Hydraulic Head H0 (m)", min_value=1.0, max_value=500.0, value=float(cfg.aquifer.initial_head_m))
            b_val = st.number_input("Aquifer Thickness b (m)", min_value=1.0, max_value=500.0, value=float(cfg.aquifer.thickness_m))
            porosity = st.number_input("Optional Effective Porosity n_e (0 = disabled)", min_value=0.0, max_value=1.0, value=float(cfg.aquifer.effective_porosity or 0.0), step=0.05)

        with col_b:
            st.markdown("#### Simulation Timing & Baseline Mode")
            seed_val = st.number_input("Random Seed", min_value=0, max_value=999999, value=int(cfg.random_seed), step=1)
            dur_val = st.number_input("Simulation Duration (days)", min_value=0.1, max_value=30.0, value=float(cfg.duration_days), step=0.25)
            baseline_mode = st.selectbox(
                "Detector Baseline Mode",
                options=["configured_initial_head", "measured_pre_pumping"],
                index=0 if cfg.baseline_mode == "configured_initial_head" else 1,
                help="Explicit selection: configured H0 prior vs causal measured resting average.",
            )
            bg_mode = st.selectbox(
                "Prescribed Background Trend (Non-Recharge)",
                options=["none", "linear", "sinusoidal"],
                index=["none", "linear", "sinusoidal"].index(cfg.background_trend.mode),
            )
            bg_rate = st.number_input("Linear Background Rate (m/day)", value=float(cfg.background_trend.linear_rate_m_per_day), step=0.05)

        st.markdown("#### Monitored & Hidden Simulation Wells (Layer A Setup)")
        new_wells: list[WellConfig] = []
        for idx, w in enumerate(cfg.wells):
            with st.expander(f"Well `{w.well_id}` ({'Registered/Monitored' if w.monitored else 'HIDDEN Layer A Simulation Well'})", expanded=idx < 2):
                wc1, wc2, wc3, wc4 = st.columns(4)
                wx = wc1.number_input(f"X (m)##{w.well_id}", value=float(w.x_m))
                wy = wc2.number_input(f"Y (m)##{w.well_id}", value=float(w.y_m))
                default_q = w.schedule[0].rate_m3_per_day if w.schedule else 0.0
                if flow_unit == "L/min":
                    q_in = wc3.number_input(f"Primary Rate (L/min)##{w.well_id}", min_value=0.0, value=float(default_q * 1000.0 / 1440.0))
                    q_m3d = lpm_to_m3_per_day(q_in)
                else:
                    q_m3d = wc3.number_input(f"Primary Rate (m³/day)##{w.well_id}", min_value=0.0, value=float(default_q))
                raw_t_start = float(w.schedule[0].time_days if w.schedule else 0.1)
                t_start = wc4.number_input(
                    f"Start Time (d)##{w.well_id}",
                    min_value=0.0,
                    max_value=max(0.1, float(dur_val)),
                    value=min(max(0.1, float(dur_val)), max(0.0, raw_t_start)),
                )

                w_copy = w.model_copy(deep=True)
                w_copy.x_m = wx
                w_copy.y_m = wy
                if len(w_copy.schedule) <= 1:
                    w_copy.schedule = [PumpingStepEvent(time_days=t_start, rate_m3_per_day=q_m3d)] if q_m3d > 0 else []
                else:
                    w_copy.schedule[0] = PumpingStepEvent(time_days=t_start, rate_m3_per_day=q_m3d)
                new_wells.append(w_copy)

        st.markdown("#### Piezometer Sensor Quality Settings")
        pz0 = cfg.piezometers[0].model_copy(deep=True)
        pc1, pc2, pc3 = st.columns(3)
        pz0.faults.noise_std = pc1.number_input("Piezometer Noise Std (m)", min_value=0.0, max_value=1.0, value=float(pz0.faults.noise_std), format="%.4f")
        pz0.faults.bias = pc2.number_input("Sensor Bias (m)", min_value=-5.0, max_value=5.0, value=float(pz0.faults.bias))
        pz0.faults.drift_per_day = pc3.number_input("Linear Drift (m/day)", min_value=-5.0, max_value=5.0, value=float(pz0.faults.drift_per_day))
        cfg.piezometers[0] = pz0

        submitted = st.form_submit_button("Apply Configuration & Reset Simulation", type="primary")
        if submitted:
            updated_solved = []
            def_id = cfg.aquifer.default_aquifer_id
            for aq_layer in cfg.aquifer.solved_aquifers:
                if aq_layer.aquifer_id == def_id:
                    updated_solved.append(
                        aq_layer.model_copy(
                            update={
                                "transmissivity_m2_per_day": t_val,
                                "storativity": s_val,
                                "initial_head_m": h0_val,
                                "effective_porosity": (porosity if porosity > 0.0 else None),
                            }
                        )
                    )
                else:
                    updated_solved.append(aq_layer.model_copy(deep=True))
            cfg.aquifer = cfg.aquifer.model_copy(
                update={
                    "transmissivity_m2_per_day": t_val,
                    "storativity": s_val,
                    "initial_head_m": h0_val,
                    "thickness_m": b_val,
                    "effective_porosity": (porosity if porosity > 0.0 else None),
                    "solved_aquifers": updated_solved,
                }
            )
            cfg.random_seed = int(seed_val)
            cfg.duration_days = float(dur_val)
            cfg.baseline_mode = baseline_mode  # type: ignore[assignment]
            cfg.background_trend = PrescribedBackgroundTrend(
                mode=bg_mode,  # type: ignore[arg-type]
                linear_rate_m_per_day=float(bg_rate),
                amplitude_m=cfg.background_trend.amplitude_m,
                period_days=cfg.background_trend.period_days,
            )
            cfg.wells = new_wells
            clear_dynamic_ui_state()
            ctrl.load_new_config(cfg, fit_ml=True)
            st.session_state["aquatrace_config_feedback"] = "Configuration applied and simulation reset deterministically."
            st.rerun(scope="app")


def render_3d_view(ctrl: DigitalTwinController, hist_idx: int) -> None:
    if "viz_camera_preset" not in st.session_state:
        st.session_state["viz_camera_preset"] = "default"
    if "viz_view_style" not in st.session_state:
        st.session_state["viz_view_style"] = "cutaway"
    if "viz_camera_rev" not in st.session_state:
        st.session_state["viz_camera_rev"] = 0

    hdr_l, hdr_r = st.columns([3.0, 2.2])
    hdr_l.markdown(
        '<div class="aq-page-heading">3D Geological & Confined-Aquifer Digital Twin</div>',
        unsafe_allow_html=True,
    )
    viz_mode_label = hdr_r.radio(
        "Visualization Mode (Strict Isolation)",
        options=["Operational Mode (Registered Only)", "Simulation Ground Truth Mode (Layer A)"],
        index=0,
        horizontal=True,
        key="viz_mode_radio",
        label_visibility="collapsed",
    )
    mode = "operational" if viz_mode_label.startswith("Operational") else "simulation_truth"

    top_l, top_r = st.columns([2.2, 2.8])
    hydraulic_metric_label = top_l.radio(
        "Hydraulic Surface Metric",
        options=["Potentiometric Head H (m)", "Expected Drawdown s (m)"],
        index=0,
        horizontal=True,
        key="viz_hydraulic_metric",
        label_visibility="collapsed",
    )
    hydraulic_metric = "drawdown" if "Drawdown" in hydraulic_metric_label else "head"
    mode_pill = (
        status_pill_html("LAYER A GROUND TRUTH (SANDBOX)", tone="critical", symbol="▲")
        if mode == "simulation_truth"
        else status_pill_html("OPERATIONAL MODE (OBSERVABLE ONLY)", tone="normal", symbol="●")
    )
    top_r.markdown(f"<div style='text-align:right;padding-top:2px;'>{mode_pill}</div>", unsafe_allow_html=True)

    cam_cols = st.columns([1, 1, 1, 1, 1, 1])
    if cam_cols[0].button("Isometric Cutaway", key="cam_default", width="stretch"):
        st.session_state["viz_camera_preset"] = "default"
        st.session_state["viz_view_style"] = "cutaway"
        st.session_state["viz_camera_rev"] += 1
    if cam_cols[1].button("Transparent Geo", key="cam_transparent", width="stretch"):
        st.session_state["viz_camera_preset"] = "default"
        st.session_state["viz_view_style"] = "transparent"
        st.session_state["viz_camera_rev"] += 1
    if cam_cols[2].button("Cross-Section", key="cam_cross_section", width="stretch"):
        st.session_state["viz_camera_preset"] = "cross_section"
        st.session_state["viz_view_style"] = "cutaway"
        st.session_state["viz_camera_rev"] += 1
    if cam_cols[3].button("Top-Down", key="cam_top_down", width="stretch"):
        st.session_state["viz_camera_preset"] = "top_down"
        st.session_state["viz_view_style"] = "transparent"
        st.session_state["viz_camera_rev"] += 1
    if cam_cols[4].button("Hydraulic View", key="cam_hydraulic", width="stretch"):
        st.session_state["viz_camera_preset"] = "default"
        st.session_state["viz_view_style"] = "hydraulic"
        st.session_state["viz_camera_rev"] += 1
    if cam_cols[5].button("Reset Camera", key="cam_reset", width="stretch"):
        st.session_state["viz_camera_preset"] = "default"
        st.session_state["viz_view_style"] = "cutaway"
        st.session_state["viz_camera_rev"] += 1

    solved_aqs = ctrl.observable_context.aquifer.get_solved_aquifers()
    visible_aquifers: set[str] = set()
    show_pore = False
    with st.expander("3D Layer & Display Options", expanded=False):
        c1, c2, c3, c4, c5 = st.columns([1.4, 1.4, 0.9, 0.9, 0.9])
        vert_exag = c1.slider("Vertical Exaggeration", min_value=1.0, max_value=20.0, value=5.0, step=0.5, key="viz_vert_exag")
        strata_opacity = c2.slider("Strata Transparency", min_value=0.05, max_value=0.6, value=0.38, step=0.05, key="viz_strata_opacity")
        show_layers = c3.checkbox("Illustrative Strata", value=True, key="viz_layers")
        show_darcy = c4.checkbox("Darcy Flux q = -K∇H", value=True, key="viz_darcy")
        show_layer_labels = c5.checkbox("Geological Layer Labels", value=True, key="viz_layer_labels")

        v1, v2, v3 = st.columns([1.0, 1.0, 2.2])
        show_reg_wells = v1.checkbox("Registered Wells", value=True, key="viz_show_wells")
        show_pzs = v2.checkbox("Piezometers", value=True, key="viz_show_pzs")
        if len(solved_aqs) > 1:
            aq_cols = v3.columns(len(solved_aqs))
            for idx_aq, aq in enumerate(solved_aqs):
                if aq_cols[idx_aq].checkbox(f"Show {aq.name}", value=True, key=f"viz_aq_{aq.aquifer_id}"):
                    visible_aquifers.add(aq.aquifer_id)
        else:
            visible_aquifers = {a.aquifer_id for a in solved_aqs}
        if ctrl.observable_context.aquifer.effective_porosity is not None:
            show_pore = st.checkbox("Show Average Linear Pore Velocity v = q / n_e (Distinct from Darcy Flux)", value=False, key="viz_pore")

    aquifer_fields = _resolve_3d_fields(ctrl, solved_aqs, mode, hist_idx)

    latest_tel = ctrl.telemetry_frames[hist_idx] if 0 <= hist_idx < len(ctrl.telemetry_frames) else None
    latest_res = ctrl.residual_frames[hist_idx] if 0 <= hist_idx < len(ctrl.residual_frames) else None
    latest_det = ctrl.detection_frames[hist_idx] if 0 <= hist_idx < len(ctrl.detection_frames) else None
    recon_wells = ctrl.reconstructed_well_history[hist_idx] if 0 <= hist_idx < len(ctrl.reconstructed_well_history) else None
    is_latest_step = (not ctrl.telemetry_frames) or (hist_idx == len(ctrl.telemetry_frames) - 1)
    pump_states = ctrl.get_registered_pump_states() if is_latest_step else None
    uirev = (
        f"{ctrl.scenario_id}:{st.session_state['viz_camera_preset']}:"
        f"{st.session_state['viz_view_style']}:{st.session_state['viz_camera_rev']}"
    )

    if mode == "simulation_truth":
        st.error(
            "**SIMULATION GROUND TRUTH MODE (LAYER A):** Hidden unmonitored wells and true simulated cones "
            "strictly for post-hoc inspection (excluded from operational detection)."
        )
        fig = build_aquifer_3d_figure(
            field=next(iter(aquifer_fields.values()), None),
            mode="simulation_truth",
            observable_context=ctrl.observable_context,
            truth_config=ctrl.config,
            vertical_exaggeration=vert_exag,
            show_illustrative_layers=show_layers,
            show_darcy_flux=show_darcy,
            show_pore_velocity=show_pore,
            aquifer_fields=aquifer_fields,
            visible_aquifers=visible_aquifers,
            strata_opacity=strata_opacity,
            show_registered_wells=show_reg_wells,
            show_piezometers=show_pzs,
            camera_preset=st.session_state["viz_camera_preset"],
            view_style=st.session_state["viz_view_style"],
            hydraulic_metric=hydraulic_metric,
            show_layer_labels=show_layer_labels,
            uirevision_key=uirev,
            latest_telemetry=latest_tel,
            latest_residuals=latest_res,
            latest_detections=latest_det,
            reconstructed_wells=recon_wells,
            pump_states=pump_states,
            height=505,
            show_title=False,
        )
    else:
        fig = build_aquifer_3d_figure(
            field=next(iter(aquifer_fields.values()), None),
            mode="operational",
            observable_context=ctrl.observable_context,
            truth_config=None,  # Strictly NEVER passes truth_config in Operational Mode
            vertical_exaggeration=vert_exag,
            show_illustrative_layers=show_layers,
            show_darcy_flux=show_darcy,
            show_pore_velocity=show_pore,
            aquifer_fields=aquifer_fields,
            visible_aquifers=visible_aquifers,
            strata_opacity=strata_opacity,
            show_registered_wells=show_reg_wells,
            show_piezometers=show_pzs,
            camera_preset=st.session_state["viz_camera_preset"],
            view_style=st.session_state["viz_view_style"],
            hydraulic_metric=hydraulic_metric,
            show_layer_labels=show_layer_labels,
            uirevision_key=uirev,
            latest_telemetry=latest_tel,
            latest_residuals=latest_res,
            latest_detections=latest_det,
            reconstructed_wells=recon_wells,
            pump_states=pump_states,
            height=505,
            show_title=False,
        )

    render_persistent_plotly_chart(fig, key="digital_twin_3d_chart", height=505)
    st.caption(
        f"VE {vert_exag:.1f}x | Finite domain borders shown for visualization only (analytical Theis extends to infinity); "
        "confined potentiometric surfaces H(x,y,t) represent head elevation."
    )


def _extract_anomaly_intervals(ctrl: DigitalTwinController, point_id: str, t_min: float = 0.0, t_max: float = float("inf")) -> list[tuple[float, float]]:
    """Extract operational anomaly intervals strictly from emitted DetectionOutput frames."""
    intervals: list[tuple[float, float]] = []
    start_t: float | None = None
    last_t: float | None = None
    for det_map in ctrl.detection_frames:
        det = det_map.get(point_id)
        if det is None or det.timestamp_days < t_min - 1e-12 or det.timestamp_days > t_max + 1e-12:
            continue
        if det.state == DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN:
            if start_t is None:
                start_t = det.timestamp_days
            last_t = det.timestamp_days
        else:
            if start_t is not None and last_t is not None:
                intervals.append((start_t, last_t))
                start_t = None
                last_t = None
    if start_t is not None and last_t is not None:
        intervals.append((start_t, last_t))
    return intervals


def _extract_transition_times(ctrl: DigitalTwinController, aquifer_id: str, t_min: float = 0.0, t_max: float = float("inf")) -> list[tuple[float, str]]:
    """Extract operational pumping start/stop milestones strictly from operational EventSegmenter."""
    out: list[tuple[float, str]] = []
    for ev in ctrl.get_operational_events(aquifer_id=aquifer_id, include_milestones=True):
        if ev.start_time_days < t_min - 1e-12 or ev.start_time_days > t_max + 1e-12:
            continue
        if ev.event_state == SegmentedEventState.PUMPING_STARTED:
            out.append((ev.start_time_days, "Pump ON"))
        elif ev.event_state == SegmentedEventState.PUMPING_STOPPED:
            out.append((ev.start_time_days, "Pump OFF"))
    return out


def _spatial_consistency_explanation(kind: str) -> tuple[str, StatusTone, str]:
    mapping: dict[str, tuple[str, StatusTone, str]] = {
        "CONSISTENT_WITH_REGISTERED": (
            "Observations across valid piezometers agree with expected drawdown from registered pumping.",
            "normal",
            "●",
        ),
        "COHERENT_MULTI_PZ_EXCESS": (
            "Multiple valid piezometers show coherent excess drawdown relative to expected registered response. Cause remains undetermined.",
            "critical",
            "▲",
        ),
        "SINGLE_PZ_ISOLATED_ANOMALY": (
            "Only one valid piezometer shows excess drawdown while others do not corroborate it; not sufficient for coherent aquifer-wide attribution.",
            "warning",
            "⚠",
        ),
        "CONTRADICTORY_MULTI_PZ_RESPONSE": (
            "Valid piezometers in the same aquifer exhibit opposing residual signs; response is hydraulically contradictory/ambiguous.",
            "warning",
            "⚠",
        ),
        "SPATIALLY_UNIFORM_OFFSET": (
            "All valid piezometers show a nearly uniform offset, consistent with baseline/datum or regional offset.",
            "warning",
            "⚠",
        ),
        "INSUFFICIENT_COVERAGE": (
            "Insufficient valid piezometer coverage or missing baseline to assess spatial consistency.",
            "neutral",
            "○",
        ),
        "FAULT_DOMINATED": (
            "Sensor quality faults or dropouts dominate the current aquifer window.",
            "critical",
            "⚠",
        ),
    }
    return mapping.get(kind, ("Operational spatial assessment active.", "info", "●"))


def render_sensor_monitoring_view(ctrl: DigitalTwinController, flow_unit: str) -> None:
    """Stage 3E — Live Hydraulic & Piezometer Monitoring (Layer B/C/D Observable Only)."""
    render_page_header(
        "Piezometer & Live Hydraulic Monitoring",
        "Observable hydraulic heads, expected registered-pumping responses, signed residuals, uncertainty, and channel quality.",
        badge_html=status_pill_html("OPERATIONAL TELEMETRY", tone="info", symbol="●"),
    )

    pzs = ctrl.observable_context.piezometers
    solved_aqs = ctrl.observable_context.aquifer.get_solved_aquifers()
    aq_name_map = {a.aquifer_id: a.name for a in solved_aqs}
    t_now = ctrl.session.clock.current_time_days

    if not ctrl.telemetry_frames:
        render_kpi_row(
            [
                {"label": "Simulated Time", "value": f"{t_now:.4f} d"},
                {"label": "Piezometers", "value": str(len(pzs))},
                {"label": "Valid Observations", "value": "0"},
                {"label": "Unavailable / Uninit.", "value": str(len(pzs))},
                {"label": "Unexplained Responses", "value": "0"},
                {"label": "Monitored Aquifers", "value": str(len(solved_aqs))},
            ]
        )
        render_empty_state("Monitoring Awaiting Simulation Steps", "Advance the simulation to populate live hydraulic telemetry, residuals, and detection states.")
        return

    latest_tf = ctrl.telemetry_frames[-1]
    latest_res_frame = ctrl.residual_frames[-1]
    latest_det_map = ctrl.detection_frames[-1]

    valid_cnt = sum(
        1
        for p in pzs
        if p.piezometer_id in latest_tf.measurements
        and latest_tf.measurements[p.piezometer_id].channel_validity.water_level == ChannelStatus.VALID
    )
    unavail_cnt = len(pzs) - valid_cnt
    unexpl_cnt = sum(
        1
        for p in pzs
        if p.piezometer_id in latest_det_map
        and latest_det_map[p.piezometer_id].state == DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN
    )
    mon_status = "DISCREPANCY DETECTED" if unexpl_cnt > 0 else ("QUALITY DEGRADED" if unavail_cnt > 0 else "NOMINAL MONITORING")
    mon_tone: StatusTone = "critical" if unexpl_cnt > 0 else ("warning" if unavail_cnt > 0 else "normal")
    st.markdown(f"<div style='margin:4px 0 8px 0;'>Current Monitoring Status: {status_pill_html(mon_status, tone=mon_tone, symbol='●')}</div>", unsafe_allow_html=True)

    render_kpi_row(
        [
            {"label": "Simulated Time", "value": f"{t_now:.4f} d"},
            {"label": "Configured Piezometers", "value": str(len(pzs)), "secondary": True},
            {"label": "Valid Observations", "value": str(valid_cnt), "secondary": True},
            {"label": "Unavailable Obs.", "value": str(unavail_cnt), "secondary": True},
            {"label": "Unexplained Responses", "value": str(unexpl_cnt), "secondary": True},
            {"label": "Monitored Aquifers", "value": str(len(solved_aqs)), "secondary": True},
        ]
    )

    # 4.2 Dynamic Aquifer, Piezometer & Time Range selection
    sel_c1, sel_c2, sel_c3 = st.columns([1.2, 1.2, 1.6])
    aq_options = ["ALL"] + [a.aquifer_id for a in solved_aqs]
    selected_aq = sel_c1.selectbox(
        "Filter by Aquifer",
        options=aq_options,
        format_func=lambda x: "All Monitored Aquifers" if x == "ALL" else f"{aq_name_map.get(x, x)} ({x})",
        key=f"mon_aq_filter_{ctrl.scenario_id}",
    )
    filtered_pzs = [
        p for p in pzs
        if selected_aq == "ALL" or (p.aquifer_layer_id or ctrl.observable_context.aquifer.default_aquifer_id) == selected_aq
    ] or pzs
    pz_ids = [p.piezometer_id for p in filtered_pzs]
    pz_label_map = {p.piezometer_id: p.label for p in filtered_pzs}
    default_pz_idx = pz_ids.index(ctrl.selected_point_id) if ctrl.selected_point_id in pz_ids else 0
    pt_id = sel_c2.selectbox(
        "Observation Piezometer",
        options=pz_ids,
        index=default_pz_idx,
        format_func=lambda pid: f"{pz_label_map.get(pid, pid)} [{pid}]",
        key=f"mon_pz_select_{ctrl.scenario_id}",
    )
    ctrl.selected_point_id = pt_id

    all_ts = [tf.timestamp_days for tf in ctrl.telemetry_frames]
    t_start_all, t_end_all = float(all_ts[0]), float(all_ts[-1])
    if len(all_ts) > 1 and t_end_all > t_start_all:
        t_range = sel_c3.slider(
            "Observation Time Window (days)",
            min_value=t_start_all,
            max_value=t_end_all,
            value=(t_start_all, t_end_all),
            key=f"mon_time_range_{ctrl.scenario_id}",
        )
    else:
        t_range = (t_start_all, t_end_all)

    # 4.3 Individual Piezometer Summary
    pz_obj = next(p for p in pzs if p.piezometer_id == pt_id)
    pz_aq_id = pz_obj.aquifer_layer_id or ctrl.observable_context.aquifer.default_aquifer_id
    pz_aq_name = aq_name_map.get(pz_aq_id, pz_aq_id)
    meas = latest_tf.measurements.get(pt_id)
    res_pt = latest_res_frame.points.get(pt_id)
    det_pt = latest_det_map.get(pt_id)
    mpz_pt = ctrl.multi_pz_frames[-1].get(pz_aq_id).per_piezometer.get(pt_id) if (ctrl.multi_pz_frames and pz_aq_id in ctrl.multi_pz_frames[-1]) else None

    obs_h_str = f"{meas.measured_head_m:.3f} m" if (meas and meas.channel_validity.water_level == ChannelStatus.VALID and meas.measured_head_m is not None) else "Unavailable"
    exp_h_str = f"{res_pt.expected_head_m:.3f} m" if (res_pt and res_pt.expected_head_m is not None) else "Unavailable"
    res_str = f"{res_pt.head_residual_m:+.3f} m" if (res_pt and res_pt.head_residual_m is not None) else "Unavailable"
    unc_str = f"±{res_pt.residual_uncertainty_m:.3f} m" if (res_pt and res_pt.residual_uncertainty_m is not None) else "Unavailable"
    z_val = det_pt.evidence.method_scores.physics_z_score if det_pt else None
    z_str = f"{z_val:+.2f}" if z_val is not None else "Unavailable"

    render_section_heading(f"Selected Piezometer — {pz_obj.label} ({pt_id})", f"Aquifer: {pz_aq_name} ({pz_aq_id})")
    render_kpi_row(
        [
            {"label": "Observed Head", "value": obs_h_str},
            {"label": "Expected Head", "value": exp_h_str},
            {"label": "Signed Residual R_head", "value": res_str, "secondary": True},
            {"label": "Uncertainty (±1σ_R)", "value": unc_str, "secondary": True},
            {"label": "Standardized z (R/σ_R)", "value": z_str, "secondary": True},
        ]
    )

    q_flags = ", ".join(f.value for f in meas.quality_flags) if (meas and meas.quality_flags) else "None"
    obs_dd_str = f"{res_pt.observed_drawdown_m:.3f} m" if (res_pt and res_pt.observed_drawdown_m is not None) else "Unavailable"
    exp_dd_str = f"{res_pt.expected_drawdown_m:.3f} m" if (res_pt and res_pt.expected_drawdown_m is not None) else "Unavailable"
    render_metadata_grid(
        [
            ("Aquifer Assignment", f"{pz_aq_name} ({pz_aq_id})"),
            ("Observed Drawdown", obs_dd_str),
            ("Expected Drawdown", exp_dd_str),
            ("Measurement Validity", meas.channel_validity.water_level.value if meas else "UNAVAILABLE"),
            ("Quality Flags", q_flags),
            ("Detection State", det_pt.state.value if det_pt else "UNAVAILABLE"),
            ("Fingerprint Assessment", mpz_pt.residual_status if mpz_pt else "Unavailable"),
            ("Latest Observation Time", f"{latest_tf.timestamp_days:.4f} d"),
        ]
    )

    # Build operational dataframe filtered to time range (no ground truth!) via read-through cache
    df_full = ctrl.get_observable_timeseries_df(pt_id)
    df = df_full[(df_full["timestamp_days"] >= t_range[0] - 1e-12) & (df_full["timestamp_days"] <= t_range[1] + 1e-12)].copy()
    anomaly_intervals = _extract_anomaly_intervals(ctrl, pt_id, t_range[0], t_range[1])
    transition_times = _extract_transition_times(ctrl, pz_aq_id, t_range[0], t_range[1])

    # 4.4 Expected vs Observed Head + 4.5 Drawdown Comparison
    ch1, ch2 = st.columns(2)
    with ch1:
        st.plotly_chart(
            build_head_comparison_figure(
                df,
                pt_id,
                include_truth=False,
                show_uncertainty_band=True,
                current_time_days=t_now,
                transition_times=transition_times,
                anomaly_intervals=anomaly_intervals,
                uirevision=f"mon_head:{ctrl.scenario_id}:{pt_id}",
            ),
            width="stretch",
        )
    with ch2:
        st.plotly_chart(
            build_drawdown_comparison_figure(
                df,
                pt_id,
                baseline_head_m=res_pt.baseline_head_m if res_pt else None,
                baseline_mode=str(res_pt.baseline_mode) if res_pt else None,
                transition_times=transition_times,
                uirevision=f"mon_dd:{ctrl.scenario_id}:{pt_id}",
            ),
            width="stretch",
        )

    # 4.6 Signed Residual + 4.7 Standardized Residual & Persistence
    z_ts, z_vals, z_states, z_pers = [], [], [], []
    for d_map in ctrl.detection_frames:
        d_item = d_map.get(pt_id)
        if d_item is None or d_item.timestamp_days < t_range[0] - 1e-12 or d_item.timestamp_days > t_range[1] + 1e-12:
            continue
        z_ts.append(d_item.timestamp_days)
        z_vals.append(d_item.evidence.method_scores.physics_z_score)
        z_states.append(d_item.state)
        z_pers.append(d_item.persistence_steps)

    ch3, ch4 = st.columns(2)
    with ch3:
        st.plotly_chart(
            build_residual_uncertainty_figure(
                df,
                pt_id,
                anomaly_intervals=anomaly_intervals,
                uirevision=f"mon_res:{ctrl.scenario_id}:{pt_id}",
            ),
            width="stretch",
        )
    with ch4:
        st.plotly_chart(
            build_standardized_residual_figure(
                z_ts,
                z_vals,
                z_states,
                z_pers,
                pt_id,
                anomaly_intervals=anomaly_intervals,
                uirevision=f"mon_z:{ctrl.scenario_id}:{pt_id}",
            ),
            width="stretch",
        )

    # 4.8 Registered Extraction Context
    well_ids = [w.well_id for w in ctrl.observable_context.monitored_wells]
    st.plotly_chart(
        build_flow_telemetry_figure(
            df,
            well_ids,
            include_truth=False,
            transition_times=transition_times,
            uirevision=f"mon_flow:{ctrl.scenario_id}",
        ),
        width="stretch",
    )
    st.caption(
        "Registered flow & cumulative volume reflect monitored registered wells only and are NOT an estimate of total aquifer extraction."
    )

    # 4.9 Sensor Quality & Channel Validity Table
    render_section_heading("Sensor Quality & Channel Availability", "Missing/unsampled telemetry remains null (gaps in charts) and is never replaced with 0.0.")
    rows = []
    for p_id, m_obj in latest_tf.measurements.items():
        elec = m_obj.electrical_telemetry
        flags_str = ", ".join(f.value for f in m_obj.quality_flags) if m_obj.quality_flags else "VALID"
        rows.append(
            {
                "Point": p_id,
                "Kind": m_obj.point_kind,
                "WL Validity": m_obj.channel_validity.water_level.value,
                "Head (m)": m_obj.measured_head_m,
                "Flow Validity": m_obj.channel_validity.flow.value,
                "Registered Flow": format_flow_rate(m_obj.registered_pumping_rate_m3_per_day, flow_unit),
                "Reg. Volume (m³)": m_obj.registered_cumulative_volume_m3,
                "Quality Flags": flags_str,
                "Synthetic Power (kW)": elec.pump_power_kw if elec else None,
            }
        )
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)


def render_detection_view(ctrl: DigitalTwinController) -> None:
    """Stage 3F — Multi-Piezometer & Hydraulic Fingerprint Intelligence (Layer D Operational Only)."""
    render_page_header(
        "Hydraulic Fingerprint Intelligence",
        "Context-dependent characterization of groundwater response under registered pumping (not biometric well identification).",
        badge_html=status_pill_html("PHYSICS + MULTI-PZ ENGINE", tone="info", symbol="●"),
    )
    if not ctrl.telemetry_frames:
        render_empty_state("Fingerprints Awaiting Simulation Steps", "Advance the simulation to inspect individual fingerprints, multi-piezometer comparisons, and aquifer evidence assessments.")
        return

    # 7. ML Status Transparency (must preserve "ML Detector Status:" caption for existing UI tests)
    st.caption(f"ML Detector Status: `{ctrl.ml_status}`")
    if ctrl.ml_status == "DEFERRED_MULTI_AQUIFER":
        st.info(
            "Multi-aquifer ML assessment is currently deferred. Operational assessment uses the accepted "
            "physics-based response, uncertainty and multi-piezometer evidence engine."
        )
    elif ctrl.ml_status == "WARMING_UP_BACKGROUND":
        st.info(
            "Isolation Forest & fingerprint baseline calibration is warming up in background; "
            "physics-based response, robust statistical, and multi-piezometer engines remain active."
        )

    pt_id = ctrl.selected_point_id
    pzs = ctrl.observable_context.piezometers
    solved_aqs = ctrl.observable_context.aquifer.get_solved_aquifers()
    aq_name_map = {a.aquifer_id: a.name for a in solved_aqs}

    df = _observable_dataframe(ctrl)
    latest_det = ctrl.detection_frames[-1].get(pt_id)
    latest_rec = ctrl.recovery_frames[-1].get(pt_id)
    latest_res = ctrl.residual_frames[-1].points.get(pt_id)
    latest_mpz_map = ctrl.multi_pz_frames[-1] if ctrl.multi_pz_frames else {}
    latest_ev_snaps = ctrl.event_snapshots[-1] if ctrl.event_snapshots else {}

    # 5.3 & 5.4 & 5.6 Aquifer-Level Multi-Piezometer Fingerprint Cards
    render_section_heading("Aquifer-Level Multi-Piezometer Assessments", "Derived strictly from operational AquiferMultiPiezometerResponse and OperationalEventSegment records.")
    aq_cols = st.columns(len(solved_aqs) if len(solved_aqs) > 1 else 1)
    for idx_aq, aq in enumerate(solved_aqs):
        mpz = latest_mpz_map.get(aq.aquifer_id)
        ev_snap = latest_ev_snaps.get(aq.aquifer_id)
        active_seg = None
        if ev_snap and ev_snap.active_event_id:
            active_seg = next((e for e in ctrl.get_operational_events(aquifer_id=aq.aquifer_id) if e.event_id == ev_snap.active_event_id), None)

        with aq_cols[idx_aq % len(aq_cols)]:
            with st.container(border=True):
                if mpz is None:
                    render_empty_state(aq.name, "No multi-piezometer assessment frame available yet.")
                    continue
                interp_txt, tone, sym = _spatial_consistency_explanation(mpz.spatial_consistency)
                st.markdown(f"<div class='aq-card-title'>{aq.name} ({aq.aquifer_id})</div>", unsafe_allow_html=True)
                st.markdown(f"<div style='margin:6px 0;'>{status_pill_html(mpz.spatial_consistency, tone=tone, symbol=sym)}</div>", unsafe_allow_html=True)
                st.caption(interp_txt)

                strength_str = active_seg.hydraulic_discrepancy_strength if active_seg else ("HIGH" if (mpz.max_z_score or 0.0) >= 5.0 else ("MODERATE" if (mpz.max_z_score or 0.0) >= 3.0 else "LOW"))
                cause_str = active_seg.cause_attribution if active_seg else "UNDETERMINED"
                ev_state_str = ev_snap.active_state.value if ev_snap else "BASELINE"

                render_metadata_grid(
                    [
                        ("Configured PZs", ", ".join(mpz.connected_piezometers) or "None"),
                        ("Valid Contributing", ", ".join(mpz.valid_piezometers) or "None"),
                        ("Affected PZs", ", ".join(mpz.affected_piezometers) or "None"),
                        ("Unaffected PZs", ", ".join(mpz.unaffected_piezometers) or "None"),
                        ("Faulted / Missing", ", ".join(mpz.faulted_or_missing_piezometers) or "None"),
                        ("Discrepancy Strength", f"{strength_str} (Not probability of illegal extraction)"),
                        ("Operational Event State", ev_state_str),
                        ("Cause Attribution", cause_str),
                    ]
                )
                if active_seg and active_seg.evidence_scope_note:
                    st.caption(f"Evidence Scope: {active_seg.evidence_scope_note}")
                if active_seg and active_seg.alternative_explanations:
                    with st.expander("Alternative Physical Explanations", expanded=False):
                        for alt in active_seg.alternative_explanations:
                            st.markdown(f"- {alt}")

    # 5.2 Synchronized Multi-Piezometer Comparison within Selected Aquifer
    render_section_heading("Multi-Piezometer Comparison Within Aquifer", "Compares head hydrographs, signed residuals (m), and standardized residuals (dimensionless) on separate labeled axes.")
    comp_aq_id = st.selectbox(
        "Select Aquifer for Multi-Piezometer Comparison",
        options=[a.aquifer_id for a in solved_aqs],
        format_func=lambda x: f"{aq_name_map.get(x, x)} ({x})",
        key=f"fp_aq_comp_{ctrl.scenario_id}",
    )
    aq_pzs = [p for p in pzs if (p.aquifer_layer_id or ctrl.observable_context.aquifer.default_aquifer_id) == comp_aq_id]
    head_series, res_series, z_series = {}, {}, {}
    summary_rows = []
    for p in aq_pzs:
        pid = p.piezometer_id
        ts_p, exp_p, obs_p, res_p, z_p = [], [], [], [], []
        onset_t = None
        for idx_f, tf_f in enumerate(ctrl.telemetry_frames):
            ts_p.append(tf_f.timestamp_days)
            rp = ctrl.residual_frames[idx_f].points.get(pid)
            dp = ctrl.detection_frames[idx_f].get(pid)
            exp_p.append(rp.expected_head_m if rp else None)
            obs_p.append(rp.observed_head_m if rp else None)
            res_p.append(rp.head_residual_m if rp else None)
            z_p.append(dp.evidence.method_scores.physics_z_score if dp else None)
            if onset_t is None and dp and dp.state == DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN:
                onset_t = dp.timestamp_days
        head_series[pid] = (p.label, ts_p, exp_p, obs_p)
        res_series[pid] = (p.label, ts_p, res_p)
        z_series[pid] = (p.label, ts_p, z_p)
        latest_d_p = ctrl.detection_frames[-1].get(pid)
        latest_m_p = ctrl.telemetry_frames[-1].measurements.get(pid)
        summary_rows.append(
            {
                "Piezometer": f"{p.label} ({pid})",
                "Validity": latest_m_p.channel_validity.water_level.value if latest_m_p else "UNAVAILABLE",
                "Detection State": latest_d_p.state.value if latest_d_p else "UNAVAILABLE",
                "Onset Time (d)": f"{onset_t:.4f}" if onset_t is not None else "None",
            }
        )

    st.dataframe(pd.DataFrame(summary_rows), width="stretch", hide_index=True)
    mc1, mc2 = st.columns(2)
    with mc1:
        st.plotly_chart(build_multi_pz_head_comparison_figure(head_series, aq_name_map.get(comp_aq_id, comp_aq_id), uirevision=f"fp_h:{ctrl.scenario_id}:{comp_aq_id}"), width="stretch")
    with mc2:
        st.plotly_chart(build_multi_pz_residual_comparison_figure(res_series, aq_name_map.get(comp_aq_id, comp_aq_id), metric="residual_m", uirevision=f"fp_r:{ctrl.scenario_id}:{comp_aq_id}"), width="stretch")

    mc3, mc4 = st.columns(2)
    with mc3:
        st.plotly_chart(build_multi_pz_residual_comparison_figure(z_series, aq_name_map.get(comp_aq_id, comp_aq_id), metric="z_score", uirevision=f"fp_z:{ctrl.scenario_id}:{comp_aq_id}"), width="stretch")
    with mc4:
        # 5.5 Lightweight Operational Spatial Map (Zero hidden truth)
        st.plotly_chart(build_operational_monitoring_map(ctrl.observable_context, ctrl.residual_frames[-1], ctrl.detection_frames[-1], uirevision=f"fp_map:{ctrl.scenario_id}"), width="stretch")

    # 5.1 Individual Piezometer Fingerprint & Recovery Evidence
    render_section_heading(f"Individual Piezometer Fingerprint — {pt_id}", "Actual backend DetectionEvidence, persistence, and recovery assessment.")
    if latest_det:
        ev = latest_det.evidence
        sc = ev.method_scores
        render_kpi_row(
            [
                {"label": "Physics z (R / σ)", "value": f"{sc.physics_z_score:+.2f}" if sc.physics_z_score is not None else "Unavailable", "secondary": True},
                {"label": "Robust Stat z", "value": f"{sc.robust_stat_z_score:+.2f}" if sc.robust_stat_z_score is not None else "Unavailable", "secondary": True},
                {"label": "Isolation Forest", "value": f"{sc.isolation_forest_score:+.3f}" if sc.isolation_forest_score is not None else "UNAVAILABLE", "secondary": True},
                {"label": "Persistence", "value": f"{ev.persistence_steps} steps ({ev.persistence_duration_days:.3f} d)", "secondary": True},
            ]
        )
        st.markdown(f"**Summary:** {ev.summary}")
        if ev.alternative_explanations:
            with st.expander("Alternative Physical Explanations (Selected Piezometer)", expanded=False):
                for alt in ev.alternative_explanations:
                    st.markdown(f"- {alt}")
        if latest_res and latest_res.uncertainty_breakdown:
            bd = latest_res.uncertainty_breakdown
            st.caption(
                f"1-sigma Breakdown (m): σ_T={bd.transmissivity_std_m:.4f}, σ_S={bd.storativity_std_m:.4f}, "
                f"σ_Q={bd.flow_std_m:.4f}, σ_H0={bd.baseline_head_std_m:.4f}, σ_struct={bd.structural_std_m:.4f}, "
                f"σ_cov={bd.coverage_and_quality_std_m:.4f}, σ_obs={bd.observed_head_std_m or 0.0:.4f}"
            )

    col_fp, col_rec = st.columns(2)
    with col_fp:
        st.plotly_chart(build_fingerprint_figure(df, ctrl.fingerprint_engine.fingerprint), width="stretch")
    with col_rec:
        st.plotly_chart(build_recovery_figure(latest_rec), width="stretch", key="det_recovery_chart")
        if latest_rec and latest_rec.forecast_available:
            rec_pct_str = (
                f"{latest_rec.recovery_percentage:.1f}%"
                if latest_rec.recovery_percentage is not None
                else "Unavailable (cessation reference absent/negligible)"
            )
            t50_str = f"{latest_rec.time_to_50pct_days:.3f} d" if latest_rec.time_to_50pct_days is not None else "N/A"
            t80_str = f"{latest_rec.time_to_80pct_days:.3f} d" if latest_rec.time_to_80pct_days is not None else "N/A"
            t90_str = f"{latest_rec.time_to_90pct_days:.3f} d" if latest_rec.time_to_90pct_days is not None else "N/A"
            st.caption(f"Recovery %: {rec_pct_str} | t50={t50_str}, t80={t80_str}, t90={t90_str}")
        elif latest_rec:
            rec_pct_str = (
                f"{latest_rec.recovery_percentage:.1f}%"
                if latest_rec.recovery_percentage is not None
                else "Not computable"
            )
            st.caption(f"Recovery Phase: {latest_rec.phase.value} | Recovery %: {rec_pct_str} | Forecast unavailable")


def render_evaluation_view(ctrl: DigitalTwinController) -> None:
    st.subheader("Post-Hoc Ground-Truth Evaluation & Export (Layer E)")
    st.warning(
        "**LAYER E POST-HOC EVALUATION ONLY:** Compares completed detector decisions against privileged Layer A simulation truth. "
        "None of these fields ever enter Layer C feature extraction or Layer D detection."
    )
    if not ctrl.telemetry_frames:
        st.info("Run the simulation before reviewing post-hoc evaluation and exports.")
        return

    pt_id = ctrl.selected_point_id
    eval_summary, bench_df = ctrl.compute_post_hoc_evaluation(pt_id)
    gt_hist = ctrl.session.get_ground_truth_history()

    df_full = build_timeseries_dataframe(
        point_id=pt_id,
        telemetry_frames=ctrl.telemetry_frames,
        residual_frames=ctrl.residual_frames,
        detections=[d[pt_id] for d in ctrl.detection_frames if pt_id in d],
        ground_truth=gt_hist,
    )

    if eval_summary:
        e1, e2, e3, e4 = st.columns(4)
        e1.metric("Precision", f"{eval_summary['precision']:.3f}" if eval_summary["precision"] is not None else "N/A (No Pos)")
        e2.metric("Recall", f"{eval_summary['recall']:.3f}" if eval_summary["recall"] is not None else "N/A (No GT Pos)")
        e3.metric("False Positive Rate", f"{eval_summary['false_positive_rate']:.4f}")
        e4.metric(
            "Detection Latency",
            f"{eval_summary['detection_latency_days']:.4f} d" if eval_summary["detection_latency_days"] is not None else "N/A",
        )

    if bench_df is not None:
        st.markdown("#### Detection Method Comparison (Simulation Benchmark)")
        st.dataframe(bench_df, width="stretch")

    st.plotly_chart(build_head_comparison_figure(df_full, pt_id, include_truth=True), width="stretch")
    well_ids = [w.well_id for w in ctrl.observable_context.monitored_wells]
    st.plotly_chart(build_flow_telemetry_figure(df_full, well_ids, include_truth=True), width="stretch")

    st.markdown("#### Export Artifacts")
    d1, d2, d3 = st.columns(3)
    d1.download_button(
        "Download Full Timeseries CSV",
        data=export_timeseries_csv(df_full),
        file_name=f"{ctrl.scenario_id}_simulation_timeseries.csv",
        mime="text/csv",
    )
    latest_ev = ctrl.detection_frames[-1][pt_id].evidence.model_dump() if pt_id in ctrl.detection_frames[-1] else {}
    d2.download_button(
        "Download Evaluation Report JSON",
        data=export_report_json(ctrl.scenario_id, ctrl.observable_context.baseline_mode, eval_summary or {}, latest_ev),
        file_name=f"{ctrl.scenario_id}_evaluation_report.json",
        mime="application/json",
    )
    d3.download_button(
        "Download Scenario Config JSON",
        data=serialize_scenario_json(ctrl.config),
        file_name=f"{ctrl.scenario_id}_config.json",
        mime="application/json",
    )


# Unified top-level constant defined near module imports


def _status_badge_for_pump(op_status: str) -> tuple[str, StatusTone, str]:
    if op_status == "CONFIRMED_PUMPING":
        return "CONFIRMED PUMPING", "normal", "●"
    if op_status == "CONFIRMED_INACTIVE":
        return "CONFIRMED INACTIVE", "neutral", "○"
    if op_status == "PENDING_COMMAND":
        return "PENDING COMMAND", "warning", "⏳"
    if op_status == "UNAVAILABLE_TELEMETRY":
        return "UNAVAILABLE TELEMETRY", "critical", "⚠"
    return "INITIALIZED", "info", "○"


def render_registered_pumping_controls(ctrl: DigitalTwinController, flow_unit: str) -> None:
    """Stage 3C/3D.1 — Compact registered pumping control cards & future schedule editor."""
    render_page_header(
        "Registered Pumping Controls",
        "Operational telemetry, manual pump commands, and future pumping schedules for registered borewells.",
        badge_html=status_pill_html("OPERATIONAL ONLY", tone="info", symbol="●"),
    )

    feedback = st.session_state.pop("aquatrace_cmd_feedback", None)
    if feedback:
        st.success(feedback)

    pump_states = ctrl.get_registered_pump_states()
    if not pump_states:
        render_empty_state("No Registered Borewells", "No registered monitored borewells are configured in the active scenario.")
        return

    has_next = ctrl.session.clock.has_next()
    t_now = ctrl.session.clock.current_time_days
    t_eff = ctrl.get_earliest_effective_command_time_days() if has_next else None

    aq_name_map = {a.aquifer_id: a.name for a in ctrl.observable_context.aquifer.get_solved_aquifers()}
    active_count = sum(1 for ps in pump_states if ps.get("operational_status") == "CONFIRMED_PUMPING")
    valid_flows = [float(ps["latest_measured_flow_m3_per_day"]) for ps in pump_states if ps.get("latest_measured_flow_m3_per_day") is not None]
    valid_vols = [float(ps["registered_cumulative_volume_m3"]) for ps in pump_states if ps.get("registered_cumulative_volume_m3") is not None]
    coverage_incomplete = len(valid_flows) < len(pump_states)

    render_kpi_row(
        [
            {"label": "Registered Wells", "value": str(len(pump_states))},
            {"label": "Confirmed Active", "value": f"{active_count} / {len(pump_states)}"},
            {
                "label": "Total Valid Flow",
                "value": format_flow_rate(sum(valid_flows), flow_unit) if valid_flows else "Unavailable",
                "sub": f"{len(valid_flows)}/{len(pump_states)} valid channels" if coverage_incomplete else "Full coverage",
                "secondary": True,
            },
            {
                "label": "Registered Volume",
                "value": f"{sum(valid_vols):.1f} m3" if valid_vols else "Unavailable",
                "sub": f"Eff. Cmd Time: {t_eff:.4f} d" if t_eff is not None else "Simulation Ended",
                "secondary": True,
            },
        ]
    )

    if not has_next:
        st.warning("Simulation has reached its end duration. Reset or switch scenarios to issue new pump commands.")

    cols = st.columns(2 if len(pump_states) > 1 else 1)
    for idx_w, ps in enumerate(pump_states):
        w_id = str(ps["well_id"])
        aq_id = str(ps.get("aquifer_layer_id") or ctrl.observable_context.aquifer.default_aquifer_id)
        aq_name = aq_name_map.get(aq_id, aq_id)
        scr_top = ps.get("screen_top_depth_m")
        scr_bot = ps.get("screen_bottom_depth_m")
        scr_str = f"{scr_top:.1f}–{scr_bot:.1f} m bgl" if (scr_top is not None and scr_bot is not None) else "Unspecified"
        op_status = str(ps.get("operational_status", "UNINITIALIZED"))
        badge_lbl, badge_tone, badge_sym = _status_badge_for_pump(op_status)
        meas_flow = ps.get("latest_measured_flow_m3_per_day")
        meas_vol = ps.get("registered_cumulative_volume_m3")
        req_on = bool(ps.get("is_on", False))
        req_rate = float(ps.get("target_rate_m3_per_day") or 0.0)
        applied_at = ps.get("applied_at_sim_time_days")

        with cols[idx_w % len(cols)]:
            with st.container(border=True):
                render_well_card_header(
                    display_name=str(ps["label"]),
                    internal_id=w_id,
                    aquifer_name=aq_name,
                    status_label=badge_lbl,
                    status_tone=badge_tone,
                    status_symbol=badge_sym,
                )
                render_kpi_row(
                    [
                        {
                            "label": "Measured Flow",
                            "value": format_flow_rate(float(meas_flow), flow_unit) if meas_flow is not None else "Unavailable",
                            "secondary": True,
                        },
                        {
                            "label": "Extracted Volume",
                            "value": f"{float(meas_vol):.2f} m3" if meas_vol is not None else "Unavailable",
                            "secondary": True,
                        },
                    ]
                )
                render_metadata_grid(
                    [
                        ("Requested State", f"{'ON' if req_on else 'OFF'} @ {req_rate:.1f} m3/d"),
                        ("Screen Interval", scr_str),
                        ("Telemetry Quality", str(ps.get("flow_status", "UNINITIALIZED"))),
                        ("Effective Cmd Time", f"{float(applied_at):.4f} d" if applied_at is not None else "Preset / None"),
                    ]
                )

                cmd_col1, cmd_col2 = st.columns([1.0, 1.2])
                action_choice = cmd_col1.radio(
                    "Command",
                    options=["Start Pump (ON)", "Stop Pump (OFF)"],
                    index=0 if req_on else 1,
                    horizontal=True,
                    key=f"pump_action_{ctrl.scenario_id}_{w_id}",
                )
                default_rate = req_rate if req_rate > 0.0 else 150.0
                rate_input = cmd_col2.number_input(
                    "Target Rate (m3/d, demo max 5000)",
                    min_value=0.0,
                    max_value=_DEMO_MAX_RATE_M3_PER_DAY,
                    value=float(min(max(default_rate, 0.0), _DEMO_MAX_RATE_M3_PER_DAY)),
                    step=10.0,
                    key=f"pump_rate_{ctrl.scenario_id}_{w_id}",
                )
                st.caption(f"Conversion: {rate_input * 1000.0 / 1440.0:.2f} L/min (canonical: m3/d; non-regulatory demo limit)")

                if st.button(
                    "Apply Command",
                    type="primary",
                    key=f"btn_apply_pump_{ctrl.scenario_id}_{w_id}",
                    disabled=not has_next,
                    width="stretch",
                ):
                    want_on = action_choice.startswith("Start")
                    try:
                        if not math.isfinite(rate_input) or rate_input < 0.0:
                            raise ValueError("Extraction rate must be finite and >= 0.")
                        if want_on and rate_input <= 0.0:
                            raise ValueError("Explicit ON command requires rate > 0.0 m3/day. Select Stop Pump (OFF) to stop.")
                        res = ctrl.set_well_pump_state(
                            w_id,
                            is_on=want_on,
                            rate_m3_per_day=float(rate_input) if want_on else 0.0,
                            override_future_events=True,
                            max_rate_m3_per_day=_DEMO_MAX_RATE_M3_PER_DAY,
                        )
                        st.session_state["aquatrace_cmd_feedback"] = (
                            f"Command accepted for `{w_id}`: {'ON' if want_on else 'OFF'} at "
                            f"{float(res['target_rate_m3_per_day']):.1f} m3/d "
                            f"(requested at t={t_now:.4f} d, effective at t={float(res['applied_at_sim_time_days']):.4f} d)."
                        )
                        st.session_state["aquatrace_skip_next_tick"] = True
                        st.rerun()
                    except (ValueError, RuntimeError) as exc:
                        st.error(f"Command rejected: {exc}")

                with st.expander(f"Future Pumping Schedule — {w_id}", expanded=False):
                    sched = ctrl.get_registered_well_schedule(w_id)
                    if sched:
                        sched_rows = [
                            {
                                "Time (days)": round(ev.time_days, 6),
                                "Rate (m3/d)": round(ev.rate_m3_per_day, 2),
                                "Period": "Historical / Active" if ev.time_days <= t_now + 1e-12 else "Pending Future",
                            }
                            for ev in sched
                        ]
                        st.dataframe(pd.DataFrame(sched_rows), width="stretch", hide_index=True)
                    else:
                        st.caption("No schedule entries recorded.")

                    s1, s2 = st.columns(2)
                    min_future_t = float(t_eff) if t_eff is not None else float(t_now)
                    sched_start = s1.number_input(
                        "Future Start Time (d)",
                        min_value=0.0,
                        max_value=float(ctrl.config.duration_days),
                        value=min(float(ctrl.config.duration_days), round(min_future_t + 0.05, 4)),
                        step=0.05,
                        key=f"sched_start_{ctrl.scenario_id}_{w_id}",
                    )
                    sched_rate = s2.number_input(
                        "Scheduled Rate (m3/d)",
                        min_value=0.0,
                        max_value=_DEMO_MAX_RATE_M3_PER_DAY,
                        value=180.0,
                        step=10.0,
                        key=f"sched_rate_{ctrl.scenario_id}_{w_id}",
                    )
                    s3, s4 = st.columns(2)
                    use_stop = s3.checkbox("Include Stop Time", value=False, key=f"sched_use_stop_{ctrl.scenario_id}_{w_id}")
                    sched_stop = s3.number_input(
                        "Future Stop Time (d)",
                        min_value=0.0,
                        max_value=float(ctrl.config.duration_days),
                        value=min(float(ctrl.config.duration_days), round(min_future_t + 0.25, 4)),
                        step=0.05,
                        disabled=not use_stop,
                        key=f"sched_stop_{ctrl.scenario_id}_{w_id}",
                    )
                    sched_mode = s4.radio(
                        "Schedule Mode",
                        options=["Replace future schedule", "Append to future schedule"],
                        index=0,
                        key=f"sched_mode_{ctrl.scenario_id}_{w_id}",
                    )
                    if st.button(
                        "Add Scheduled Event",
                        key=f"btn_add_sched_{ctrl.scenario_id}_{w_id}",
                        disabled=not has_next,
                    ):
                        try:
                            if t_eff is None or sched_start < t_eff - 1e-12:
                                raise ValueError(
                                    f"Start time {sched_start:.4f} d must be >= earliest effective time {min_future_t:.4f} d."
                                )
                            if not math.isfinite(sched_rate) or sched_rate <= 0.0:
                                raise ValueError("Scheduled extraction rate must be finite and > 0.0 m3/day.")
                            events = [PumpingStepEvent(time_days=float(sched_start), rate_m3_per_day=float(sched_rate))]
                            if use_stop:
                                if sched_stop <= sched_start:
                                    raise ValueError("Future stop time must be strictly greater than start time.")
                                events.append(PumpingStepEvent(time_days=float(sched_stop), rate_m3_per_day=0.0))
                            replace_flag = sched_mode.startswith("Replace")
                            ctrl.apply_runtime_pumping_schedule(
                                w_id,
                                events,
                                replace_future=replace_flag,
                                max_rate_m3_per_day=_DEMO_MAX_RATE_M3_PER_DAY,
                            )
                            st.session_state["aquatrace_cmd_feedback"] = (
                                f"Scheduled {len(events)} future event(s) for `{w_id}` "
                                f"({'replaced future' if replace_flag else 'appended'}; historical entries preserved)."
                            )
                            st.session_state["aquatrace_skip_next_tick"] = True
                            st.rerun()
                        except (ValueError, RuntimeError) as exc:
                            st.error(f"Schedule rejected: {exc}")


def render_hidden_extraction_sandbox(ctrl: DigitalTwinController) -> None:
    """Stage 3D/3D.1 — Layer E Simulation Sandbox for hidden-source experiment controls & ground-truth 3D."""
    st.markdown("## SIMULATION SANDBOX — GROUND TRUTH AND EXPERIMENT CONTROLS")
    st.warning(
        "**ISOLATED DEMONSTRATION SANDBOX (LAYER A/E ONLY):** Hidden extraction sources configured here are known "
        "only to the simulation demonstrator and are **never** supplied to the operational detector, registered pumping "
        "cards, or operational 3D view. Hidden extraction affects operational outputs solely through resulting hydraulic "
        "and telemetry responses. This local sandbox is a logical demonstration boundary, not a production security control."
    )

    sb_feedback = st.session_state.pop("aquatrace_sandbox_feedback", None)
    if sb_feedback:
        st.success(sb_feedback)

    hidden_states = ctrl.get_sandbox_hidden_well_states()
    if not hidden_states:
        render_empty_state(
            "No Configured Hidden Sources",
            f"Scenario {ctrl.scenario_id} has no hidden extraction sources. Switch to S14 (recommended multi-aquifer anomaly demo), S03, or S06 to experiment.",
        )
        return

    has_next = ctrl.session.clock.has_next()
    t_now = ctrl.session.clock.current_time_days
    t_eff = ctrl.get_earliest_effective_command_time_days() if has_next else None
    aq_name_map = {a.aquifer_id: a.name for a in ctrl.observable_context.aquifer.get_solved_aquifers()}

    hidden_ids = [str(hs["well_id"]) for hs in hidden_states]
    selected_hw = st.selectbox(
        "Select Configured Hidden Source",
        options=hidden_ids,
        key=f"sandbox_hw_select_{ctrl.scenario_id}",
    )
    hs = next(item for item in hidden_states if item["well_id"] == selected_hw)
    hw_aq_id = str(hs.get("aquifer_layer_id") or ctrl.observable_context.aquifer.default_aquifer_id)
    hw_aq_name = aq_name_map.get(hw_aq_id, hw_aq_id)

    is_active_eff = bool(hs["is_active_effective"])
    eff_pill = status_pill_html(
        f"ACTIVE ({float(hs['effective_rate_m3_per_day']):.1f} m3/d)" if is_active_eff else "STOPPED (0.0 m3/d)",
        tone="critical" if is_active_eff else "neutral",
        symbol="▲" if is_active_eff else "■",
    )
    st.markdown(f"<div style='margin:4px 0 8px 0;'>Effective Hidden Truth State: {eff_pill}</div>", unsafe_allow_html=True)

    gt_rate = hs.get("latest_gt_rate_m3_per_day")
    gt_vol = hs.get("latest_gt_volume_m3")
    render_metadata_grid(
        [
            ("Hidden Source", f"{hs['label']} ({selected_hw})"),
            ("Aquifer Assignment", f"{hw_aq_name} ({hw_aq_id})"),
            ("Coordinates", f"({float(hs['x_m']):.1f} m, {float(hs['y_m']):.1f} m)"),
            ("Earliest Effective Cmd Time", f"{t_eff:.4f} d" if t_eff is not None else "Simulation Ended"),
            ("Latest GT Rate", f"{float(gt_rate):.1f} m3/d" if gt_rate is not None else "Unstepped"),
            ("Latest GT Volume", f"{float(gt_vol):.2f} m3" if gt_vol is not None else "Unstepped"),
        ]
    )

    c1, c2, c3 = st.columns([1.3, 1.0, 1.0])
    default_hw_rate = float(hs["effective_rate_m3_per_day"]) if float(hs["effective_rate_m3_per_day"]) > 0.0 else 220.0
    hw_rate_input = c1.number_input(
        "Hidden Extraction Rate (m3/day)",
        min_value=0.0,
        max_value=_DEMO_MAX_RATE_M3_PER_DAY,
        value=min(max(default_hw_rate, 0.0), _DEMO_MAX_RATE_M3_PER_DAY),
        step=10.0,
        key=f"sandbox_rate_{ctrl.scenario_id}_{selected_hw}",
    )
    override_preset = c1.checkbox(
        "Override future preset hidden schedule",
        value=True,
        help="When checked, replaces pending future preset events while preserving historical events.",
        key=f"sandbox_override_{ctrl.scenario_id}_{selected_hw}",
    )

    if c2.button(
        "Activate Hidden Extraction",
        type="primary",
        key=f"btn_sandbox_start_{ctrl.scenario_id}_{selected_hw}",
        disabled=not has_next,
        width="stretch",
    ):
        try:
            if not math.isfinite(hw_rate_input) or hw_rate_input <= 0.0:
                raise ValueError("Hidden extraction activation requires rate > 0.0 m3/day.")
            ev = ctrl.set_hidden_sandbox_well_state(
                selected_hw,
                is_on=True,
                rate_m3_per_day=float(hw_rate_input),
                override_future_events=override_preset,
            )
            st.session_state["aquatrace_sandbox_feedback"] = (
                f"Hidden source `{selected_hw}` scheduled ON at {ev.rate_m3_per_day:.1f} m3/d "
                f"(effective at t={ev.time_days:.4f} d)."
            )
            st.session_state["aquatrace_skip_next_tick"] = True
            st.rerun()
        except (ValueError, RuntimeError) as exc:
            st.error(f"Sandbox command rejected: {exc}")

    if c3.button(
        "Stop Hidden Extraction",
        key=f"btn_sandbox_stop_{ctrl.scenario_id}_{selected_hw}",
        disabled=not has_next,
        width="stretch",
    ):
        try:
            ev = ctrl.set_hidden_sandbox_well_state(
                selected_hw,
                is_on=False,
                rate_m3_per_day=0.0,
                override_future_events=override_preset,
            )
            st.session_state["aquatrace_sandbox_feedback"] = (
                f"Hidden source `{selected_hw}` scheduled OFF (effective at t={ev.time_days:.4f} d). "
                "Note: stopping hidden extraction does not immediately confirm hydraulic recovery."
            )
            st.session_state["aquatrace_skip_next_tick"] = True
            st.rerun()
        except (ValueError, RuntimeError) as exc:
            st.error(f"Sandbox command rejected: {exc}")

    col_p, col_r = st.columns(2)
    with col_p:
        render_section_heading("Preset Hidden Schedule", "Original immutable scenario schedule.")
        preset_rows = [{"Time (d)": ev.time_days, "Rate (m3/d)": ev.rate_m3_per_day} for ev in hs["preset_schedule"]]
        st.dataframe(pd.DataFrame(preset_rows) if preset_rows else pd.DataFrame(columns=["Time (d)", "Rate (m3/d)"]), width="stretch", hide_index=True)
    with col_r:
        render_section_heading("Active Runtime Hidden Schedule", "Live schedule reflecting sandbox interventions.")
        rt_rows = [
            {
                "Time (d)": ev.time_days,
                "Rate (m3/d)": ev.rate_m3_per_day,
                "Status": "Historical / Active" if ev.time_days <= t_now + 1e-12 else "Pending Future",
            }
            for ev in hs["runtime_schedule"]
        ]
        st.dataframe(pd.DataFrame(rt_rows) if rt_rows else pd.DataFrame(columns=["Time (d)", "Rate (m3/d)", "Status"]), width="stretch", hide_index=True)

    render_section_heading("Sandbox 3D Ground-Truth Visualization (Layer A)", "Privileged simulation truth; hidden from operational views.")
    if ctrl.telemetry_frames:
        last_idx = len(ctrl.telemetry_frames) - 1
        solved_aqs = ctrl.observable_context.aquifer.get_solved_aquifers()
        truth_fields = {
            aq.aquifer_id: ctrl.get_3d_field(last_idx, "simulation_truth", aquifer_id=aq.aquifer_id)
            for aq in solved_aqs
        }
        truth_fields = {k: v for k, v in truth_fields.items() if v is not None}
        fig_truth = build_aquifer_3d_figure(
            field=next(iter(truth_fields.values()), None),
            mode="simulation_truth",
            observable_context=ctrl.observable_context,
            truth_config=ctrl.config,
            aquifer_fields=truth_fields,
            view_style="cutaway",
            latest_telemetry=ctrl.telemetry_frames[last_idx],
            latest_residuals=ctrl.residual_frames[last_idx],
            latest_detections=ctrl.detection_frames[last_idx],
            reconstructed_wells=ctrl.reconstructed_well_history[last_idx],
            uirevision_key=f"sandbox_truth:{ctrl.scenario_id}",
            height=500,
            show_title=False,
        )
        render_persistent_plotly_chart(fig_truth, key="sandbox_truth_3d_chart", height=500)
    else:
        render_empty_state("No Ground-Truth Field Yet", "Step the simulation at least once to render the Layer A full simulated hydraulic field.")


def render_operational_events_view(ctrl: DigitalTwinController) -> None:
    """Stage 3G — Operational Event Segmentation, Timeline & Synchronized Diagnostics."""
    render_page_header(
        "Operational Events & Timeline",
        "Per-aquifer hydraulic event segmentation, state transitions, and extrema diagnostics (strictly observable).",
        badge_html=status_pill_html("EVENT SEGMENTER", tone="info", symbol="●"),
    )
    if not ctrl.telemetry_frames:
        render_empty_state("No Operational Events Yet", "Advance the simulation to record operational pumping, baseline, recovery, and discrepancy events.")
        return

    solved_aqs = ctrl.observable_context.aquifer.get_solved_aquifers()
    aq_name_map = {a.aquifer_id: a.name for a in solved_aqs}
    all_events = ctrl.get_operational_events(include_milestones=True)
    active_events = [e for e in all_events if e.is_active]
    historical_events = [e for e in all_events if not e.is_active]

    latest_snaps = ctrl.event_snapshots[-1] if ctrl.event_snapshots else {}
    affected_all = sorted({pz for ev in active_events for pz in ev.affected_piezometers})

    render_kpi_row(
        [
            {"label": "Total Emitted Records", "value": str(len(all_events))},
            {"label": "Active Segments", "value": str(len(active_events)), "secondary": True},
            {"label": "Historical / Closed", "value": str(len(historical_events)), "secondary": True},
            {"label": "Active Affected PZs", "value": str(len(affected_all)), "secondary": True},
        ]
    )

    # Per-aquifer active event overview cards
    aq_cols = st.columns(len(solved_aqs) if len(solved_aqs) > 1 else 1)
    for idx_aq, aq in enumerate(solved_aqs):
        snap = latest_snaps.get(aq.aquifer_id)
        active_seg = next((e for e in active_events if e.aquifer_id == aq.aquifer_id), None)
        with aq_cols[idx_aq % len(aq_cols)]:
            with st.container(border=True):
                st_str = snap.active_state.value if snap else "UNAVAILABLE"
                tone: StatusTone = "critical" if st_str == "POSSIBLE_UNEXPLAINED_EXTRACTION" else ("warning" if st_str in ("AMBIGUOUS_RESPONSE", "SENSOR_QUALITY_WARNING") else ("normal" if st_str in ("ACTIVE_PUMPING", "RECOVERY") else "neutral"))
                st.markdown(f"<div class='aq-card-title'>{aq.name} ({aq.aquifer_id})</div>", unsafe_allow_html=True)
                st.markdown(f"<div style='margin:6px 0;'>{status_pill_html(st_str, tone=tone, symbol='●')}</div>", unsafe_allow_html=True)
                render_metadata_grid(
                    [
                        ("Affected Piezometers", ", ".join(active_seg.affected_piezometers) if (active_seg and active_seg.affected_piezometers) else "None / Unavailable"),
                        ("Discrepancy Strength", active_seg.hydraulic_discrepancy_strength if active_seg else "Unavailable"),
                        ("Current Duration", f"{active_seg.duration_days:.4f} d" if active_seg else "N/A"),
                        ("Recovery Status", active_seg.recovery_status if active_seg else "NOT_APPLICABLE"),
                        ("Cause Attribution", active_seg.cause_attribution if active_seg else "UNDETERMINED"),
                    ]
                )

    if not all_events:
        render_empty_state("No Event Segments Emitted", "Continue stepping the simulation to emit operational event records.")
        return

    # Interactive Event Selection & Chronological Timeline
    event_labels = {
        ev.event_id: f"[{ev.aquifer_id}] {ev.event_state.value} ({ev.start_time_days:.3f}–{ev.end_time_days:.3f} d) — {ev.resolution_status}"
        for ev in all_events
    }
    selected_ev_id = st.selectbox(
        "Select Operational Event Record",
        options=[ev.event_id for ev in all_events],
        index=len(all_events) - 1,
        format_func=lambda eid: event_labels.get(eid, eid),
        key=f"ev_select_{ctrl.scenario_id}",
    )
    sel_ev = next(ev for ev in all_events if ev.event_id == selected_ev_id)

    st.plotly_chart(
        build_operational_event_timeline_figure(
            all_events,
            aq_name_map,
            selected_event_id=selected_ev_id,
            uirevision=f"ev_timeline:{ctrl.scenario_id}",
        ),
        width="stretch",
        key="ev_timeline_chart",
    )

    # Event Details
    render_section_heading(f"Event Details — {sel_ev.event_id}", f"{aq_name_map.get(sel_ev.aquifer_id, sel_ev.aquifer_id)} ({sel_ev.aquifer_id})")
    max_res_str = f"{sel_ev.max_positive_residual_m:+.4f} m ({sel_ev.max_residual_piezometer_id} @ t={sel_ev.max_residual_timestamp_days:.4f} d)" if sel_ev.max_positive_residual_m is not None else "Unavailable"
    unc_res_str = f"±{sel_ev.uncertainty_at_max_residual_m:.4f} m" if sel_ev.uncertainty_at_max_residual_m is not None else "Unavailable"
    max_z_str = f"{sel_ev.max_z_score:+.3f} ({sel_ev.max_z_piezometer_id} @ t={sel_ev.max_z_timestamp_days:.4f} d)" if sel_ev.max_z_score is not None else "Unavailable"
    res_at_z_str = f"{sel_ev.residual_at_max_z_m:+.4f} m" if sel_ev.residual_at_max_z_m is not None else "Unavailable"

    render_metadata_grid(
        [
            ("Event Identifier", sel_ev.event_id),
            ("Aquifer", f"{aq_name_map.get(sel_ev.aquifer_id, sel_ev.aquifer_id)} ({sel_ev.aquifer_id})"),
            ("Start / End Time", f"{sel_ev.start_time_days:.4f} d → {sel_ev.end_time_days:.4f} d"),
            ("Duration", f"{sel_ev.duration_days:.4f} d"),
            ("Affected Piezometers", ", ".join(sel_ev.affected_piezometers) or "None"),
            ("Spatial Consistency", sel_ev.spatial_consistency),
            ("Peak Positive Residual", max_res_str),
            ("Uncertainty at Peak Residual", unc_res_str),
            ("Peak Standardized Residual (z)", max_z_str),
            ("Residual at Peak z", res_at_z_str),
            ("Resolution Status", sel_ev.resolution_status),
            ("Recovery Status", sel_ev.recovery_status),
            ("Completion / Closure", sel_ev.completion_status),
            ("Cause Attribution", sel_ev.cause_attribution),
        ]
    )
    if sel_ev.explanation:
        st.markdown(f"**Operational Explanation:** {sel_ev.explanation}")
    if sel_ev.alternative_explanations:
        with st.expander("Alternative Explanations & Limitations", expanded=False):
            for alt in sel_ev.alternative_explanations:
                st.markdown(f"- {alt}")
            for lim in sel_ev.limitations:
                st.caption(f"Limitation: {lim}")

    # Synchronized Charts for Selected Event Interval
    ev_pzs = [
        p.piezometer_id
        for p in ctrl.observable_context.piezometers
        if (p.aquifer_layer_id or ctrl.observable_context.aquifer.default_aquifer_id) == sel_ev.aquifer_id
    ]
    chart_pz = (sel_ev.affected_piezometers[0] if sel_ev.affected_piezometers else (ev_pzs[0] if ev_pzs else ctrl.selected_point_id))
    df_ev = ctrl.get_observable_timeseries_df(chart_pz)
    ev_interval = [(sel_ev.start_time_days, sel_ev.end_time_days)] if sel_ev.end_time_days > sel_ev.start_time_days else []
    ev_transitions = _extract_transition_times(ctrl, sel_ev.aquifer_id)

    c1, c2 = st.columns(2)
    with c1:
        st.plotly_chart(
            build_head_comparison_figure(
                df_ev,
                chart_pz,
                include_truth=False,
                transition_times=ev_transitions,
                anomaly_intervals=ev_interval,
                uirevision=f"ev_head:{ctrl.scenario_id}:{selected_ev_id}",
            ),
            width="stretch",
            key="ev_head_chart",
        )
    with c2:
        st.plotly_chart(
            build_residual_uncertainty_figure(
                df_ev,
                chart_pz,
                anomaly_intervals=ev_interval,
                uirevision=f"ev_res:{ctrl.scenario_id}:{selected_ev_id}",
            ),
            width="stretch",
            key="ev_res_chart",
        )


def render_recovery_monitoring_view(ctrl: DigitalTwinController) -> None:
    """Stage 3G — Dedicated Observable Hydraulic Recovery Monitoring Panel."""
    render_page_header(
        "Hydraulic Recovery Monitoring",
        "Post-pumping hydraulic recovery phase, remaining drawdown, and model recovery envelope.",
        badge_html=status_pill_html("OBSERVABLE RECOVERY", tone="info", symbol="●"),
    )
    if not ctrl.recovery_frames:
        render_empty_state("Recovery Monitoring Awaiting Steps", "Advance the simulation to monitor hydraulic recovery status.")
        return

    pt_id = ctrl.selected_point_id
    latest_rec = ctrl.recovery_frames[-1].get(pt_id)
    pz_obj = next((p for p in ctrl.observable_context.piezometers if p.piezometer_id == pt_id), None)
    pz_aq = (pz_obj.aquifer_layer_id or ctrl.observable_context.aquifer.default_aquifer_id) if pz_obj else ctrl.observable_context.aquifer.default_aquifer_id
    aq_events = ctrl.get_operational_events(aquifer_id=pz_aq, include_milestones=True)
    latest_ev_rec_status = aq_events[-1].recovery_status if aq_events else "NOT_APPLICABLE"
    latest_ev_res_status = aq_events[-1].resolution_status if aq_events else "ACTIVE"

    if latest_rec is None:
        render_empty_state("Recovery Unavailable", f"No recovery assessment recorded for `{pt_id}`.")
        return

    rec_pct_str = f"{latest_rec.recovery_percentage:.1f}%" if latest_rec.recovery_percentage is not None else "Not computable"
    rem_dd_str = f"{latest_rec.remaining_drawdown_m:.3f} m" if latest_rec.remaining_drawdown_m is not None else "Unavailable"
    exp_rem_str = f"{latest_rec.expected_remaining_drawdown_m:.3f} m" if latest_rec.expected_remaining_drawdown_m is not None else "Unavailable"
    dev_str = f"{latest_rec.recovery_deviation_m:+.3f} m" if latest_rec.recovery_deviation_m is not None else "Unavailable"

    render_kpi_row(
        [
            {"label": "Recovery Progress", "value": rec_pct_str},
            {"label": "Remaining Drawdown", "value": rem_dd_str, "secondary": True},
            {"label": "Expected Remaining", "value": exp_rem_str, "secondary": True},
            {"label": "Recovery Deviation", "value": dev_str, "secondary": True},
        ]
    )

    latest_feat_rec = ctrl.feature_frames[-1].get(pt_id) if ctrl.feature_frames else None
    latest_res_rec = ctrl.residual_frames[-1].points.get(pt_id) if ctrl.residual_frames else None
    elap_rec = latest_feat_rec.features.get("elapsed_recovery_days") if latest_feat_rec else None
    if elap_rec is None:
        rec_segs = [e for e in aq_events if e.event_state == SegmentedEventState.RECOVERY]
        if rec_segs:
            elap_rec = rec_segs[-1].duration_days
    rec_dur_str = f"{float(elap_rec):.3f} d" if elap_rec is not None else "Unavailable"
    res_head_str = (
        f"{latest_res_rec.head_residual_m:+.3f} m"
        if (latest_res_rec and latest_res_rec.head_residual_m is not None)
        else "Unavailable"
    )
    aff_pzs_list = sorted({p for ev in aq_events for p in ev.affected_piezometers if not ev.is_active or ev.event_state == SegmentedEventState.RECOVERY or ev.affected_piezometers})
    aff_pzs_str = ", ".join(aff_pzs_list) if aff_pzs_list else "None"

    cess_dd_str = f"{latest_rec.drawdown_at_cessation_m:.3f} m" if latest_rec.drawdown_at_cessation_m is not None else "Unavailable"
    rec_rate_str = f"{latest_rec.recovery_rate_m_per_day:+.3f} m/d" if latest_rec.recovery_rate_m_per_day is not None else "Unavailable"
    base_str = f"{latest_rec.pre_pumping_baseline_head_m:.3f} m" if latest_rec.pre_pumping_baseline_head_m is not None else "Unavailable"
    t50_str = f"{latest_rec.time_to_50pct_days:.3f} d" if latest_rec.time_to_50pct_days is not None else "Unavailable"
    t80_str = f"{latest_rec.time_to_80pct_days:.3f} d" if latest_rec.time_to_80pct_days is not None else "Unavailable"
    t90_str = f"{latest_rec.time_to_90pct_days:.3f} d" if latest_rec.time_to_90pct_days is not None else "Unavailable"

    render_metadata_grid(
        [
            ("Selected Piezometer", f"{pz_obj.label if pz_obj else pt_id} ({pt_id})"),
            ("Recovery Phase (Backend)", latest_rec.phase.value),
            ("Aquifer Event Recovery Status", latest_ev_rec_status),
            ("Event Resolution Status", latest_ev_res_status),
            ("Recovery Duration", rec_dur_str),
            ("Signed Residual Head (R_head)", res_head_str),
            ("Affected Piezometers (Aquifer)", aff_pzs_str),
            ("Pre-Pumping Baseline Head", base_str),
            ("Drawdown at Cessation", cess_dd_str),
            ("Observed Recovery Rate", rec_rate_str),
            ("Projected t50 / t80 / t90", f"{t50_str} / {t80_str} / {t90_str}"),
        ]
    )

    st.plotly_chart(build_recovery_figure(latest_rec), width="stretch", key="rec_mon_recovery_chart")
    st.info(
        "Scientific Interpretation: Simulation termination does NOT imply successful physical recovery; "
        "observational anomaly resolution during ongoing registered pumping does NOT constitute aquifer recovery; "
        "and observed hydraulic recovery does NOT prove long-term groundwater sustainability or full volume replenishment."
    )


def render_evidence_reports_view(ctrl: DigitalTwinController) -> None:
    """Stage 3H — Strictly Observable Operational Evidence Reports & Exports (JSON / Markdown / CSV)."""
    render_page_header(
        "Operational Evidence Reports",
        "Simulation-derived operational evidence summaries and validated exports (zero Layer A ground truth).",
        badge_html=status_pill_html("SIMULATION-DERIVED EVIDENCE", tone="info", symbol="●"),
    )
    if not ctrl.telemetry_frames:
        render_empty_state("No Reportable History", "Advance the simulation to generate operational event evidence reports.")
        return

    all_events = ctrl.get_operational_events(include_milestones=True)
    if not all_events:
        render_empty_state("No Operational Events", "No operational event segments have been emitted yet.")
        return

    is_provisional = ctrl.session.clock.has_next()
    prov_pill = status_pill_html(
        "PROVISIONAL (SIMULATION IN PROGRESS)" if is_provisional else "FINALIZED AT SIMULATION END",
        tone="warning" if is_provisional else "normal",
        symbol="⏳" if is_provisional else "✓",
    )
    st.markdown(f"<div style='margin:4px 0 8px 0;'>Report Status: {prov_pill}</div>", unsafe_allow_html=True)

    selected_rep_ev_id = st.selectbox(
        "Select Operational Event for Evidence Report",
        options=[ev.event_id for ev in all_events],
        index=len(all_events) - 1,
        format_func=lambda eid: next(
            (f"[{e.aquifer_id}] {e.event_state.value} ({e.start_time_days:.3f}–{e.end_time_days:.3f} d)" for e in all_events if e.event_id == eid),
            eid,
        ),
        key=f"rep_ev_select_{ctrl.scenario_id}",
    )
    sel_seg = next(e for e in all_events if e.event_id == selected_rep_ev_id)

    # Passive report generation & cached exports: never finalizes active events or advances simulation time
    report, json_bytes, md_bytes, csv_bytes = ctrl.get_cached_operational_report_and_exports(selected_rep_ev_id)

    render_section_heading(
        "Operational Report Preview",
        f"Report ID: {report.report_id} | Scenario: {ctrl.scenario_id} | Steps Recorded: {len(ctrl.telemetry_frames)} | Generated at t = {report.generated_at_sim_time_days:.4f} d",
    )
    render_metadata_grid(
        [
            ("Scenario & Event", f"{report.scenario_id} / {report.event_id} ({report.event_type.value})"),
            ("Monitoring Period", f"{report.start_time_days:.4f} d → {report.end_time_days:.4f} d (dur {report.duration_days:.4f} d)"),
            ("Aquifer", f"{report.aquifer_name} ({report.aquifer_id})"),
            ("Resolution & Recovery", f"{report.resolution_status} | {report.recovery_status} (incomplete={report.incomplete_recovery})"),
            ("Spatial Consistency", report.spatial_consistency),
            ("Discrepancy Strength", f"{report.hydraulic_discrepancy_strength} (Evidence: {report.evidence_level})"),
            ("Cause Attribution", report.cause_attribution),
            ("Sensor Quality Status", report.sensor_quality_status),
        ]
    )

    max_r_str = f"{report.max_positive_residual_m:+.4f} m ({report.max_residual_piezometer_id} @ t={report.max_residual_timestamp_days:.4f} d)" if report.max_positive_residual_m is not None else "Unavailable"
    max_z_str = f"{report.max_z_score:+.3f} ({report.max_z_piezometer_id} @ t={report.max_z_timestamp_days:.4f} d)" if report.max_z_score is not None else "Unavailable"
    render_metadata_grid(
        [
            ("Peak Positive Residual", max_r_str),
            ("Peak Standardized Residual", max_z_str),
        ]
    )

    if report.registered_pump_activity:
        st.markdown("**Registered Well Activity & Extracted Volume**")
        pump_rows = [
            {
                "Well": f"{pa.label} ({pa.well_id})",
                "Start Rate (m3/d)": pa.start_rate_m3_per_day,
                "End Rate (m3/d)": pa.end_rate_m3_per_day,
                "Max Rate (m3/d)": pa.max_rate_m3_per_day,
                "Reg. Volume Delta (m3)": pa.registered_volume_delta_m3,
                "Coverage": pa.coverage_status,
            }
            for pa in report.registered_pump_activity
        ]
        st.dataframe(pd.DataFrame(pump_rows), width="stretch", hide_index=True)

    st.markdown(f"**Explanation:** {report.explanation}")
    st.caption(f"Evidence Scope: {report.evidence_scope_note}")
    st.caption(f"Disclaimer: {report.disclaimer}")

    with st.expander("Piezometer Evidence, Alternative Explanations & Limitations", expanded=False):
        for pz_id, ru in report.residual_and_uncertainty.items():
            st.markdown(f"- **{pz_id}**: R_head={ru.head_residual_m}, sigma_R={ru.residual_uncertainty_m}, physics_z={ru.physics_z_score}, robust_z={ru.robust_stat_z_score}")
        if report.alternative_explanations:
            st.markdown("**Alternative Explanations:**")
            for alt in report.alternative_explanations:
                st.markdown(f"- {alt}")
        if report.limitations:
            st.markdown("**Scientific Limitations:**")
            for lim in report.limitations:
                st.caption(f"- {lim}")

    # Validated Operational Exports (JSON / Markdown / CSV)
    d1, d2, d3 = st.columns(3)
    d1.download_button(
        "Download Operational Report JSON",
        data=json_bytes,
        file_name=f"{ctrl.scenario_id}_{sel_seg.event_id}_operational_report.json",
        mime="application/json",
        width="stretch",
    )
    d2.download_button(
        "Download Operational Report Markdown",
        data=md_bytes,
        file_name=f"{ctrl.scenario_id}_{sel_seg.event_id}_operational_report.md",
        mime="text/markdown",
        width="stretch",
    )
    d3.download_button(
        "Download Operational Event CSV",
        data=csv_bytes,
        file_name=f"{ctrl.scenario_id}_{sel_seg.event_id}_operational_timeseries.csv",
        mime="text/csv",
        width="stretch",
    )
