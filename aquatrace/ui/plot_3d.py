"""Interactive 3D geological & hydraulic digital twin figure builder (Plotly)."""

from __future__ import annotations

import re
from typing import Literal

import numpy as np
import plotly.graph_objects as go

from aquatrace.schemas import SimulationConfig, WellConfig
from aquatrace.schemas.detection import DetectionOutput, DetectionState, HydraulicResidualFrame
from aquatrace.schemas.ground_truth import HydraulicFieldSnapshot
from aquatrace.schemas.telemetry import ChannelStatus, TelemetryFrame
from aquatrace.simulation.observable import ObservableSimulationContext
from aquatrace.ui.theme import get_plotly_theme_layout

# Static geological mesh cache keyed strictly by observable site geometry signature.
# Dynamic telemetry, heads, residuals, and potentiometric surfaces are NEVER cached here.
_STATIC_GEOMETRY_CACHE: dict[tuple, dict] = {}

# Rectangular prism triangle indices (8 vertices -> 12 triangles)
_BOX_I = [7, 0, 0, 0, 4, 4, 6, 6, 4, 0, 3, 2]
_BOX_J = [3, 4, 1, 2, 5, 6, 5, 2, 0, 1, 6, 3]
_BOX_K = [0, 7, 2, 3, 6, 7, 1, 1, 5, 5, 7, 6]


def _depth_to_z(ground_elev_m: float, depth_m: float, vertical_exaggeration: float) -> float:
    """Convert depth below ground (m bgl) to exaggerated elevation coordinate for 3D plotting."""
    return (ground_elev_m - depth_m) * vertical_exaggeration


def _short_pz_label(pz_id: str, label: str) -> str:
    """Return clean presentation label (e.g. PZ-1) while retaining internal IDs."""
    m = re.match(r"^(PZ-\d+)", label.strip(), flags=re.IGNORECASE)
    if m:
        return m.group(1).upper()
    if pz_id.lower().startswith("pz_"):
        return f"PZ-{pz_id[3:]}"
    return pz_id


def _build_box_vertices(
    x0: float, x1: float, y0: float, y1: float, z0: float, z1: float
) -> tuple[list[float], list[float], list[float]]:
    xs = [x0, x1, x1, x0, x0, x1, x1, x0]
    ys = [y0, y0, y1, y1, y0, y0, y1, y1]
    zs = [z0, z0, z0, z0, z1, z1, z1, z1]
    return xs, ys, zs


def _build_cylinder_mesh_coords(
    cx: float, cy: float, radius: float, z0: float, z1: float, n_sides: int = 10
) -> tuple[list[float], list[float], list[float], list[int], list[int], list[int]]:
    """Build closed vertical cylinder Mesh3d coordinates (schematic representation)."""
    angles = np.linspace(0.0, 2.0 * np.pi, n_sides, endpoint=False)
    xs: list[float] = []
    ys: list[float] = []
    zs: list[float] = []
    for a in angles:
        xs.append(cx + radius * float(np.cos(a)))
        ys.append(cy + radius * float(np.sin(a)))
        zs.append(z0)
    for a in angles:
        xs.append(cx + radius * float(np.cos(a)))
        ys.append(cy + radius * float(np.sin(a)))
        zs.append(z1)
    # Center points for bottom and top caps
    bot_center_idx = 2 * n_sides
    top_center_idx = 2 * n_sides + 1
    xs.extend([cx, cx])
    ys.extend([cy, cy])
    zs.extend([z0, z1])

    tri_i: list[int] = []
    tri_j: list[int] = []
    tri_k: list[int] = []
    for idx in range(n_sides):
        nxt = (idx + 1) % n_sides
        b0, b1 = idx, nxt
        t0, t1 = idx + n_sides, nxt + n_sides
        # Side quad -> 2 triangles
        tri_i.extend([b0, b0])
        tri_j.extend([b1, t1])
        tri_k.extend([t1, t0])
        # Bottom cap
        tri_i.append(bot_center_idx)
        tri_j.append(b1)
        tri_k.append(b0)
        # Top cap
        tri_i.append(top_center_idx)
        tri_j.append(t0)
        tri_k.append(t1)

    return xs, ys, zs, tri_i, tri_j, tri_k


def _geometry_cache_key(
    observable_context: ObservableSimulationContext,
    extent_x: tuple[float, float],
    extent_y: tuple[float, float],
    vertical_exaggeration: float,
) -> tuple:
    aq = observable_context.aquifer
    strata_sig = tuple(
        (s.stratum_id, s.name, s.top_depth_m, s.bottom_depth_m, s.material_label)
        for s in aq.geological_strata
    )
    aquifers_sig = tuple(
        (a.aquifer_id, a.name, a.top_depth_m, a.bottom_depth_m)
        for a in aq.get_solved_aquifers()
    )
    wells_sig = tuple(
        (
            w.well_id,
            w.x_m,
            w.y_m,
            w.aquifer_layer_id,
            w.screen_top_depth_m,
            w.screen_bottom_depth_m,
            w.reference_elevation_m,
        )
        for w in observable_context.monitored_wells
    )
    pz_sig = tuple(
        (
            p.piezometer_id,
            p.x_m,
            p.y_m,
            p.aquifer_layer_id,
            p.screen_top_depth_m,
            p.screen_bottom_depth_m,
            p.observation_depth_m,
            p.reference_elevation_m,
        )
        for p in observable_context.piezometers
    )
    return (
        aq.ground_surface_elevation_m,
        strata_sig,
        aquifers_sig,
        wells_sig,
        pz_sig,
        extent_x,
        extent_y,
        round(float(vertical_exaggeration), 4),
    )


