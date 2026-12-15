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


def _short_well_label(well_id: str, label: str) -> str:
    """Return compact borewell callout (e.g. A, B, D) while keeping well_id in hover/legend."""
    m = re.search(r"Borewell\s+([A-Za-z0-9]+)", label.strip(), flags=re.IGNORECASE)
    if m:
        return m.group(1).upper()
    m_id = re.match(r"^borewell_([A-Za-z0-9]+)$", well_id.strip(), flags=re.IGNORECASE)
    if m_id:
        return m_id.group(1).upper()
    return well_id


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
    aq_depth_map = {a.aquifer_id: (a.top_depth_m, a.bottom_depth_m) for a in aq.get_solved_aquifers()}
    for w in observable_context.monitored_wells:
        w_aq = w.aquifer_layer_id or aq.default_aquifer_id
        aq_top, aq_bot = aq_depth_map.get(w_aq, (0.0, max(aq.thickness_m, 20.0)))
        has_explicit_screen = w.screen_top_depth_m is not None and w.screen_bottom_depth_m is not None
        scr_top = float(w.screen_top_depth_m) if has_explicit_screen else aq_top
        scr_bot = float(w.screen_bottom_depth_m) if has_explicit_screen else aq_bot
        z_casing_bot = _depth_to_z(ground_elev, scr_top if has_explicit_screen else aq_bot, vertical_exaggeration)
        z_st = _depth_to_z(ground_elev, scr_top, vertical_exaggeration)
        z_sb = _depth_to_z(ground_elev, scr_bot, vertical_exaggeration)
        well_meshes[w.well_id] = {
            "casing": _build_cylinder_mesh_coords(w.x_m, w.y_m, well_radius, z_casing_bot, z_g, n_sides=10),
            "screen": _build_cylinder_mesh_coords(w.x_m, w.y_m, well_radius * 1.18, z_sb, z_st, n_sides=10) if has_explicit_screen else None,
            "wellhead": _build_cylinder_mesh_coords(w.x_m, w.y_m, well_radius * 1.55, z_g, z_g + 1.4 * vertical_exaggeration, n_sides=10),
            "has_screen": has_explicit_screen,
            "scr_top": scr_top,
            "scr_bot": scr_bot,
            "penetration_bot": scr_bot if has_explicit_screen else aq_bot,
            "z_top": z_g + 2.2 * vertical_exaggeration,
        }

    pz_meshes = {}
    for p in observable_context.piezometers:
        has_explicit_screen = p.screen_top_depth_m is not None and p.screen_bottom_depth_m is not None
        scr_top = float(p.screen_top_depth_m) if has_explicit_screen else float(p.observation_depth_m)
        scr_bot = float(p.screen_bottom_depth_m) if has_explicit_screen else float(p.observation_depth_m)
        z_st = _depth_to_z(ground_elev, scr_top, vertical_exaggeration)
        z_sb = _depth_to_z(ground_elev, scr_bot, vertical_exaggeration)
        z_obs = _depth_to_z(ground_elev, p.observation_depth_m, vertical_exaggeration)
        z_drop_bot = min(z_obs, z_sb) if has_explicit_screen else z_obs
        pz_meshes[p.piezometer_id] = {
            "screen": _build_cylinder_mesh_coords(p.x_m, p.y_m, pz_radius * 1.20, z_sb, z_st, n_sides=8) if has_explicit_screen else None,
            "has_screen": has_explicit_screen,
            "scr_top": scr_top,
            "scr_bot": scr_bot,
            "z_obs": z_obs,
            "z_drop_bot": z_drop_bot,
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
        return {"x": 0.0, "y": -0.01, "z": 2.30}
    if preset == "cross_section":
        return {"x": 0.0, "y": -2.15, "z": 0.20}
    # Slightly closer balanced isometric angle filling frame without clipping cutaway interior
    return {"x": 1.38, "y": -1.50, "z": 0.94}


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
    height: int = 680,
    show_title: bool = True,
    paper_bgcolor: str | None = None,
    scene_bgcolor: str | None = None,
    highlight_well_id: str | None = None,
    flow_step_phase: int = 0,
    simplify_legend: bool = False,
    show_colorbar: bool = True,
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
                colorscale=[[0, "#6aa94a"], [1, "#6aa94a"]],
                opacity=0.28 if view_style == "cutaway" else 0.12,
                showscale=False,
                name="Ground Surface (0 m bgl)",
                legendgroup="confining_strata",
                legendgrouptitle_text=None if simplify_legend else "Geological & Confining Strata",
                showlegend=(not simplify_legend),
                hovertemplate=f"Ground Surface<br>Elevation: {ground_elev:.1f} m<br>Depth: 0.0 m bgl<extra></extra>",
            )
        )

        # Warm earth/ochre clay & shale palette starkly separating confining units from water-bearing aquifers
        stratum_palette = ["#c9a26b", "#b88d52", "#474b54", "#8a5a33"]
        eff_strata_op = max(0.32, min(strata_opacity * 1.45, 0.72)) if view_style == "cutaway" else max(0.08, min(strata_opacity * 0.45, 0.22))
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
                    name="Confining Layer" if simplify_legend else sb["name"],
                    hovertemplate=hover,
                    legendgroup="confining_strata",
                    legendgrouptitle=None,
                    showlegend=(idx == 0 and p_idx == 0) if simplify_legend else (p_idx == 0),
                )

        # Crisp cyan Shallow Aquifer vs royal-cobalt Deep Aquifer blocks
        aq_palette = ["#18b8f0", "#1b4fd8", "#0369a1"]
        eff_aq_op = max(0.30, min(strata_opacity * 1.55, 0.72)) if view_style == "cutaway" else max(0.09, min(strata_opacity * 0.48, 0.24))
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
                aq_short_name = (
                    "Shallow Aquifer"
                    if ("shallow" in ab["aquifer_id"].lower() or "shallow" in ab["name"].lower())
                    else ("Deep Aquifer" if ("deep" in ab["aquifer_id"].lower() or "deep" in ab["name"].lower()) else ab["name"])
                )
                _add_mesh3d_prism(
                    fig,
                    verts=verts,
                    color=col,
                    opacity=eff_aq_op,
                    name=aq_short_name if simplify_legend else f"{ab['name']} (Confined Block)",
                    hovertemplate=hover,
                    legendgroup="aquifers",
                    legendgrouptitle=None if simplify_legend else ("Confined Aquifers" if idx == 0 and p_idx == 0 else None),
                    showlegend=(p_idx == 0),
                )

    # Permanent readable geological labels along back-right edge + interior cutaway callouts
    if show_layer_labels:
        label_x = extent_x[1]
        label_y = extent_y[1]
        lbl_xs, lbl_ys, lbl_zs, lbl_texts = [], [], [], []
        lbl_xs.append(label_x)
        lbl_ys.append(label_y)
        lbl_zs.append(static_geom["z_ground"])
        lbl_texts.append(f"Ground ({ground_elev:.0f} m)")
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
    aq_colorscales = [
        [[0.0, "#083344"], [0.45, "#0891b2"], [0.85, "#22d3ee"], [1.0, "#cffafe"]],
        [[0.0, "#1e1b4b"], [0.45, "#1d4ed8"], [0.85, "#60a5fa"], [1.0, "#dbeafe"]],
        "Viridis",
    ]
    aq_contour_colors = ["#67e8f9", "#93c5fd", "#a5f3fc"]
    is_baseline_t0 = latest_telemetry is None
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

        use_drawdown = hydraulic_metric == "drawdown"
        if use_drawdown:
            # Anchor drawdown cone downward from this aquifer's own confined roof elevation
            z_aq_roof = _depth_to_z(ground_elev, aq.top_depth_m, vertical_exaggeration)
            z_surface = z_aq_roof - dd_grid * vertical_exaggeration
        else:
            z_surface = head_grid * vertical_exaggeration

        if is_baseline_t0:
            mode_tag = "Baseline H0 (t = 0)"
        elif mode == "operational":
            mode_tag = "Operational Expected"
        else:
            mode_tag = "Simulation Truth"

        surf_color = dd_grid if use_drawdown else head_grid
        cscale = ("YlOrRd" if idx == 0 else "Plasma") if use_drawdown else aq_colorscales[idx % len(aq_colorscales)]
        cb_title = f"Drawdown s (m) [{aq.aquifer_id}]" if use_drawdown else f"Head H (m) [{aq.aquifer_id}]"
        metric_line = (
            "Expected Drawdown s: %{surfacecolor:.3f} m"
            if use_drawdown
            else "Potentiometric Head H: %{surfacecolor:.3f} m"
        )
        cb_y = 0.72 - idx * 0.42

        fig.add_trace(
            go.Surface(
                x=x_grid,
                y=y_grid,
                z=z_surface,
                surfacecolor=surf_color,
                colorscale=cscale,
                opacity=0.84 if view_style == "hydraulic" else (0.64 if idx == 0 else 0.72),
                contours=dict(
                    z=dict(
                        show=True,
                        usecolormap=False,
                        color=aq_contour_colors[idx % len(aq_contour_colors)],
                        highlightcolor="#ffffff",
                        project=dict(z=False),
                    )
                ),
                colorbar=dict(
                    title=dict(text=cb_title, font=dict(size=10)),
                    x=1.01,
                    y=cb_y,
                    thickness=8,
                    len=0.34,
                    tickfont=dict(size=9),
                ),
                showscale=show_colorbar,
                    name=(f"{aq.name} Water Level" if simplify_legend else f"Potentiometric Surface — {aq.name} ({mode_tag})"),
                    legendgroup="hydraulics",
                    legendgrouptitle_text=None if simplify_legend else ("Hydraulic Surfaces" if idx == 0 else None),
                    showlegend=(not simplify_legend),
                    hovertemplate=(
                        f"<b>Confined Hydraulic Surface — {aq.name}</b><br>"
                        f"Aquifer Interval: {aq.top_depth_m:.1f}–{aq.bottom_depth_m:.1f} m bgl<br>"
                        f"Source: {mode_tag} (Confined potentiometric response)<br>"
                        "x: %{x:.1f} m, y: %{y:.1f} m<br>"
                        f"{metric_line}<extra></extra>"
                    ),
                )
            )

        # Darcy flux / pore velocity vectors — visible directional flow inside the aquifer driven strictly by solved gradients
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

            step = max(1, len(x_grid) // 5)
            xs_sub = x_grid[::step]
            ys_sub = y_grid[::step]
            xx, yy = np.meshgrid(xs_sub, ys_sub)
            uu = vx_grid[::step, ::step]
            vv = vy_grid[::step, ::step]
            if show_illustrative_layers and view_style != "hydraulic":
                z_flow_base = np.full_like(xx, _depth_to_z(ground_elev, 0.5 * (aq.top_depth_m + aq.bottom_depth_m), vertical_exaggeration), dtype=float)
            else:
                z_flow_base = z_surface[::step, ::step] + 0.25 * vertical_exaggeration

            mag = np.sqrt(uu ** 2 + vv ** 2)
            max_mag = float(np.max(mag)) if mag.size else 0.0
            if max_mag > 1e-9:
                span_ref = max(extent_x[1] - extent_x[0], extent_y[1] - extent_y[0], 100.0)
                arrow_len = 0.14 * span_ref
                # Scale arrow length proportionally by normalized speed (clamped to keep tiny far-field readable)
                qx, qy, qz = [], [], []
                cone_x, cone_y, cone_z, cone_u, cone_v, cone_w = [], [], [], [], [], []
                bead_x, bead_y, bead_z = [], [], []
                phase_a = ((int(flow_step_phase) % 6) + 0.5) / 6.0
                phase_b = (phase_a + 0.5) % 1.0

                for r in range(xx.shape[0]):
                    for c in range(xx.shape[1]):
                        m_rc = float(mag[r, c])
                        if m_rc <= 1e-9:
                            continue
                        norm_ratio = min(1.0, max(0.28, m_rc / max_mag))
                        dx = float(uu[r, c] / m_rc) * arrow_len * norm_ratio
                        dy = float(vv[r, c] / m_rc) * arrow_len * norm_ratio
                        x_s = float(xx[r, c])
                        y_s = float(yy[r, c])
                        z_s = float(z_flow_base[r, c])
                        x_e = x_s + dx
                        y_e = y_s + dy
                        qx.extend([x_s, x_e, None])
                        qy.extend([y_s, y_e, None])
                        qz.extend([z_s, z_s, None])
                        cone_x.append(x_e)
                        cone_y.append(y_e)
                        cone_z.append(z_s)
                        cone_u.append(dx)
                        cone_v.append(dy)
                        cone_w.append(0.0)
                        for ph in (phase_a, phase_b):
                            bead_x.append(x_s + dx * ph)
                            bead_y.append(y_s + dy * ph)
                            bead_z.append(z_s)

                fig.add_trace(
                    go.Scatter3d(
                        x=qx,
                        y=qy,
                        z=qz,
                        mode="lines",
                        line=dict(color=color, width=3.2),
                        name=("Groundwater Flow" if simplify_legend else f"{label_prefix} ({aq.aquifer_id})"),
                        legendgroup="vectors",
                        legendgrouptitle_text=None if simplify_legend else ("Flow Vectors" if idx == 0 else None),
                        showlegend=(not simplify_legend or idx == 0),
                        hoverinfo="name",
                    )
                )
                if cone_x:
                    fig.add_trace(
                        go.Cone(
                            x=cone_x,
                            y=cone_y,
                            z=cone_z,
                            u=cone_u,
                            v=cone_v,
                            w=cone_w,
                            sizemode="absolute",
                            sizeref=max(8.5, 0.055 * span_ref),
                            anchor="tip",
                            colorscale=[[0.0, color], [1.0, "#a5f3fc" if color == "#38bdf8" else "#fed7aa"]],
                            showscale=False,
                            name=f"Flow Direction ({aq.aquifer_id})",
                            legendgroup="vectors",
                            showlegend=False,
                            hovertemplate=f"<b>Groundwater Flow ({aq.name})</b><br>Direction toward active hydraulic sink<extra></extra>",
                        )
                    )
                if bead_x:
                    fig.add_trace(
                        go.Scatter3d(
                            x=bead_x,
                            y=bead_y,
                            z=bead_z,
                            mode="markers",
                            marker=dict(size=3.5, color="#e0f2fe" if color == "#38bdf8" else "#ffedd5", opacity=0.92),
                            name=f"Flow Parcels ({aq.aquifer_id})",
                            legendgroup="vectors",
                            showlegend=False,
                            hoverinfo="skip",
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
                had_prior_pump = bool(recon_w and any(ev.rate_m3_per_day > 0.5 for ev in recon_w.schedule))
                pump_status = "STOPPED / RECOVERING" if (latest_telemetry is not None and had_prior_pump) else "QUIESCENT (OFF)"
                scr_col = "#38bdf8" if (latest_telemetry is not None and had_prior_pump) else "#64748b"
                head_col = "#38bdf8" if (latest_telemetry is not None and had_prior_pump) else "#94a3b8"
                sym = "circle-open" if (latest_telemetry is not None and had_prior_pump) else "square"
                tag = "[REC]" if (latest_telemetry is not None and had_prior_pump) else "[OFF]"

            well_disp = _short_well_label(w.well_id, w.label)
            aq_badge = "Shallow" if "shallow" in w_aq.lower() else ("Deep" if "deep" in w_aq.lower() else w_aq)
            flow_text = f"{flow_obs:.2f} m3/d" if flow_obs is not None else "Unavailable"
            wl_text = "Monitored" if w.water_level_monitored else "NOT_APPLICABLE (Unmonitored)"
            recon_rate = recon_w.schedule[-1].rate_m3_per_day if (recon_w is not None and recon_w.schedule) else None
            recon_text = f"{recon_rate:.2f} m3/d" if recon_rate is not None else "N/A"
            scr_desc = f"{wm['scr_top']:.1f}–{wm['scr_bot']:.1f} m bgl" if wm["has_screen"] else f"Not configured (casing to {wm['penetration_bot']:.1f} m bgl)"

            hover_well = (
                f"<b>Registered Borewell: {w.well_id} ({well_disp})</b><br>"
                f"Label: {w.label}<br>"
                f"Aquifer: {w_aq}<br>"
                f"Screen: {scr_desc}<br>"
                f"Observable Status: {pump_status}<br>"
                f"Measured Flow: {flow_text} (Reconstructed: {recon_text})<br>"
                f"Water-Level Monitoring: {wl_text}<br>"
                "<i>Note: Casing diameter is schematic for 3D visibility.</i>"
            )

            # Cylindrical casing (bright silver/slate extending strictly to configured aquifer depth)
            cx, cy, cz, ci, cj, ck = wm["casing"]
            fig.add_trace(
                go.Mesh3d(
                    x=cx, y=cy, z=cz, i=ci, j=cj, k=ck,
                    color="#cbd5e1",
                    opacity=0.95,
                    flatshading=True,
                    name=f"Registered Well: {w.well_id} ({w_aq})" if not wm["has_screen"] else f"Borewell Casing: {w.well_id}",
                    legendgroup="wells",
                    legendgrouptitle_text=None if simplify_legend else ("Registered Borewells (Schematic)" if (w_idx == 0 and not wm["has_screen"]) else None),
                    showlegend=((w_idx == 0) if simplify_legend else (not wm["has_screen"])) if not wm["has_screen"] else False,
                    hovertemplate=hover_well + "<extra></extra>",
                )
            )
            # Cylindrical screen interval (rendered only when screen bounds are explicitly configured)
            if wm["screen"] is not None:
                sx, sy, sz, si, sj, sk = wm["screen"]
                fig.add_trace(
                    go.Mesh3d(
                        x=sx, y=sy, z=sz, i=si, j=sj, k=sk,
                        color=scr_col,
                        opacity=0.98,
                        flatshading=True,
                        name="Borewell" if simplify_legend else f"Registered Well: {w.well_id} ({w_aq})",
                        legendgroup="wells",
                        legendgrouptitle_text=None if simplify_legend else ("Registered Borewells (Schematic)" if w_idx == 0 else None),
                        showlegend=(w_idx == 0) if simplify_legend else True,
                        hovertemplate=hover_well + "<extra></extra>",
                    )
                )
            # Surface emerald/slate wellhead collar
            is_selected_well = highlight_well_id is not None and w.well_id == highlight_well_id
            collar_col = "#1fc16b" if is_pumping else ("#f5b83d" if cmd_pending else ("#2fa8ff" if is_selected_well else "#3b465c"))
            wx, wy, wz, wi, wj, wk = wm["wellhead"]
            fig.add_trace(
                go.Mesh3d(
                    x=wx, y=wy, z=wz, i=wi, j=wj, k=wk,
                    color=collar_col,
                    opacity=0.98,
                    flatshading=True,
                    name=f"Wellhead: {w.well_id} {tag}",
                    legendgroup="wells",
                    showlegend=False,
                    hovertemplate=hover_well + "<extra></extra>",
                )
            )
            aq_tag_short = "S" if "shallow" in w_aq.lower() else ("D" if "deep" in w_aq.lower() else w_aq)
            # Surface pump symbol + concise borewell identifier (+ optional selection halo)
            base_lbl = f"Well {well_disp} [{aq_tag_short}]" if (simplify_legend and len(solved_aquifers) > 1 and len(well_disp) <= 2) else well_disp
            short_txt = (
                f"{base_lbl} [ON]"
                if is_pumping
                else (
                    f"{base_lbl} {tag}"
                    if (cmd_pending or (latest_telemetry is not None and not flow_valid) or tag == "[REC]")
                    else base_lbl
                )
            )
            if is_selected_well:
                fig.add_trace(
                    go.Scatter3d(
                        x=[w.x_m],
                        y=[w.y_m],
                        z=[wm["z_top"]],
                        mode="markers",
                        marker=dict(
                            size=14,
                            color="rgba(56, 189, 248, 0.25)",
                            symbol="circle-open",
                            line=dict(color="#38bdf8", width=3.5),
                        ),
                        name=f"Selected Borewell: {well_disp}",
                        legendgroup="wells",
                        showlegend=False,
                        hoverinfo="skip",
                    )
                )
            fig.add_trace(
                go.Scatter3d(
                    x=[w.x_m],
                    y=[w.y_m],
                    z=[wm["z_top"]],
                    mode="markers+text",
                    marker=dict(
                        size=9 if (is_pumping or is_selected_well) else 6,
                        color=collar_col,
                        symbol=sym,
                        line=dict(color="#38bdf8" if is_selected_well else "#0f172a", width=2 if is_selected_well else 1),
                    ),
                    text=[short_txt],
                    textposition="top center",
                    textfont=dict(size=12 if is_selected_well else 11, color="#38bdf8" if is_selected_well else ("#fde68a" if is_pumping else "#f8fafc")),
                    legendgroup="wells",
                    showlegend=False,
                    hovertemplate=hover_well + "<extra></extra>",
                )
            )

    # 4. Observation Piezometers (Visually Distinct Amber Dashed Drops from Borewells)
    if show_piezometers:
        for p_idx, p in enumerate(observable_context.piezometers):
            p_aq = p.aquifer_layer_id or aq_cfg.default_aquifer_id
            if p_aq not in active_aq_filter:
                continue

            pm = static_geom["pz_meshes"][p.piezometer_id]
            pz_disp = _short_pz_label(p.piezometer_id, p.label)
            det_out = latest_detections.get(p.piezometer_id) if latest_detections else None
            det_state = det_out.state if det_out is not None else None

            obs_head_str = "UNAVAILABLE (Pre-simulation t = 0)" if latest_telemetry is None else "UNAVAILABLE"
            obs_head_val: float | None = None
            exp_head_str = "Baseline H0" if latest_telemetry is None else "UNAVAILABLE"
            res_str = "Not computed (t = 0)" if latest_telemetry is None else "UNAVAILABLE"
            unc_str = "Not computed (t = 0)" if latest_telemetry is None else "UNAVAILABLE"
            validity_str = "BASELINE (No telemetry yet)" if latest_telemetry is None else "NO DATA"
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

            if latest_telemetry is None:
                marker_sym, marker_col = "circle", "#f59e0b"
            elif not is_valid_meas:
                marker_sym, marker_col = "x", "#b37feb"
            else:
                marker_sym, marker_col = _detection_symbol_and_color(det_state)

            status_str = det_state.value if det_state is not None else "BASELINE / INITIAL"
            pz_scr_desc = (
                f"{pm['scr_top']:.1f}–{pm['scr_bot']:.1f} m bgl"
                if pm["has_screen"]
                else "Not configured"
            )

            hover_pz = (
                f"<b>Observation Piezometer: {pz_disp} ({p.piezometer_id})</b><br>"
                f"Aquifer: {p_aq}<br>"
                f"Observation Depth: {p.observation_depth_m:.1f} m bgl<br>"
                f"Screen: {pz_scr_desc}<br>"
                f"Observed Head: {obs_head_str}<br>"
                f"Expected Head: {exp_head_str}<br>"
                f"Residual (H_exp - H_obs): {res_str}<br>"
                f"Uncertainty: {unc_str}<br>"
                f"Validity: {validity_str}<br>"
                f"Detection Status: {status_str}"
            )

            # Distinct dashed amber vertical piezometer monitoring drop-line
            fig.add_trace(
                go.Scatter3d(
                    x=[p.x_m, p.x_m],
                    y=[p.y_m, p.y_m],
                    z=[pm["z_g"], pm["z_drop_bot"]],
                    mode="lines",
                    line=dict(color="#f59e0b", width=3, dash="dash"),
                    name=f"PZ Stem: {p.piezometer_id}",
                    legendgroup="piezometers",
                    showlegend=False,
                    hovertemplate=hover_pz + "<extra></extra>",
                )
            )
            # Piezometer screen interval (rendered ONLY when explicitly configured — never fabricated)
            if pm["screen"] is not None:
                sx, sy, sz, si, sj, sk = pm["screen"]
                fig.add_trace(
                    go.Mesh3d(
                        x=sx, y=sy, z=sz, i=si, j=sj, k=sk,
                        color=marker_col,
                        opacity=0.92,
                        flatshading=True,
                        name=f"PZ Screen: {p.piezometer_id}",
                        legendgroup="piezometers",
                        showlegend=False,
                        hovertemplate=hover_pz + "<extra></extra>",
                    )
                )
            # Surface cap & readable PZ label above ground, plus downhole sensor marker at observation depth
            pz_cap_col = "#2f8cf0" if simplify_legend else "#f59e0b"
            pz_lbl_txt = (
                f"{pz_disp} ({obs_head_val:.1f} m)"
                if (simplify_legend and obs_head_val is not None)
                else pz_disp
            )
            fig.add_trace(
                go.Scatter3d(
                    x=[p.x_m, p.x_m],
                    y=[p.y_m, p.y_m],
                    z=[pm["z_g"] + 1.0 * vertical_exaggeration, pm["z_obs"]],
                    mode="markers+text",
                    marker=dict(
                        size=[6, 7],
                        color=[pz_cap_col, marker_col],
                        symbol=["circle", marker_sym],
                        line=dict(color="#0f172a", width=1),
                    ),
                    text=[pz_lbl_txt, ""],
                    textposition="top center",
                    textfont=dict(size=10, color="#cfe0ff" if simplify_legend else "#fbbf24"),
                    name="Piezometer" if simplify_legend else f"Piezometer: {p.piezometer_id} [{status_str}]",
                    legendgroup="piezometers",
                    legendgrouptitle_text=None if simplify_legend else ("Observation Piezometers" if p_idx == 0 else None),
                    showlegend=(p_idx == 0) if simplify_legend else True,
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
    resolved_paper_bg = paper_bgcolor or theme_layout["paper_bgcolor"]
    resolved_scene_bg = scene_bgcolor or "#0B1220"
    fig.update_layout(
        title=(f"3D Geological & Hydraulic Digital Twin — {mode_title} | VE {vertical_exaggeration:.1f}x" if show_title else None),
        uirevision=uirevision_key or camera_preset,
        paper_bgcolor=resolved_paper_bg,
        font=theme_layout["font"],
        scene=dict(
            bgcolor=resolved_scene_bg,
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
        margin=dict(l=0, r=(20 if (not show_colorbar or simplify_legend) else 64), t=(34 if show_title else 4), b=(28 if simplify_legend else 40)),
        height=int(height),
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.02,
            xanchor="left",
            x=0.0,
            bgcolor="rgba(15, 23, 42, 0.78)",
            font=dict(size=9),
            itemsizing="constant",
            groupclick="toggleitem",
        ),
    )
    return fig
