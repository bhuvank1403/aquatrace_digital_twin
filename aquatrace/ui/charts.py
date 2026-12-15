"""Plotly 2D scientific time-series, residual uncertainty, fingerprint & spatial monitoring charts."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from aquatrace.schemas.detection import (
    BorewellFingerprint,
    DetectionOutput,
    DetectionState,
    HydraulicResidualFrame,
    OperationalEventSegment,
    RecoveryAssessment,
    SegmentedEventState,
)
from aquatrace.simulation.observable import ObservableSimulationContext
from aquatrace.ui.theme import get_plotly_theme_layout


def _apply_theme(fig: go.Figure, title: str, x_title: str, y_title: str, height: int = 250, uirevision: str | None = None) -> None:
    pt = get_plotly_theme_layout()
    fig.update_layout(
        title=dict(text=title, font=dict(size=13)),
        xaxis_title=x_title,
        yaxis_title=y_title,
        height=height,
        margin=dict(l=44, r=14, t=36, b=28),
        paper_bgcolor=pt["paper_bgcolor"],
        plot_bgcolor=pt["plot_bgcolor"],
        font=pt["font"],
        xaxis=dict(gridcolor="#26364B", zerolinecolor="#26364B"),
        yaxis=dict(gridcolor="#26364B", zerolinecolor="#26364B"),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0.0, font=dict(size=9)),
        uirevision=uirevision,
    )


def _add_intervals_and_transitions(
    fig: go.Figure,
    anomaly_intervals: list[tuple[float, float]] | None = None,
    transition_times: list[tuple[float, str]] | None = None,
    current_time_days: float | None = None,
) -> None:
    for t0, t1 in anomaly_intervals or []:
        fig.add_vrect(
            x0=t0,
            x1=max(t1, t0 + 1e-6),
            fillcolor="rgba(239, 68, 68, 0.14)",
            line_width=0,
            annotation_text="Operational Anomaly",
            annotation_position="top left",
            annotation_font=dict(size=9, color="#FCA5A5"),
        )
    for t_tr, lbl in transition_times or []:
        fig.add_vline(
            x=t_tr,
            line_dash="dot",
            line_color="#22D3EE",
            line_width=1.2,
            annotation_text=lbl,
            annotation_position="top right",
            annotation_font=dict(size=9, color="#67E8F9"),
        )
    if current_time_days is not None:
        fig.add_vline(
            x=current_time_days,
            line_dash="dash",
            line_color="#94A3B8",
            line_width=1.2,
            annotation_text=f"t={current_time_days:.3f}d",
            annotation_position="bottom right",
            annotation_font=dict(size=9, color="#CBD5E1"),
        )


def build_head_comparison_figure(
    df: pd.DataFrame,
    point_id: str,
    include_truth: bool = False,
    *,
    show_uncertainty_band: bool = True,
    current_time_days: float | None = None,
    transition_times: list[tuple[float, str]] | None = None,
    anomaly_intervals: list[tuple[float, float]] | None = None,
    uirevision: str | None = None,
) -> go.Figure:
    fig = go.Figure()
    if df.empty:
        _apply_theme(fig, f"Hydraulic Head Hydrograph — {point_id}", "Simulation Time (days)", "Hydraulic Head (m)", uirevision=uirevision)
        return fig

    ts = df["timestamp_days"]
    exp_h = df["expected_head_m"]

    if show_uncertainty_band and "residual_uncertainty_m" in df.columns:
        sig = df["residual_uncertainty_m"]
        fig.add_trace(
            go.Scatter(
                x=ts,
                y=exp_h + sig,
                mode="lines",
                line=dict(width=0),
                showlegend=False,
                hoverinfo="skip",
                connectgaps=False,
            )
        )
        fig.add_trace(
            go.Scatter(
                x=ts,
                y=exp_h - sig,
                mode="lines",
                fill="tonexty",
                fillcolor="rgba(56, 189, 248, 0.16)",
                line=dict(width=0),
                name="±1σ_R Expected-Response Uncertainty (Not a 95% CI)",
                connectgaps=False,
            )
        )

    fig.add_trace(
        go.Scatter(
            x=ts,
            y=exp_h,
            mode="lines",
            name="Expected Head H_expected (Registered Model) [m]",
            line=dict(color="#38bdf8", width=2.2),
            connectgaps=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=ts,
            y=df["observed_head_m"],
            mode="lines+markers",
            name=f"Observed Head ({point_id}) [m]",
            line=dict(color="#22c55e", width=2),
            marker=dict(size=4),
            connectgaps=False,
        )
    )
    if include_truth and "gt_true_head_m" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=ts,
                y=df["gt_true_head_m"],
                mode="lines",
                name="Ground Truth True Head [m] (Layer A)",
                line=dict(color="#ef4444", width=1.5, dash="dot"),
            )
        )

    _add_intervals_and_transitions(fig, anomaly_intervals=anomaly_intervals, transition_times=transition_times, current_time_days=current_time_days)
    _apply_theme(
        fig,
        f"Expected vs Observed Hydraulic Head — {point_id} (gaps = missing/unsampled)",
        "Simulation Time (days)",
        "Hydraulic Head (m)",
        height=265,
        uirevision=uirevision,
    )
    return fig


def build_drawdown_comparison_figure(
    df: pd.DataFrame,
    point_id: str,
    *,
    baseline_head_m: float | None = None,
    baseline_mode: str | None = None,
    transition_times: list[tuple[float, str]] | None = None,
    uirevision: str | None = None,
) -> go.Figure:
    fig = go.Figure()
    if df.empty:
        _apply_theme(fig, f"Drawdown Comparison — {point_id}", "Simulation Time (days)", "Drawdown (m)", uirevision=uirevision)
        return fig

    ts = df["timestamp_days"]
    fig.add_trace(
        go.Scatter(
            x=ts,
            y=df["expected_drawdown_m"],
            mode="lines",
            name="Expected Drawdown s_expected [m]",
            line=dict(color="#38bdf8", width=2.2),
            connectgaps=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=ts,
            y=df["observed_drawdown_m"],
            mode="lines+markers",
            name=f"Observed Drawdown ({point_id}) [m]",
            line=dict(color="#f59e0b", width=2),
            marker=dict(size=4),
            connectgaps=False,
        )
    )
    fig.add_hline(y=0.0, line_dash="dash", line_color="#64748b")
    _add_intervals_and_transitions(fig, transition_times=transition_times)
    base_note = f"Baseline: {baseline_head_m:.2f} m ({baseline_mode})" if baseline_head_m is not None else "Baseline unavailable"
    _apply_theme(
        fig,
        f"Drawdown Comparison — {point_id} ({base_note}; increasing drawdown = falling head)",
        "Simulation Time (days)",
        "Drawdown (m)",
        height=255,
        uirevision=uirevision,
    )
    return fig


def build_residual_uncertainty_figure(
    df: pd.DataFrame,
    point_id: str,
    *,
    anomaly_intervals: list[tuple[float, float]] | None = None,
    uirevision: str | None = None,
) -> go.Figure:
    fig = go.Figure()
    if df.empty:
        _apply_theme(fig, f"Signed Head Residual — {point_id}", "Simulation Time (days)", "Head Residual (m)", uirevision=uirevision)
        return fig

    ts = df["timestamp_days"]
    res = df["head_residual_m"]
    sig = df["residual_uncertainty_m"]
    upper = res + 3.0 * sig
    lower = res - 3.0 * sig

    fig.add_trace(
        go.Scatter(
            x=ts,
            y=upper,
            mode="lines",
            line=dict(width=0),
            showlegend=False,
            hoverinfo="skip",
            connectgaps=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=ts,
            y=lower,
            mode="lines",
            fill="tonexty",
            fillcolor="rgba(245, 158, 11, 0.16)",
            line=dict(width=0),
            name="±3σ_R Uncertainty-Derived Band (m)",
            connectgaps=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=ts,
            y=res,
            mode="lines",
            name="Signed Residual R_head = H_exp - H_obs [m]",
            line=dict(color="#f59e0b", width=2.2),
            connectgaps=False,
        )
    )
    fig.add_hline(y=0.0, line_dash="dash", line_color="#94a3b8")
    _add_intervals_and_transitions(fig, anomaly_intervals=anomaly_intervals)
    _apply_theme(
        fig,
        f"Signed Head Residual R_head = H_expected - H_observed ({point_id}) [+ = Lower Observed Head]",
        "Simulation Time (days)",
        "Head Residual (m)",
        height=255,
        uirevision=uirevision,
    )
    return fig


def build_standardized_residual_figure(
    ts: list[float],
    z_scores: list[float | None],
    states: list[DetectionState | None],
    persistence_steps: list[int],
    point_id: str,
    *,
    anomaly_intervals: list[tuple[float, float]] | None = None,
    uirevision: str | None = None,
) -> go.Figure:
    fig = go.Figure()
    if not ts:
        _apply_theme(fig, f"Standardized Residual z = R / σ_R — {point_id}", "Simulation Time (days)", "Standardized Residual z (dimensionless)", uirevision=uirevision)
        return fig

    fig.add_trace(
        go.Scatter(
            x=ts,
            y=z_scores,
            mode="lines",
            name="Physics Standardized Residual z = R / σ_R",
            line=dict(color="#22D3EE", width=2.0),
            connectgaps=False,
        )
    )

    # Overlay state markers using actual backend DetectionState (no UI recomputation)
    state_groups = [
        ("Normal", [DetectionState.NORMAL, DetectionState.RECOVERING], "#22C55E", "circle"),
        ("Possible Unexplained Drawdown", [DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN], "#EF4444", "diamond"),
        ("Ambiguous / Equipment / Recovery Dev.", [DetectionState.EQUIPMENT_ANOMALY, DetectionState.RECOVERY_DEVIATION], "#F59E0B", "diamond-open"),
        ("Sensor Fault / Insufficient", [DetectionState.SENSOR_FAULT, DetectionState.INSUFFICIENT_EVIDENCE], "#A78BFA", "x"),
    ]
    for grp_name, target_states, col, sym in state_groups:
        gx, gy, gtxt = [], [], []
        for t_val, z_val, st_val, p_cnt in zip(ts, z_scores, states, persistence_steps):
            if st_val in target_states and z_val is not None:
                gx.append(t_val)
                gy.append(z_val)
                gtxt.append(f"State: {st_val.value}<br>Persistence: {p_cnt} steps")
        if gx:
            fig.add_trace(
                go.Scatter(
                    x=gx,
                    y=gy,
                    mode="markers",
                    name=grp_name,
                    marker=dict(size=6, color=col, symbol=sym),
                    text=gtxt,
                    hovertemplate="t=%{x:.4f} d<br>z=%{y:+.2f}<br>%{text}<extra></extra>",
                )
            )

    fig.add_hline(y=3.0, line_dash="dot", line_color="#EF4444", annotation_text="+3σ Reference", annotation_position="top left")
    fig.add_hline(y=0.0, line_dash="dash", line_color="#64748b")
    _add_intervals_and_transitions(fig, anomaly_intervals=anomaly_intervals)
    _apply_theme(
        fig,
        f"Standardized Residual & Backend Detection State — {point_id} (dimensionless)",
        "Simulation Time (days)",
        "Standardized Residual z (dimensionless)",
        height=255,
        uirevision=uirevision,
    )
    return fig


def build_flow_telemetry_figure(
    df: pd.DataFrame,
    well_ids: list[str],
    include_truth: bool = False,
    *,
    transition_times: list[tuple[float, str]] | None = None,
    uirevision: str | None = None,
) -> go.Figure:
    fig = go.Figure()
    if df.empty:
        _apply_theme(fig, "Registered Pumping Rate Telemetry (m³/day)", "Simulation Time (days)", "Flow Rate (m³/day)", height=230, uirevision=uirevision)
        return fig
    for w_id in well_ids:
        col = f"{w_id}_flow_m3_per_day"
        if col in df.columns:
            fig.add_trace(
                go.Scatter(
                    x=df["timestamp_days"],
                    y=df[col],
                    mode="lines",
                    name=f"{w_id} Registered Flow [m³/d]",
                    connectgaps=False,
                )
            )
        if include_truth and f"gt_{w_id}_actual_rate_m3_per_day" in df.columns:
            fig.add_trace(
                go.Scatter(
                    x=df["timestamp_days"],
                    y=df[f"gt_{w_id}_actual_rate_m3_per_day"],
                    mode="lines",
                    name=f"{w_id} TRUE Rate [m³/d] (Layer A)",
                    line=dict(dash="dot"),
                )
            )
    if include_truth:
        for col in df.columns:
            if col.startswith("gt_") and col.endswith("_actual_rate_m3_per_day"):
                w_name = col.removeprefix("gt_").removesuffix("_actual_rate_m3_per_day")
                if w_name not in well_ids:
                    fig.add_trace(
                        go.Scatter(
                            x=df["timestamp_days"],
                            y=df[col],
                            mode="lines",
                            name=f"HIDDEN {w_name} TRUE Rate [m³/d] (Layer A)",
                            line=dict(color="#ef4444", dash="dash"),
                        )
                    )
    _add_intervals_and_transitions(fig, transition_times=transition_times)
    _apply_theme(
        fig,
        "Registered Pumping Rate Telemetry (m³/day) — Not Total Aquifer Extraction",
        "Simulation Time (days)",
        "Flow Rate (m³/day)",
        height=230,
        uirevision=uirevision,
    )
    return fig


def build_multi_pz_head_comparison_figure(
    series_by_pz: dict[str, tuple[str, list[float], list[float | None], list[float | None]]],
    aquifer_name: str,
    *,
    uirevision: str | None = None,
) -> go.Figure:
    """Compare observed & expected heads across piezometers within one aquifer."""
    fig = go.Figure()
    palette = ["#22C55E", "#22D3EE", "#F59E0B", "#A78BFA"]
    for idx, (pz_id, (label, ts, exp_vals, obs_vals)) in enumerate(series_by_pz.items()):
        col = palette[idx % len(palette)]
        fig.add_trace(
            go.Scatter(
                x=ts,
                y=exp_vals,
                mode="lines",
                name=f"{label} Expected (m)",
                line=dict(color=col, width=1.6, dash="dot"),
                connectgaps=False,
            )
        )
        fig.add_trace(
            go.Scatter(
                x=ts,
                y=obs_vals,
                mode="lines",
                name=f"{label} Observed (m)",
                line=dict(color=col, width=2.2),
                connectgaps=False,
            )
        )
    _apply_theme(
        fig,
        f"Multi-Piezometer Head Comparison — {aquifer_name}",
        "Simulation Time (days)",
        "Hydraulic Head (m)",
        height=255,
        uirevision=uirevision,
    )
    return fig


def build_multi_pz_residual_comparison_figure(
    series_by_pz: dict[str, tuple[str, list[float], list[float | None]]],
    aquifer_name: str,
    *,
    metric: str = "residual_m",
    uirevision: str | None = None,
) -> go.Figure:
    """Compare signed residuals (m) OR standardized residuals (z) across piezometers on separate labeled axes."""
    fig = go.Figure()
    palette = ["#22C55E", "#22D3EE", "#F59E0B", "#A78BFA"]
    for idx, (pz_id, (label, ts, vals)) in enumerate(series_by_pz.items()):
        col = palette[idx % len(palette)]
        fig.add_trace(
            go.Scatter(
                x=ts,
                y=vals,
                mode="lines",
                name=label,
                line=dict(color=col, width=2.1),
                connectgaps=False,
            )
        )
    fig.add_hline(y=0.0, line_dash="dash", line_color="#64748b")
    if metric == "z_score":
        fig.add_hline(y=3.0, line_dash="dot", line_color="#EF4444", annotation_text="+3σ Reference")
        title = f"Multi-Piezometer Standardized Residuals z = R / σ_R — {aquifer_name}"
        y_title = "Standardized Residual z (dimensionless)"
    else:
        title = f"Multi-Piezometer Signed Residuals R_head — {aquifer_name}"
        y_title = "Signed Head Residual (m)"
    _apply_theme(fig, title, "Simulation Time (days)", y_title, height=250, uirevision=uirevision)
    return fig


def build_operational_monitoring_map(
    observable_context: ObservableSimulationContext,
    latest_residuals: HydraulicResidualFrame | None,
    latest_detections: dict[str, DetectionOutput] | None,
    *,
    uirevision: str | None = None,
) -> go.Figure:
    """Top-down operational spatial map (observable wells & piezometers only; zero hidden truth)."""
    fig = go.Figure()
    aq_name_map = {a.aquifer_id: a.name for a in observable_context.aquifer.get_solved_aquifers()}

    # Registered wells (square markers)
    wx, wy, wtxt, whover = [], [], [], []
    for w in observable_context.monitored_wells:
        aq_id = w.aquifer_layer_id or observable_context.aquifer.default_aquifer_id
        wx.append(w.x_m)
        wy.append(w.y_m)
        wtxt.append(w.well_id)
        whover.append(f"<b>Registered Well: {w.label}</b><br>ID: {w.well_id}<br>Aquifer: {aq_name_map.get(aq_id, aq_id)}<br>Coords: ({w.x_m:.1f}, {w.y_m:.1f}) m")
    if wx:
        fig.add_trace(
            go.Scatter(
                x=wx,
                y=wy,
                mode="markers+text",
                marker=dict(size=12, color="#22D3EE", symbol="square", line=dict(color="#0B1220", width=1.5)),
                text=wtxt,
                textposition="top center",
                name="Registered Borewells",
                hovertemplate="%{hovertext}<extra></extra>",
                hovertext=whover,
            )
        )

    # Piezometers (status-encoded markers)
    for p in observable_context.piezometers:
        aq_id = p.aquifer_layer_id or observable_context.aquifer.default_aquifer_id
        det = latest_detections.get(p.piezometer_id) if latest_detections else None
        res = latest_residuals.points.get(p.piezometer_id) if latest_residuals else None
        st_val = det.state if det else None
        col = "#22C55E"
        sym = "circle"
        if st_val == DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN:
            col, sym = "#EF4444", "diamond"
        elif st_val in (DetectionState.EQUIPMENT_ANOMALY, DetectionState.RECOVERY_DEVIATION):
            col, sym = "#F59E0B", "diamond-open"
        elif st_val in (DetectionState.SENSOR_FAULT, DetectionState.INSUFFICIENT_EVIDENCE):
            col, sym = "#A78BFA", "x"

        res_str = f"{res.head_residual_m:+.3f} m" if (res and res.head_residual_m is not None) else "Unavailable"
        st_str = st_val.value if st_val else "UNINITIALIZED"
        fig.add_trace(
            go.Scatter(
                x=[p.x_m],
                y=[p.y_m],
                mode="markers+text",
                marker=dict(size=12, color=col, symbol=sym, line=dict(color="#0B1220", width=1.5)),
                text=[f"{p.piezometer_id} ({res_str})"],
                textposition="bottom center",
                name=f"{p.piezometer_id} [{st_str}]",
                hovertemplate=(
                    f"<b>{p.label} ({p.piezometer_id})</b><br>"
                    f"Aquifer: {aq_name_map.get(aq_id, aq_id)}<br>"
                    f"Residual R_head: {res_str}<br>"
                    f"Status: {st_str}<extra></extra>"
                ),
            )
        )

    _apply_theme(
        fig,
        "Operational Monitoring Network Map (No Source Localization or Interpolated Field)",
        "Easting X (m)",
        "Northing Y (m)",
        height=265,
        uirevision=uirevision,
    )
    fig.update_yaxes(scaleanchor="x", scaleratio=1)
    return fig


def build_fingerprint_figure(df: pd.DataFrame, fingerprint: BorewellFingerprint | None) -> go.Figure:
    fig = go.Figure()
    if fingerprint is not None:
        g = fingerprint.elapsed_pumping_grid_days
        m = fingerprint.mean_drawdown_m
        s = fingerprint.std_drawdown_m
        fig.add_trace(
            go.Scatter(
                x=g,
                y=[mv + 2.0 * sv for mv, sv in zip(m, s)],
                mode="lines",
                line=dict(width=0),
                showlegend=False,
            )
        )
        fig.add_trace(
            go.Scatter(
                x=g,
                y=[mv - 2.0 * sv for mv, sv in zip(m, s)],
                mode="lines",
                fill="tonexty",
                fillcolor="rgba(56, 189, 248, 0.18)",
                line=dict(width=0),
                name="Normal Episode ±2 sigma Band (Ratio s_obs / s_exp)",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=g,
                y=m,
                mode="lines",
                name=f"Normal Baseline Mean ({fingerprint.episode_count} episodes)",
                line=dict(color="#38bdf8", width=2),
            )
        )
    if not df.empty and "expected_drawdown_m" in df.columns and "observed_drawdown_m" in df.columns:
        sub = df[df["expected_drawdown_m"].fillna(0.0) > 0.05].copy()
        if not sub.empty:
            max_t = max(float(df["timestamp_days"].max()), 1e-6)
            fig.add_trace(
                go.Scatter(
                    x=sub["timestamp_days"] / max_t,
                    y=sub["observed_drawdown_m"] / sub["expected_drawdown_m"],
                    mode="lines",
                    name="Current Run Ratio s_obs / s_exp",
                    line=dict(color="#f97316", width=2),
                )
            )
    _apply_theme(
        fig,
        "Hydraulic Response Fingerprint Ratio (Normalized Drawdown s_obs / s_exp)",
        "Normalized Episode Time",
        "Drawdown Ratio (dimensionless)",
        height=245,
    )
    return fig


def build_recovery_figure(recovery: RecoveryAssessment | None) -> go.Figure:
    fig = go.Figure()
    if recovery is None or not recovery.forecast_available:
        _apply_theme(fig, "Post-Pumping Recovery Projection (Awaiting Pump Shutdown)", "Simulation Time (days)", "Remaining Drawdown (m)", height=240)
        return fig
    fig.add_trace(
        go.Scatter(
            x=recovery.forecast_times_days,
            y=recovery.forecast_upper_drawdown_m,
            mode="lines",
            line=dict(width=0),
            showlegend=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=recovery.forecast_times_days,
            y=recovery.forecast_lower_drawdown_m,
            mode="lines",
            fill="tonexty",
            fillcolor="rgba(34, 197, 94, 0.18)",
            line=dict(width=0),
            name="±15% T/S Sensitivity Envelope",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=recovery.forecast_times_days,
            y=recovery.forecast_expected_drawdown_m,
            mode="lines",
            name="Model Recovery Trajectory (m drawdown remaining)",
            line=dict(color="#22c55e", width=2),
        )
    )
    _apply_theme(
        fig,
        f"Projected Remaining Drawdown After Pumping Cessation ({recovery.point_id})",
        "Simulation Time (days)",
        "Remaining Drawdown (m)",
        height=240,
    )
    return fig


def build_operational_event_timeline_figure(
    events: list[OperationalEventSegment],
    aq_name_map: dict[str, str],
    *,
    selected_event_id: str | None = None,
    uirevision: str | None = None,
) -> go.Figure:
    """Chronological timeline of emitted operational events and milestones (zero Layer A truth)."""
    fig = go.Figure()
    if not events:
        _apply_theme(fig, "Operational Event Timeline", "Simulation Time (days)", "Aquifer", height=225, uirevision=uirevision)
        return fig

    state_colors = {
        SegmentedEventState.BASELINE: "#64748B",
        SegmentedEventState.PUMPING_STARTED: "#22D3EE",
        SegmentedEventState.ACTIVE_PUMPING: "#0EA5E9",
        SegmentedEventState.PUMPING_STOPPED: "#38BDF8",
        SegmentedEventState.RECOVERY: "#22C55E",
        SegmentedEventState.POSSIBLE_UNEXPLAINED_EXTRACTION: "#EF4444",
        SegmentedEventState.SENSOR_QUALITY_WARNING: "#A78BFA",
        SegmentedEventState.AMBIGUOUS_RESPONSE: "#F59E0B",
        SegmentedEventState.EVENT_COMPLETED: "#10B981",
    }

    seen_legend: set[str] = set()
    for ev in events:
        st_val = ev.event_state
        col = state_colors.get(st_val, "#94A3B8")
        aq_lbl = f"{aq_name_map.get(ev.aquifer_id, ev.aquifer_id)} ({ev.aquifer_id})"
        is_selected = ev.event_id == selected_event_id
        is_milestone = ev.resolution_status == "MILESTONE" or abs(ev.end_time_days - ev.start_time_days) < 1e-9
        show_leg = st_val.value not in seen_legend
        seen_legend.add(st_val.value)

        hover = (
            f"<b>{st_val.value}</b> ({ev.event_id})<br>"
            f"Aquifer: {aq_lbl}<br>"
            f"Window: {ev.start_time_days:.4f}–{ev.end_time_days:.4f} d (dur {ev.duration_days:.4f} d)<br>"
            f"Resolution: {ev.resolution_status} | Recovery: {ev.recovery_status}<br>"
            f"Strength: {ev.hydraulic_discrepancy_strength} | Cause: {ev.cause_attribution}<extra></extra>"
        )

        if is_milestone:
            fig.add_trace(
                go.Scatter(
                    x=[ev.start_time_days],
                    y=[aq_lbl],
                    mode="markers",
                    marker=dict(
                        size=12 if is_selected else 9,
                        color=col,
                        symbol="diamond",
                        line=dict(color="#FFFFFF" if is_selected else "#0B1220", width=2 if is_selected else 1),
                    ),
                    name=st_val.value,
                    legendgroup=st_val.value,
                    showlegend=show_leg,
                    hovertemplate=hover,
                )
            )
        else:
            fig.add_trace(
                go.Scatter(
                    x=[ev.start_time_days, ev.end_time_days],
                    y=[aq_lbl, aq_lbl],
                    mode="lines+markers",
                    line=dict(color=col, width=10 if is_selected else 7),
                    marker=dict(size=6, color=col),
                    name=st_val.value,
                    legendgroup=st_val.value,
                    showlegend=show_leg,
                    hovertemplate=hover,
                )
            )

    _apply_theme(
        fig,
        "Operational Event & Transition Timeline (Emitted Operational Events Only)",
        "Simulation Time (days)",
        "Monitored Aquifer",
        height=230,
        uirevision=uirevision,
    )
    return fig


def build_live_pz_trend_figure(
    df: pd.DataFrame,
    point_id: str,
    baseline_head_m: float | None = None,
    *,
    uirevision: str | None = None,
    height: int = 165,
) -> go.Figure:
    """Compact live water-level trend chart for the primary Groundwater Monitoring Environment."""
    fig = go.Figure()
    pt = get_plotly_theme_layout()

    if not df.empty and "timestamp_days" in df.columns:
        ts = df["timestamp_days"]
        if baseline_head_m is not None and len(ts) >= 1:
            fig.add_trace(
                go.Scatter(
                    x=[float(ts.iloc[0]), float(ts.iloc[-1]) if len(ts) > 1 else float(ts.iloc[0]) + 0.05],
                    y=[float(baseline_head_m), float(baseline_head_m)],
                    mode="lines",
                    line=dict(color="#64748B", width=1.1, dash="dash"),
                    name="Reference",
                    hovertemplate="Initial / Reference: %{y:.3f} m<extra></extra>",
                )
            )
        if "expected_head_m" in df.columns and df["expected_head_m"].notna().any():
            fig.add_trace(
                go.Scatter(
                    x=ts,
                    y=df["expected_head_m"],
                    mode="lines",
                    line=dict(color="#94A3B8", width=1.2, dash="dot"),
                    name="Expected (Reg.)",
                    hovertemplate="Expected (Reg.): %{y:.3f} m @ t=%{x:.3f}d<extra></extra>",
                )
            )
        if "observed_head_m" in df.columns and df["observed_head_m"].notna().any():
            fig.add_trace(
                go.Scatter(
                    x=ts,
                    y=df["observed_head_m"],
                    mode="lines+markers",
                    line=dict(color="#2fa8ff", width=2.4),
                    marker=dict(size=4.5, color="#58b9ff", line=dict(color="#0b1731", width=1)),
                    name="Observed",
                    hovertemplate="Observed: %{y:.3f} m @ t=%{x:.3f}d<extra></extra>",
                )
            )
    else:
        fig.add_annotation(
            text="Start simulation (Play / Step) to record water levels",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.5,
            showarrow=False,
            font=dict(size=11, color="#94A3B8"),
        )

    fig.update_layout(
        height=int(height),
        margin=dict(l=42, r=8, t=24, b=22),
        paper_bgcolor="#0b1730",
        plot_bgcolor="#081226",
        font=pt["font"],
        xaxis=dict(title=dict(text="Time (days)", font=dict(size=10)), gridcolor="#1b2d52", zerolinecolor="#1b2d52", tickfont=dict(size=9)),
        yaxis=dict(title=dict(text="Level (m)", font=dict(size=10)), gridcolor="#1b2d52", zerolinecolor="#1b2d52", tickfont=dict(size=9)),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0.0, font=dict(size=9)),
        uirevision=uirevision or f"live_pz_trend:{point_id}",
    )
    return fig

