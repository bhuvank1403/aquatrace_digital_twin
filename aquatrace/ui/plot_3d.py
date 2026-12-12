"""Plotly 3D confined-aquifer cutaway visualization with Operational vs. Simulation Truth separation."""

from __future__ import annotations

from typing import Literal

import numpy as np
import plotly.graph_objects as go

from aquatrace.schemas.ground_truth import HydraulicFieldSnapshot
from aquatrace.schemas.simulation import ObservableSimulationContext, SimulationConfig


def build_aquifer_3d_figure(
    field: HydraulicFieldSnapshot | None,
    mode: Literal["operational", "simulation_truth"],
    observable_context: ObservableSimulationContext,
    truth_config: SimulationConfig | None = None,
    vertical_exaggeration: float = 4.0,
    show_illustrative_layers: bool = True,
    show_darcy_flux: bool = True,
    show_pore_velocity: bool = False,
) -> go.Figure:
    """Build interactive Plotly 3D scene respecting strict Operational vs Truth boundaries."""
    fig = go.Figure()
    grid = observable_context.grid
    h0 = observable_context.aquifer.initial_head_m
    thick = observable_context.aquifer.thickness_m

    if field is None:
        xs = np.linspace(grid.x_min_m, grid.x_max_m, grid.nx)
        ys = np.linspace(grid.y_min_m, grid.y_max_m, grid.ny)
        z_head = np.full((grid.ny, grid.nx), h0, dtype=np.float64)
        z_dd = np.zeros_like(z_head)
    else:
        xs = np.asarray(field.x_coords_m, dtype=np.float64)
        ys = np.asarray(field.y_coords_m, dtype=np.float64)
        z_head = np.asarray(field.head_m, dtype=np.float64)
        z_dd = np.asarray(field.total_drawdown_m, dtype=np.float64)

    # Display vertical exaggeration centered around baseline head H0 for readability
    z_display = h0 - vertical_exaggeration * (h0 - z_head)

    surface_title = (
        "Potentiometric Surface H(x,y,t) — Registered Model (Operational)"
        if mode == "operational"
        else "TRUE Potentiometric Surface H(x,y,t) — Simulation Ground Truth (Layer A)"
    )

    fig.add_trace(
        go.Surface(
            x=xs,
            y=ys,
            z=z_display,
            customdata=z_head,
            colorscale="Blues" if mode == "operational" else "Tealrose",
            opacity=0.88,
            name=surface_title,
            colorbar=dict(title="Head (m)"),
            hovertemplate=(
                "x: %{x:.1f} m<br>y: %{y:.1f} m<br>"
                "Head H: %{customdata:.3f} m<extra></extra>"
            ),
        )
    )

    # Optional illustrative confining boundaries (explicitly NOT vertically discretized hydraulic layers)
    aquifer_top = h0 - 2.0 * vertical_exaggeration
    aquifer_bot = aquifer_top - max(8.0, thick * 0.4)
    if show_illustrative_layers:
        gx, gy = np.meshgrid([grid.x_min_m, grid.x_max_m], [grid.y_min_m, grid.y_max_m])
        fig.add_trace(
            go.Surface(
                x=gx[0],
                y=gy[:, 0],
                z=np.full_like(gx, aquifer_top),
                showscale=False,
                opacity=0.14,
                colorscale=[[0, "#64748b"], [1, "#64748b"]],
                name="Illustrative Upper Confining Aquitard (Not Solved)",
                hoverinfo="name",
            )
        )
        fig.add_trace(
            go.Surface(
                x=gx[0],
                y=gy[:, 0],
                z=np.full_like(gx, aquifer_bot),
                showscale=False,
                opacity=0.22,
                colorscale=[[0, "#334155"], [1, "#334155"]],
                name="Illustrative Confined Aquifer Base (Not Solved)",
                hoverinfo="name",
            )
        )

    # Plot monitored wells (always visible in both modes)
    for w in observable_context.monitored_wells:
        fig.add_trace(
            go.Scatter3d(
                x=[w.x_m, w.x_m],
                y=[w.y_m, w.y_m],
                z=[aquifer_bot, h0 + 4.0],
                mode="lines+markers+text",
                line=dict(color="#38bdf8", width=6),
                marker=dict(size=5, color="#0284c7"),
                text=["", f"{w.well_id} (Reg)"],
                textposition="top center",
                name=f"Monitored Well: {w.well_id}",
            )
        )

    # Plot observation piezometers (always visible in both modes)
    for pz in observable_context.piezometers:
        fig.add_trace(
            go.Scatter3d(
                x=[pz.x_m, pz.x_m],
                y=[pz.y_m, pz.y_m],
                z=[aquifer_bot + 2.0, h0 + 3.0],
                mode="lines+markers+text",
                line=dict(color="#22c55e", width=4, dash="dash"),
                marker=dict(size=5, symbol="diamond", color="#16a34a"),
                text=["", pz.piezometer_id],
                textposition="top center",
                name=f"Piezometer: {pz.piezometer_id}",
            )
        )

    # CRITICAL ISOLATION GATE: Unmonitored hidden wells rendered ONLY in Simulation Truth Mode
    if mode == "simulation_truth" and truth_config is not None:
        for w in truth_config.wells:
            if not w.monitored:
                fig.add_trace(
                    go.Scatter3d(
                        x=[w.x_m, w.x_m],
                        y=[w.y_m, w.y_m],
                        z=[aquifer_bot, h0 + 4.5],
                        mode="lines+markers+text",
                        line=dict(color="#ef4444", width=7),
                        marker=dict(size=6, symbol="x", color="#dc2626"),
                        text=["", f"{w.well_id} (HIDDEN GT)"],
                        textposition="top center",
                        name=f"HIDDEN Well (Ground Truth): {w.well_id}",
                    )
                )

    # Optional Darcy specific discharge vectors q = -K * grad(H) (explicitly NOT pore velocity)
    if field is not None and show_darcy_flux:
        step = max(1, len(xs) // 9)
        qx = np.asarray(field.darcy_flux_x_m_per_day, dtype=np.float64)[::step, ::step]
        qy = np.asarray(field.darcy_flux_y_m_per_day, dtype=np.float64)[::step, ::step]
        sub_x, sub_y = np.meshgrid(xs[::step], ys[::step], indexing="xy")
        sub_z = z_display[::step, ::step] + 0.5
        mag = np.hypot(qx, qy)
        if np.max(mag) > 1e-8:
            fig.add_trace(
                go.Cone(
                    x=sub_x.ravel(),
                    y=sub_y.ravel(),
                    z=sub_z.ravel(),
                    u=qx.ravel(),
                    v=qy.ravel(),
                    w=np.zeros_like(qx).ravel(),
                    sizemode="scaled",
                    sizeref=0.4,
                    colorscale=[[0.0, "#06b6d4"], [1.0, "#06b6d4"]],
                    showscale=False,
                    name="Darcy Specific Discharge q = -K grad(H) [m/d] (NOT pore velocity)",
                )
            )

    if field is not None and show_pore_velocity and field.pore_velocity_x_m_per_day is not None and field.pore_velocity_y_m_per_day is not None:
        step = max(1, len(xs) // 9)
        vx = np.asarray(field.pore_velocity_x_m_per_day, dtype=np.float64)[::step, ::step]
        vy = np.asarray(field.pore_velocity_y_m_per_day, dtype=np.float64)[::step, ::step]
        sub_x, sub_y = np.meshgrid(xs[::step], ys[::step], indexing="xy")
        sub_z = z_display[::step, ::step] + 1.2
        if np.max(np.hypot(vx, vy)) > 1e-8:
            fig.add_trace(
                go.Cone(
                    x=sub_x.ravel(),
                    y=sub_y.ravel(),
                    z=sub_z.ravel(),
                    u=vx.ravel(),
                    v=vy.ravel(),
                    w=np.zeros_like(vx).ravel(),
                    sizemode="scaled",
                    sizeref=0.4,
                    colorscale=[[0.0, "#f59e0b"], [1.0, "#f59e0b"]],
                    showscale=False,
                    name="Average Linear Pore Velocity v = q / n_e [m/d]",
                )
            )

    mode_badge = (
        "OPERATIONAL MODE — Registered Model Only"
        if mode == "operational"
        else "SIMULATION GROUND TRUTH MODE — Hidden State Shown"
    )
    max_dd = float(np.max(z_dd)) if z_dd.size else 0.0
    fig.update_layout(
        title=f"{mode_badge} | Vert. Exag: {vertical_exaggeration:.1f}x | Max Grid Drawdown: {max_dd:.3f} m",
        scene=dict(
            xaxis_title="X Display Grid (m) [Analytical Aquifer Infinite]",
            yaxis_title="Y Display Grid (m) [Analytical Aquifer Infinite]",
            zaxis_title="Potentiometric Elevation (m, exaggerated)",
            aspectmode="manual",
            aspectratio=dict(x=1.2, y=1.2, z=0.65),
        ),
        margin=dict(l=0, r=0, t=45, b=0),
        height=560,
        legend=dict(orientation="h", yanchor="bottom", y=-0.12),
    )
    return fig
