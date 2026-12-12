"""Plotly 2D scientific time-series, residual uncertainty, fingerprint & recovery charts."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from aquatrace.schemas.detection import BorewellFingerprint, RecoveryAssessment


def build_head_comparison_figure(df: pd.DataFrame, point_id: str, include_truth: bool = False) -> go.Figure:
    fig = go.Figure()
    if df.empty:
        return fig

    fig.add_trace(
        go.Scatter(
            x=df["timestamp_days"],
            y=df["expected_head_m"],
            mode="lines",
            name="Expected Head H_expected (Registered Model) [m]",
            line=dict(color="#38bdf8", width=2),
            connectgaps=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=df["timestamp_days"],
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
                x=df["timestamp_days"],
                y=df["gt_true_head_m"],
                mode="lines",
                name="Ground Truth True Head [m] (Layer A)",
                line=dict(color="#ef4444", width=1.5, dash="dot"),
            )
        )

    fig.update_layout(
        title=f"Hydraulic Head Hydrograph — {point_id} (gaps indicate missing/unsampled data)",
        xaxis_title="Simulation Time (days)",
        yaxis_title="Hydraulic Head (m)",
        height=340,
        margin=dict(l=40, r=20, t=40, b=35),
    )
    return fig


def build_residual_uncertainty_figure(df: pd.DataFrame, point_id: str) -> go.Figure:
    fig = go.Figure()
    if df.empty:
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
            name="±3 sigma_R Uncertainty Band (m)",
            connectgaps=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=ts,
            y=res,
            mode="lines",
            name="Canonical Head Residual R_head = H_exp - H_obs [m]",
            line=dict(color="#f59e0b", width=2.2),
            connectgaps=False,
        )
    )
    fig.add_hline(y=0.0, line_dash="dash", line_color="#94a3b8")
    fig.update_layout(
        title=f"Causal Head Residual R_head = H_expected - H_observed ({point_id}) [Positive = Lower Observed Head]",
        xaxis_title="Simulation Time (days)",
        yaxis_title="Head Residual (m)",
        height=330,
        margin=dict(l=40, r=20, t=40, b=35),
    )
    return fig


def build_flow_telemetry_figure(df: pd.DataFrame, well_ids: list[str], include_truth: bool = False) -> go.Figure:
    fig = go.Figure()
    if df.empty:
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
    fig.update_layout(
        title="Pumping Rate Telemetry (m³/day)",
        xaxis_title="Simulation Time (days)",
        yaxis_title="Flow Rate (m³/day)",
        height=290,
        margin=dict(l=40, r=20, t=40, b=35),
    )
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
    fig.update_layout(
        title="Borewell Hydraulic Fingerprint Ratio (Normalized Drawdown s_obs / s_exp)",
        xaxis_title="Normalized Episode Time",
        yaxis_title="Drawdown Ratio (dimensionless)",
        height=300,
        margin=dict(l=40, r=20, t=40, b=35),
    )
    return fig


def build_recovery_figure(recovery: RecoveryAssessment | None) -> go.Figure:
    fig = go.Figure()
    if recovery is None or not recovery.forecast_available:
        fig.update_layout(title="Post-Pumping Recovery Projection (Awaiting Pump Shutdown)", height=280)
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
    fig.update_layout(
        title=f"Projected Remaining Drawdown After Pumping Cessation ({recovery.point_id})",
        xaxis_title="Simulation Time (days)",
        yaxis_title="Remaining Drawdown (m)",
        height=280,
        margin=dict(l=40, r=20, t=40, b=35),
    )
    return fig