def _get_or_build_static_geometry(
    observable_context: ObservableSimulationContext,
    extent_x: tuple[float, float],
    extent_y: tuple[float, float],
    vertical_exaggeration: float,
) -> dict:
    """Build or retrieve cached static volumetric geological geometry."""
    key = _geometry_cache_key(observable_context, extent_x, extent_y, vertical_exaggeration)
    if key in _STATIC_GEOMETRY_CACHE:
        return _STATIC_GEOMETRY_CACHE[key]

    aq = observable_context.aquifer
    x0, x1 = extent_x
    y0, y1 = extent_y
    x_cut = x0 + 0.45 * (x1 - x0)
    y_cut = y0 + 0.45 * (y1 - y0)
    ground_elev = aq.ground_surface_elevation_m

    def _layer_prisms(top_d: float, bot_d: float) -> dict:
        z_top = _depth_to_z(ground_elev, top_d, vertical_exaggeration)
        z_bot = _depth_to_z(ground_elev, bot_d, vertical_exaggeration)
        full_v = _build_box_vertices(x0, x1, y0, y1, z_bot, z_top)
        # L-shaped cutaway: back half (y_cut..y1) + left-front wing (x0..x_cut, y0..y_cut)
        back_v = _build_box_vertices(x0, x1, y_cut, y1, z_bot, z_top)
        left_v = _build_box_vertices(x0, x_cut, y0, y_cut, z_bot, z_top)
        return {
            "top_elev_m": ground_elev - top_d,
            "bot_elev_m": ground_elev - bot_d,
            "z_top": z_top,
            "z_bot": z_bot,
            "z_mid": 0.5 * (z_top + z_bot),
            "full_v": full_v,
            "cutaway_prisms": [back_v, left_v],
        }

    strata_blocks = []
    for s in aq.geological_strata:
        prisms = _layer_prisms(s.top_depth_m, s.bottom_depth_m)
        strata_blocks.append(
            {
                "stratum_id": s.stratum_id,
                "name": s.name,
                "material_label": s.material_label,
                "top_depth_m": s.top_depth_m,
                "bottom_depth_m": s.bottom_depth_m,
                **prisms,
            }
        )

    aquifer_blocks = []
    for a in aq.get_solved_aquifers():
        prisms = _layer_prisms(a.top_depth_m, a.bottom_depth_m)
        aquifer_blocks.append(
            {
                "aquifer_id": a.aquifer_id,
                "name": a.name,
                "top_depth_m": a.top_depth_m,
                "bottom_depth_m": a.bottom_depth_m,
                **prisms,
            }
        )

    # Outer wireframe outline of full site block
    min_depth = max(
        [s.bottom_depth_m for s in aq.geological_strata]
        + [a.bottom_depth_m for a in aq.get_solved_aquifers()]
        + [30.0]
    )
    z_g = _depth_to_z(ground_elev, 0.0, vertical_exaggeration)
    z_base = _depth_to_z(ground_elev, min_depth, vertical_exaggeration)
    wire_x = [x0, x1, x1, x0, x0, None, x0, x1, x1, x0, x0, None, x0, x0, None, x1, x1, None, x1, x1, None, x0, x0]
    wire_y = [y0, y0, y1, y1, y0, None, y0, y0, y1, y1, y0, None, y0, y0, None, y0, y0, None, y1, y1, None, y1, y1]
    wire_z = [z_g, z_g, z_g, z_g, z_g, None, z_base, z_base, z_base, z_base, z_base, None, z_base, z_g, None, z_base, z_g, None, z_base, z_g, None, z_base, z_g]

    # Pre-build schematic well & piezometer cylinder coordinates
    span = max(x1 - x0, y1 - y0, 100.0)
    well_radius = max(3.0, 0.016 * span)
    pz_radius = max(1.8, 0.009 * span)

    well_meshes = {}
    for w in observable_context.monitored_wells:
        scr_top = w.screen_top_depth_m if w.screen_top_depth_m is not None else 0.0
        scr_bot = w.screen_bottom_depth_m if w.screen_bottom_depth_m is not None else max(scr_top + 10.0, 20.0)
        z_st = _depth_to_z(ground_elev, scr_top, vertical_exaggeration)
        z_sb = _depth_to_z(ground_elev, scr_bot, vertical_exaggeration)
        well_meshes[w.well_id] = {
            "casing": _build_cylinder_mesh_coords(w.x_m, w.y_m, well_radius, z_st, z_g, n_sides=10),
            "screen": _build_cylinder_mesh_coords(w.x_m, w.y_m, well_radius * 1.18, z_sb, z_st, n_sides=10),
            "wellhead": _build_cylinder_mesh_coords(w.x_m, w.y_m, well_radius * 1.55, z_g, z_g + 1.4 * vertical_exaggeration, n_sides=10),
            "scr_top": scr_top,
            "scr_bot": scr_bot,
            "z_top": z_g + 2.2 * vertical_exaggeration,
        }

    pz_meshes = {}
    for p in observable_context.piezometers:
        scr_top = p.screen_top_depth_m if p.screen_top_depth_m is not None else max(0.0, p.observation_depth_m - 2.5)
        scr_bot = p.screen_bottom_depth_m if p.screen_bottom_depth_m is not None else (p.observation_depth_m + 2.5)
        z_st = _depth_to_z(ground_elev, scr_top, vertical_exaggeration)
        z_sb = _depth_to_z(ground_elev, scr_bot, vertical_exaggeration)
        z_obs = _depth_to_z(ground_elev, p.observation_depth_m, vertical_exaggeration)
        pz_meshes[p.piezometer_id] = {
            "casing": _build_cylinder_mesh_coords(p.x_m, p.y_m, pz_radius, z_st, z_g, n_sides=8),
            "screen": _build_cylinder_mesh_coords(p.x_m, p.y_m, pz_radius * 1.25, z_sb, z_st, n_sides=8),
            "scr_top": scr_top,
            "scr_bot": scr_bot,
            "z_obs": z_obs,
            "z_g": z_g,
        }

    payload = {
        "ground_elev": ground_elev,
        "z_ground": z_g,
        "z_base": z_base,
        "x_cut": x_cut,
        "y_cut": y_cut,
        "wire_x": wire_x,
        "wire_y": wire_y,
        "wire_z": wire_z,
        "strata_blocks": strata_blocks,
        "aquifer_blocks": aquifer_blocks,
        "well_meshes": well_meshes,
        "pz_meshes": pz_meshes,
        "well_radius_m": well_radius,
    }
    if len(_STATIC_GEOMETRY_CACHE) > 32:
        _STATIC_GEOMETRY_CACHE.clear()
    _STATIC_GEOMETRY_CACHE[key] = payload
    return payload


def _site_extent(observable_context: ObservableSimulationContext, field: HydraulicFieldSnapshot | None) -> tuple[tuple[float, float], tuple[float, float]]:
    if field is not None and len(field.x_coords_m) >= 2 and len(field.y_coords_m) >= 2:
        return (float(field.x_coords_m[0]), float(field.x_coords_m[-1])), (float(field.y_coords_m[0]), float(field.y_coords_m[-1]))
    xs = [w.x_m for w in observable_context.monitored_wells] + [p.x_m for p in observable_context.piezometers]
    ys = [w.y_m for w in observable_context.monitored_wells] + [p.y_m for p in observable_context.piezometers]
    if not xs or not ys:
        return (-120.0, 120.0), (-120.0, 120.0)
    pad_x = max(60.0, 0.35 * (max(xs) - min(xs) + 40.0))
    pad_y = max(60.0, 0.35 * (max(ys) - min(ys) + 40.0))
    return (min(xs) - pad_x, max(xs) + pad_x), (min(ys) - pad_y, max(ys) + pad_y)


def _camera_eye_for_preset(preset: str) -> dict[str, float]:
    if preset == "top_down":
        return {"x": 0.0, "y": -0.01, "z": 2.45}
    if preset == "cross_section":
        return {"x": 0.0, "y": -2.35, "z": 0.22}
    # Balanced isometric angle exposing cutaway interior & all observable wells without clipping
    return {"x": 1.62, "y": -1.78, "z": 1.05}


def _detection_symbol_and_color(state: DetectionState | None) -> tuple[str, str]:
    if state == DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN:
        return "diamond", "#ff4d4f"
    if state in (DetectionState.EQUIPMENT_ANOMALY, DetectionState.RECOVERY_DEVIATION):
        return "diamond-open", "#faad14"
    if state in (DetectionState.SENSOR_FAULT, DetectionState.INSUFFICIENT_EVIDENCE):
        return "x", "#b37feb"
    if state == DetectionState.RECOVERING:
        return "circle-open", "#00b4d8"
    return "circle", "#2ecc71"


def _add_mesh3d_prism(
    fig: go.Figure,
    verts: tuple[list[float], list[float], list[float]],
    color: str,
    opacity: float,
    name: str,
    hovertemplate: str,
    legendgroup: str,
    legendgrouptitle: str | None,
    showlegend: bool,
) -> None:
    xs, ys, zs = verts
    kwargs: dict = {
        "x": xs,
        "y": ys,
        "z": zs,
        "i": _BOX_I,
        "j": _BOX_J,
        "k": _BOX_K,
        "color": color,
        "opacity": opacity,
        "flatshading": True,
        "lighting": dict(ambient=0.72, diffuse=0.65, specular=0.12),
        "name": name,
        "hovertemplate": hovertemplate,
        "legendgroup": legendgroup,
        "showlegend": showlegend,
    }
    if showlegend and legendgrouptitle:
        kwargs["legendgrouptitle_text"] = legendgrouptitle
    fig.add_trace(go.Mesh3d(**kwargs))


def build_aquifer_3d_figure(
    field: HydraulicFieldSnapshot | None,
    mode: Literal["operational", "simulation_truth"],
    observable_context: ObservableSimulationContext,
    truth_config: SimulationConfig | None = None,
    vertical_exaggeration: float = 5.0,
    show_illustrative_layers: bool = True,
    show_darcy_flux: bool = True,
    show_pore_velocity: bool = False,
    *,
    aquifer_fields: dict[str, HydraulicFieldSnapshot] | None = None,
    visible_aquifers: set[str] | None = None,
    strata_opacity: float = 0.28,
    show_registered_wells: bool = True,
    show_piezometers: bool = True,
    camera_preset: str = "default",
    view_style: Literal["cutaway", "transparent", "hydraulic"] = "cutaway",
    hydraulic_metric: Literal["head", "drawdown"] = "head",
    show_layer_labels: bool = True,
    uirevision_key: str | None = None,
    latest_telemetry: TelemetryFrame | None = None,
    latest_residuals: HydraulicResidualFrame | None = None,
    latest_detections: dict[str, DetectionOutput] | None = None,
    reconstructed_wells: list[WellConfig] | None = None,
    pump_states: list[dict[str, object]] | None = None,
) -> go.Figure:
    """Build interactive 3D Plotly scene strictly honoring Operational vs. Truth isolation."""
    if mode == "operational":
        # Strictly ignore any accidentally supplied Layer A truth_config in operational mode.
        truth_config = None

    fig = go.Figure()
    aq_cfg = observable_context.aquifer
    solved_aquifers = aq_cfg.get_solved_aquifers()
    solved_ids = {a.aquifer_id for a in solved_aquifers}
    active_aq_filter = visible_aquifers if visible_aquifers is not None else solved_ids

    fields_by_aq: dict[str, HydraulicFieldSnapshot] = {}
    if aquifer_fields:
        for aq_id, snap in aquifer_fields.items():
            if snap is not None:
                fields_by_aq[aq_id] = snap
    elif field is not None:
        fields_by_aq[field.aquifer_id] = field

    ref_field = next(iter(fields_by_aq.values()), field)
    extent_x, extent_y = _site_extent(observable_context, ref_field)
    static_geom = _get_or_build_static_geometry(
        observable_context=observable_context,
        extent_x=extent_x,
        extent_y=extent_y,
        vertical_exaggeration=vertical_exaggeration,
    )
    ground_elev = static_geom["ground_elev"]

    # Outer geological block wireframe for spatial framing
    fig.add_trace(
        go.Scatter3d(
            x=static_geom["wire_x"],
            y=static_geom["wire_y"],
            z=static_geom["wire_z"],
            mode="lines",
            line=dict(color="rgba(160, 174, 192, 0.38)", width=2),
            name="Site Block Extent",
            showlegend=False,
            hoverinfo="skip",
        )
    )

    # 1. Volumetric Geological Strata & Confined Aquifer Blocks (Mesh3d)
    if show_illustrative_layers and view_style != "hydraulic":
        # Ground surface plane (0 m bgl)
        gx0, gx1 = extent_x
        gy0, gy1 = extent_y
        fig.add_trace(
            go.Surface(
                x=np.array([[gx0, gx1], [gx0, gx1]]),
                y=np.array([[gy0, gy0], [gy1, gy1]]),
                z=np.full((2, 2), static_geom["z_ground"], dtype=float),
                colorscale=[[0, "#6b705c"], [1, "#6b705c"]],
                opacity=0.14,
                showscale=False,
                name="Ground Surface (0 m bgl)",
                legendgroup="geology",
                legendgrouptitle_text="Geological Layers",
                hovertemplate=f"Ground Surface<br>Elevation: {ground_elev:.1f} m<br>Depth: 0.0 m bgl<extra></extra>",
            )
        )

        stratum_palette = ["#8d99ae", "#5c677d", "#4a4e69", "#6c757d"]
        eff_strata_op = max(0.10, min(strata_opacity * 1.15, 0.55)) if view_style == "cutaway" else max(0.06, min(strata_opacity * 0.48, 0.22))
        for idx, sb in enumerate(static_geom["strata_blocks"]):
            col = stratum_palette[idx % len(stratum_palette)]
            prisms = sb["cutaway_prisms"] if view_style == "cutaway" else [sb["full_v"]]
            hover = (
                f"<b>{sb['name']}</b><br>"
                f"ID: {sb['stratum_id']}<br>"
                f"Material: {sb['material_label'] or 'Illustrative Confining Layer'}<br>"
                f"Depth: {sb['top_depth_m']:.1f}–{sb['bottom_depth_m']:.1f} m bgl<br>"
                f"Elevation: {sb['bot_elev_m']:.1f}–{sb['top_elev_m']:.1f} m<extra></extra>"
            )
            for p_idx, verts in enumerate(prisms):
                _add_mesh3d_prism(
                    fig,
                    verts=verts,
                    color=col,
                    opacity=eff_strata_op,
                    name=sb["name"],
                    hovertemplate=hover,
                    legendgroup="geology",
                    legendgrouptitle="Geological Layers" if idx == 0 and p_idx == 0 else None,
                    showlegend=(p_idx == 0),
                )

        aq_palette = ["#1d4ed8", "#0f766e", "#0369a1"]
        eff_aq_op = max(0.08, min(strata_opacity * 0.72, 0.30)) if view_style == "cutaway" else max(0.05, min(strata_opacity * 0.35, 0.16))
        for idx, ab in enumerate(static_geom["aquifer_blocks"]):
            if ab["aquifer_id"] not in active_aq_filter:
                continue
            col = aq_palette[idx % len(aq_palette)]
            prisms = ab["cutaway_prisms"] if view_style == "cutaway" else [ab["full_v"]]
            hover = (
                f"<b>{ab['name']}</b><br>"
                f"Aquifer ID: {ab['aquifer_id']}<br>"
                f"Confined Interval: {ab['top_depth_m']:.1f}–{ab['bottom_depth_m']:.1f} m bgl<br>"
                f"Elevation: {ab['bot_elev_m']:.1f}–{ab['top_elev_m']:.1f} m<extra></extra>"
            )
            for p_idx, verts in enumerate(prisms):
                _add_mesh3d_prism(
                    fig,
                    verts=verts,
                    color=col,
                    opacity=eff_aq_op,
                    name=f"{ab['name']} (Block)",
                    hovertemplate=hover,
                    legendgroup="geology",
                    legendgrouptitle=None,
                    showlegend=(p_idx == 0),
                )

    # Permanent non-overlapping geological layer labels along right-back margin (inside scene bounds)
    if show_layer_labels:
        label_x = extent_x[1]
        label_y = extent_y[1]
        lbl_xs, lbl_ys, lbl_zs, lbl_texts = [], [], [], []
        lbl_xs.append(label_x)
        lbl_ys.append(label_y)
        lbl_zs.append(static_geom["z_ground"])
        lbl_texts.append(f"Ground Surface ({ground_elev:.0f} m)")
        for sb in static_geom["strata_blocks"]:
            lbl_xs.append(label_x)
            lbl_ys.append(label_y)
            lbl_zs.append(sb["z_mid"])
            lbl_texts.append(f"{sb['name']} ({sb['top_depth_m']:.0f}–{sb['bottom_depth_m']:.0f} m bgl)")
        for ab in static_geom["aquifer_blocks"]:
            if ab["aquifer_id"] not in active_aq_filter:
                continue
            lbl_xs.append(label_x)
            lbl_ys.append(label_y)
            lbl_zs.append(ab["z_mid"])
            lbl_texts.append(f"{ab['name']} ({ab['top_depth_m']:.0f}–{ab['bottom_depth_m']:.0f} m bgl)")
        fig.add_trace(
            go.Scatter3d(
                x=lbl_xs,
                y=lbl_ys,
                z=lbl_zs,
                mode="text",
                text=lbl_texts,
                textposition="middle left",
                textfont=dict(size=10, color="#e2e8f0"),
                name="Geological Layer Labels",
                showlegend=False,
                hoverinfo="skip",
            )
        )

    # 2. Per-aquifer confined potentiometric surfaces & flow vectors (dynamic, never cached)
    aq_colorscales = ["Viridis", "Cividis", "YlGnBu"]
    for idx, aq in enumerate(solved_aquifers):
        if aq.aquifer_id not in active_aq_filter:
            continue
        snap = fields_by_aq.get(aq.aquifer_id)
        if snap is None:
            continue

        x_grid = np.asarray(snap.x_coords_m, dtype=float)
        y_grid = np.asarray(snap.y_coords_m, dtype=float)
        head_grid = np.asarray(snap.head_m, dtype=float)
        dd_grid = np.asarray(snap.total_drawdown_m, dtype=float)
        z_surface = head_grid * vertical_exaggeration

        mode_tag = "Operational Expected Head" if mode == "operational" else "Simulation Truth Head"
        use_drawdown = hydraulic_metric == "drawdown"
        surf_color = dd_grid if use_drawdown else head_grid
        cscale = "YlOrRd" if use_drawdown else aq_colorscales[idx % len(aq_colorscales)]
        cb_title = "Drawdown s (m)" if use_drawdown else "Head H (m)"
        metric_line = (
            "Expected Drawdown s: %{surfacecolor:.3f} m"
            if use_drawdown
            else "Potentiometric Head H: %{surfacecolor:.3f} m"
        )

        fig.add_trace(
            go.Surface(
                x=x_grid,
                y=y_grid,
                z=z_surface,
                surfacecolor=surf_color,
                colorscale=cscale,
                opacity=0.90 if view_style == "hydraulic" else 0.82,
                colorbar=dict(title=cb_title, x=1.02 + idx * 0.07, thickness=12, len=0.65) if idx == 0 else None,
                showscale=(idx == 0),
                name=f"Potentiometric Surface — {aq.name} ({mode_tag})",
                legendgroup="hydraulics",
                legendgrouptitle_text="Confined Potentiometric Surfaces" if idx == 0 else None,
                hovertemplate=(
                    f"<b>Confined Potentiometric Surface — {aq.name}</b><br>"
                    f"Source: {mode_tag} (Not an unconfined water table)<br>"
                    "x: %{x:.1f} m, y: %{y:.1f} m<br>"
                    f"{metric_line}<extra></extra>"
                ),
            )
        )

        # Darcy flux / pore velocity vectors
        if show_darcy_flux or show_pore_velocity:
            vx_grid = np.asarray(snap.darcy_flux_x_m_per_day, dtype=float)
            vy_grid = np.asarray(snap.darcy_flux_y_m_per_day, dtype=float)
            label_prefix = "Darcy Flux q = -K*grad(H)"
            color = "#38bdf8"
            if show_pore_velocity and aq_cfg.effective_porosity:
                vx_grid = vx_grid / aq_cfg.effective_porosity
                vy_grid = vy_grid / aq_cfg.effective_porosity
                label_prefix = f"Avg Pore Velocity v = q/n_e (n_e={aq_cfg.effective_porosity:.2f})"
                color = "#fb923c"

            step = max(1, len(x_grid) // 8)
            xs_sub = x_grid[::step]
            ys_sub = y_grid[::step]
            xx, yy = np.meshgrid(xs_sub, ys_sub)
            uu = vx_grid[::step, ::step]
            vv = vy_grid[::step, ::step]
            zz = z_surface[::step, ::step]

            mag = np.sqrt(uu ** 2 + vv ** 2)
            max_mag = float(np.max(mag)) if mag.size else 0.0
            if max_mag > 1e-9:
                scale = 45.0 / max_mag
                qx, qy, qz = [], [], []
                for r in range(xx.shape[0]):
                    for c in range(xx.shape[1]):
                        if mag[r, c] > 1e-9:
                            qx.extend([float(xx[r, c]), float(xx[r, c] + uu[r, c] * scale), None])
                            qy.extend([float(yy[r, c]), float(yy[r, c] + vv[r, c] * scale), None])
                            qz.extend([float(zz[r, c]), float(zz[r, c]), None])
                fig.add_trace(
                    go.Scatter3d(
                        x=qx,
                        y=qy,
                        z=qz,
                        mode="lines",
                        line=dict(color=color, width=2.5),
                        name=f"{label_prefix} ({aq.aquifer_id})",
                        legendgroup="vectors",
                        legendgrouptitle_text="Flow Vectors" if idx == 0 else None,
                        hoverinfo="name",
                    )
                )

    recon_map = {w.well_id: w for w in (reconstructed_wells or [])}
    pump_state_map = {str(ps["well_id"]): ps for ps in (pump_states or [])}
    z_top_ground = static_geom["z_ground"]

    # 3. Registered Borewells (Schematic Engineering Geometry)
    if show_registered_wells:
        for w_idx, w in enumerate(observable_context.monitored_wells):
            w_aq = w.aquifer_layer_id or aq_cfg.default_aquifer_id
            if w_aq not in active_aq_filter:
                continue

            wm = static_geom["well_meshes"][w.well_id]
            meas_w = latest_telemetry.measurements.get(w.well_id) if latest_telemetry else None
            flow_valid = meas_w is not None and meas_w.channel_validity.flow == ChannelStatus.VALID
            flow_obs = meas_w.registered_pumping_rate_m3_per_day if (flow_valid and meas_w is not None) else None
            ps_entry = pump_state_map.get(w.well_id)
            cmd_pending = bool(ps_entry.get("command_pending")) if ps_entry else False
            recon_w = recon_map.get(w.well_id)

            if cmd_pending:
                is_pumping = False
                pump_status = "PENDING COMMAND"
                scr_col, head_col, sym, tag = "#fb923c", "#fb923c", "diamond-open", "[PENDING]"
            elif latest_telemetry is not None and (not flow_valid or flow_obs is None):
                is_pumping = False
                pump_status = "UNAVAILABLE TELEMETRY"
                scr_col, head_col, sym, tag = "#b37feb", "#b37feb", "x", "[UNAVAILABLE]"
            elif flow_obs is not None and flow_obs > 0.5:
                is_pumping = True
                pump_status = "CONFIRMED PUMPING (ON)"
                scr_col, head_col, sym, tag = "#00f5d4", "#f59e0b", "diamond", "[PUMP ON]"
            else:
                is_pumping = False
                pump_status = "QUIESCENT (OFF)"
                scr_col, head_col, sym, tag = "#38bdf8", "#94a3b8", "square", "[OFF]"

            flow_text = f"{flow_obs:.2f} m3/d" if flow_obs is not None else "Unavailable"
            wl_text = "Monitored" if w.water_level_monitored else "NOT_APPLICABLE (Unmonitored)"
            recon_rate = recon_w.schedule[-1].rate_m3_per_day if (recon_w is not None and recon_w.schedule) else None
            recon_text = f"{recon_rate:.2f} m3/d" if recon_rate is not None else "N/A"

            hover_well = (
                f"<b>Registered Borewell: {w.well_id}</b><br>"
                f"Label: {w.label}<br>"
                f"Aquifer: {w_aq}<br>"
                f"Screen: {wm['scr_top']:.1f}–{wm['scr_bot']:.1f} m bgl<br>"
                f"Observable Status: {pump_status}<br>"
                f"Measured Flow: {flow_text} (Reconstructed: {recon_text})<br>"
                f"Water-Level Monitoring: {wl_text}<br>"
                "<i>Note: Casing diameter is schematic for 3D visibility.</i>"
            )

            # Cylindrical casing
            cx, cy, cz, ci, cj, ck = wm["casing"]
            fig.add_trace(
                go.Mesh3d(
                    x=cx, y=cy, z=cz, i=ci, j=cj, k=ck,
                    color="#64748b",
                    opacity=0.92,
                    flatshading=True,
                    name=f"Borewell Casing: {w.well_id}",
                    legendgroup="wells",
                    showlegend=False,
                    hovertemplate=hover_well + "<extra></extra>",
                )
            )
            # Cylindrical screen interval
            sx, sy, sz, si, sj, sk = wm["screen"]
            fig.add_trace(
                go.Mesh3d(
                    x=sx, y=sy, z=sz, i=si, j=sj, k=sk,
                    color=scr_col,
                    opacity=0.98,
                    flatshading=True,
                    name=f"Registered Well: {w.well_id} ({w_aq})",
                    legendgroup="wells",
                    legendgrouptitle_text="Registered Borewells (Schematic)" if w_idx == 0 else None,
                    showlegend=True,
                    hovertemplate=hover_well + "<extra></extra>",
                )
            )
            # Surface wellhead cap
            wx, wy, wz, wi, wj, wk = wm["wellhead"]
            fig.add_trace(
                go.Mesh3d(
                    x=wx, y=wy, z=wz, i=wi, j=wj, k=wk,
                    color=head_col,
                    opacity=0.98,
                    flatshading=True,
                    name=f"Wellhead: {w.well_id}",
                    legendgroup="wells",
                    showlegend=False,
                    hovertemplate=hover_well + "<extra></extra>",
                )
            )
            # Surface pump symbol + borewell identifier
            fig.add_trace(
                go.Scatter3d(
                    x=[w.x_m],
                    y=[w.y_m],
                    z=[wm["z_top"]],
                    mode="markers+text",
                    marker=dict(
                        size=7,
                        color=head_col,
                        symbol=sym,
                        line=dict(color="#0f172a", width=1),
                    ),
                    text=[f"{w.well_id} {tag}"],
                    textposition="top center",
                    textfont=dict(size=10, color="#fde68a" if is_pumping else "#cbd5e1"),
                    legendgroup="wells",
                    showlegend=False,
                    hovertemplate=hover_well + "<extra></extra>",
                )
            )

    # 4. Observation Piezometers (Visually Distinct from Borewells)
    if show_piezometers:
        for p_idx, p in enumerate(observable_context.piezometers):
            p_aq = p.aquifer_layer_id or aq_cfg.default_aquifer_id
            if p_aq not in active_aq_filter:
                continue

            pm = static_geom["pz_meshes"][p.piezometer_id]
            pz_disp = _short_pz_label(p.piezometer_id, p.label)
            det_out = latest_detections.get(p.piezometer_id) if latest_detections else None
            det_state = det_out.state if det_out is not None else None

            obs_head_str = "UNAVAILABLE"
            obs_head_val: float | None = None
            exp_head_str = "UNAVAILABLE"
            res_str = "UNAVAILABLE"
            unc_str = "UNAVAILABLE"
            validity_str = "NO DATA"
            is_valid_meas = False

            if latest_telemetry and p.piezometer_id in latest_telemetry.measurements:
                meas = latest_telemetry.measurements[p.piezometer_id]
                wl_status = meas.channel_validity.water_level
                is_valid_meas = wl_status == ChannelStatus.VALID
                flags_str = ", ".join(f.value for f in meas.quality_flags) if meas.quality_flags else wl_status.value
                validity_str = "VALID" if is_valid_meas else f"INVALID ({flags_str})"
                if is_valid_meas and meas.measured_head_m is not None:
                    obs_head_val = float(meas.measured_head_m)
                    obs_head_str = f"{obs_head_val:.3f} m"

            if latest_residuals and p.piezometer_id in latest_residuals.points:
                pz_res = latest_residuals.points[p.piezometer_id]
                if pz_res.expected_head_m is not None:
                    exp_head_str = f"{pz_res.expected_head_m:.3f} m"
                if pz_res.head_residual_m is not None:
                    res_str = f"{pz_res.head_residual_m:+.3f} m"
                if pz_res.residual_uncertainty_m is not None:
                    unc_str = f"±{pz_res.residual_uncertainty_m:.3f} m"

            if latest_telemetry and not is_valid_meas:
                marker_sym, marker_col = "x", "#b37feb"
            else:
                marker_sym, marker_col = _detection_symbol_and_color(det_state)

            status_str = det_state.value if det_state is not None else "BASELINE / INITIAL"

            hover_pz = (
                f"<b>Observation Piezometer: {pz_disp} ({p.piezometer_id})</b><br>"
                f"Aquifer: {p_aq}<br>"
                f"Screen: {pm['scr_top']:.1f}–{pm['scr_bot']:.1f} m bgl<br>"
                f"Observed Head: {obs_head_str}<br>"
                f"Expected Head: {exp_head_str}<br>"
                f"Residual (H_exp - H_obs): {res_str}<br>"
                f"Uncertainty: {unc_str}<br>"
                f"Validity: {validity_str}<br>"
                f"Detection Status: {status_str}"
            )

            # Slender observation casing
            cx, cy, cz, ci, cj, ck = pm["casing"]
            fig.add_trace(
                go.Mesh3d(
                    x=cx, y=cy, z=cz, i=ci, j=cj, k=ck,
                    color="#cbd5e1",
                    opacity=0.80,
                    flatshading=True,
                    name=f"PZ Casing: {p.piezometer_id}",
                    legendgroup="piezometers",
                    showlegend=False,
                    hovertemplate=hover_pz + "<extra></extra>",
                )
            )
            # Piezometer screen interval
            sx, sy, sz, si, sj, sk = pm["screen"]
            fig.add_trace(
                go.Mesh3d(
                    x=sx, y=sy, z=sz, i=si, j=sj, k=sk,
                    color=marker_col,
                    opacity=0.95,
                    flatshading=True,
                    name=f"PZ Screen: {p.piezometer_id}",
                    legendgroup="piezometers",
                    showlegend=False,
                    hovertemplate=hover_pz + "<extra></extra>",
                )
            )
            # Sensor marker at observation depth
            fig.add_trace(
                go.Scatter3d(
                    x=[p.x_m],
                    y=[p.y_m],
                    z=[pm["z_obs"]],
                    mode="markers+text",
                    marker=dict(size=8, color=marker_col, symbol=marker_sym, line=dict(color="#0f172a", width=1.2)),
                    text=[pz_disp],
                    textposition="top center",
                    textfont=dict(size=10, color=marker_col),
                    name=f"Piezometer: {p.piezometer_id} [{status_str}]",
                    legendgroup="piezometers",
                    legendgrouptitle_text="Observation Piezometers" if p_idx == 0 else None,
                    showlegend=True,
                    hovertemplate=hover_pz + "<extra></extra>",
                )
            )
            # Observed hydraulic head point (sparse measurement marker, never interpolated)
            if obs_head_val is not None and hydraulic_metric == "head":
                fig.add_trace(
                    go.Scatter3d(
                        x=[p.x_m],
                        y=[p.y_m],
                        z=[obs_head_val * vertical_exaggeration],
                        mode="markers",
                        marker=dict(size=5, color=marker_col, symbol="circle", line=dict(color="#ffffff", width=1)),
                        name=f"Observed Head: {pz_disp}",
                        legendgroup="piezometers",
                        showlegend=False,
                        hovertemplate=hover_pz + "<extra></extra>",
                    )
                )

    # 5. Hidden wells ONLY in simulation_truth mode
    if mode == "simulation_truth" and truth_config is not None:
        for h_idx, hw in enumerate(w for w in truth_config.wells if w.role != "registered"):
            hw_aq = hw.aquifer_layer_id or aq_cfg.default_aquifer_id
            if hw_aq not in active_aq_filter:
                continue
            scr_top = hw.screen_top_depth_m if hw.screen_top_depth_m is not None else 10.0
            scr_bot = hw.screen_bottom_depth_m if hw.screen_bottom_depth_m is not None else max(scr_top + 10.0, 25.0)
            z_scr_bot = _depth_to_z(ground_elev, scr_bot, vertical_exaggeration)
            hw_rate = hw.schedule[-1].rate_m3_per_day if hw.schedule else 0.0
            fig.add_trace(
                go.Scatter3d(
                    x=[hw.x_m, hw.x_m],
                    y=[hw.y_m, hw.y_m],
                    z=[z_top_ground, z_scr_bot],
                    mode="lines+markers+text",
                    line=dict(color="#ff4d4f", width=7, dash="dash"),
                    marker=dict(size=8, color="#ff4d4f", symbol="x"),
                    text=[f"HIDDEN: {hw.well_id}", ""],
                    textposition="top center",
                    name=f"[HIDDEN TRUTH ONLY] Well: {hw.well_id}",
                    legendgroup="truth_only",
                    legendgrouptitle_text="Layer A Simulation Truth" if h_idx == 0 else None,
                    hovertemplate=(
                        f"<b>[LAYER A TRUTH] Hidden Well: {hw.well_id}</b><br>"
                        f"Aquifer: {hw_aq}<br>"
                        f"Screen: {scr_top:.1f}–{scr_bot:.1f} m bgl<br>"
                        f"Latest Scheduled Rate: {hw_rate:.1f} m3/d<extra></extra>"
                    ),
                )
            )

    scene_camera = dict(eye=_camera_eye_for_preset(camera_preset))
    mode_title = "Operational View (Observable Only)" if mode == "operational" else "Simulation Ground Truth [Layer A]"
    min_elev = static_geom["z_base"] / max(vertical_exaggeration, 1e-6)
    elev_ticks = np.linspace(min_elev, ground_elev, 5)
    theme_layout = get_plotly_theme_layout()
    fig.update_layout(
        title=f"3D Geological & Hydraulic Digital Twin — {mode_title} | VE {vertical_exaggeration:.1f}x",
        uirevision=uirevision_key or camera_preset,
        paper_bgcolor=theme_layout["paper_bgcolor"],
        font=theme_layout["font"],
        scene=dict(
            bgcolor="#0B1220",
            xaxis=dict(title="Easting X (m)", gridcolor="#26364B", zerolinecolor="#26364B", backgroundcolor="#142033"),
            yaxis=dict(title="Northing Y (m)", gridcolor="#26364B", zerolinecolor="#26364B", backgroundcolor="#142033"),
            zaxis=dict(
                title=f"Elevation (m, VE {vertical_exaggeration:.1f}x)",
                tickvals=[float(e * vertical_exaggeration) for e in elev_ticks],
                ticktext=[f"{e:.0f} m" for e in elev_ticks],
                gridcolor="#26364B",
                zerolinecolor="#26364B",
                backgroundcolor="#142033",
            ),
            camera=scene_camera,
            aspectmode="manual",
            aspectratio=dict(x=1.25, y=1.25, z=0.82),
        ),
        margin=dict(l=0, r=0, t=44, b=0),
        height=680,
        legend=dict(
            orientation="v",
            yanchor="top",
            y=0.98,
            xanchor="left",
            x=0.01,
            bgcolor="rgba(15, 23, 42, 0.72)",
            font=dict(size=10),
            groupclick="toggleitem",
        ),
    )
    return fig
