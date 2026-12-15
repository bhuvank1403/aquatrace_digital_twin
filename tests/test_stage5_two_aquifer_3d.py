"""Stage 5 — Two-Aquifer 3D Digital Twin Completion Tests."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from streamlit.testing.v1 import AppTest

from aquatrace.scenarios.loader import load_scenario
from aquatrace.schemas.telemetry import ChannelStatus, SensorQualityFlag
from aquatrace.simulation.observable import evaluate_operational_hydraulic_field
from aquatrace.ui.plot_3d import _STATIC_GEOMETRY_CACHE, build_aquifer_3d_figure
from aquatrace.ui.state import DigitalTwinController

APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")


def test_stage5_two_aquifer_geometry_ordering_and_distinct_colors() -> None:
    _STATIC_GEOMETRY_CACHE.clear()
    cfg = load_scenario("S13")
    ctrl = DigitalTwinController(config=cfg, scenario_id="S13")
    solved_aqs = ctrl.observable_context.aquifer.get_solved_aquifers()
    fields_t0 = {
        aq.aquifer_id: evaluate_operational_hydraulic_field(
            ctrl.observable_context, [], 0.0, 0, aquifer_id=aq.aquifer_id
        )
        for aq in solved_aqs
    }
    fig = build_aquifer_3d_figure(
        field=next(iter(fields_t0.values())),
        mode="operational",
        observable_context=ctrl.observable_context,
        aquifer_fields=fields_t0,
        view_style="cutaway",
        strata_opacity=0.45,
        latest_telemetry=None,
    )

    # 1 & 2: Two aquifers and three confining strata rendered with distinct colors & legend groups
    strata_meshes = [tr for tr in fig.data if tr.type == "mesh3d" and tr.legendgroup == "confining_strata"]
    aq_meshes = [tr for tr in fig.data if tr.type == "mesh3d" and tr.legendgroup == "aquifers"]
    assert len(strata_meshes) == 6  # 3 confining strata x 2 cutaway prisms
    assert len(aq_meshes) == 4  # 2 confined aquifers x 2 cutaway prisms

    strata_colors = {tr.color for tr in strata_meshes}
    aq_colors = {tr.color for tr in aq_meshes}
    assert len(strata_colors) == 3
    assert len(aq_colors) == 2
    assert strata_colors.isdisjoint(aq_colors)

    # 3: Exact physical elevation ordering (ground 50 -> surficial -> shallow -> middle shale -> deep -> bedrock)
    def z_bounds(name_prefix: str) -> tuple[float, float]:
        zs = [float(z) for tr in fig.data if (tr.name or "").startswith(name_prefix) for z in tr.z]
        return min(zs), max(zs)

    surf_min, surf_max = z_bounds("Surficial Clay")
    shal_min, shal_max = z_bounds("Upper Confined Sand Aquifer")
    mid_min, mid_max = z_bounds("Middle Impermeable Shale")
    deep_min, deep_max = z_bounds("Main Deep Confined Aquifer")
    base_min, base_max = z_bounds("Impermeable Basement Bedrock")
    assert base_max <= deep_min + 1e-6
    assert deep_max <= mid_min + 1e-6
    assert mid_max <= shal_min + 1e-6
    assert shal_max <= surf_min + 1e-6
    assert abs(surf_max - 50.0 * 5.0) < 1e-6


def test_stage5_well_penetration_pz_placement_and_no_fabricated_screens() -> None:
    # 4 & 13: S13 explicit screen intervals vs S02 unconfigured PZ screen intervals
    cfg13 = load_scenario("S13")
    ctrl13 = DigitalTwinController(config=cfg13, scenario_id="S13")
    fig13 = build_aquifer_3d_figure(
        field=None,
        mode="operational",
        observable_context=ctrl13.observable_context,
    )
    # Borewell A & B penetrate into deep aquifer (bottom 54-55 m bgl -> elev -4..-5 m -> z -20..-25)
    # Borewell D terminates in shallow aquifer (bottom 22 m bgl -> elev 28 m -> z +140)
    well_a_z = [float(z) for tr in fig13.data if tr.name == "Registered Well: borewell_a (aq_deep_confined)" for z in tr.z]
    well_d_z = [float(z) for tr in fig13.data if tr.name == "Registered Well: borewell_d (aq_shallow_confined)" for z in tr.z]
    assert min(well_a_z) < 0.0
    assert min(well_d_z) > 100.0

    # PZs rendered visually distinct from wells (dashed stem + PZ Screen when configured)
    pz_screens_13 = [tr for tr in fig13.data if tr.type == "mesh3d" and (tr.name or "").startswith("PZ Screen:")]
    assert len(pz_screens_13) == 3

    # Single-aquifer legacy S02 has NO configured PZ screen intervals -> must NOT fabricate screen Mesh3d
    cfg02 = load_scenario("S02")
    ctrl02 = DigitalTwinController(config=cfg02, scenario_id="S02")
    ctrl02.step_n(3)
    op02 = {ctrl02.observable_context.aquifer.default_aquifer_id: ctrl02.get_3d_field(2, "operational")}
    fig02 = build_aquifer_3d_figure(
        field=next(iter(op02.values())),
        mode="operational",
        observable_context=ctrl02.observable_context,
        aquifer_fields=op02,
        latest_telemetry=ctrl02.telemetry_frames[2],
    )
    pz_screens_02 = [tr for tr in fig02.data if tr.type == "mesh3d" and (tr.name or "").startswith("PZ Screen:")]
    assert len(pz_screens_02) == 0
    assert "Screen: Not configured" in fig02.to_json()


def test_stage5_hydraulic_surfaces_update_on_pump_rate_and_recovery_and_t0() -> None:
    # 5, 6, 7, 8: Baseline t=0, active pumping updates, rate change, shutdown & recovery
    cfg = load_scenario("S13")
    ctrl = DigitalTwinController(config=cfg, scenario_id="S13")
    solved_aqs = ctrl.observable_context.aquifer.get_solved_aquifers()

    # t = 0 baseline surfaces present without telemetry
    fields_t0 = {
        aq.aquifer_id: evaluate_operational_hydraulic_field(
            ctrl.observable_context, [], 0.0, 0, aquifer_id=aq.aquifer_id
        )
        for aq in solved_aqs
    }
    fig_t0 = build_aquifer_3d_figure(
        field=next(iter(fields_t0.values())),
        mode="operational",
        observable_context=ctrl.observable_context,
        aquifer_fields=fields_t0,
        latest_telemetry=None,
    )
    surfs_t0 = [tr for tr in fig_t0.data if tr.type == "surface" and tr.legendgroup == "hydraulics"]
    assert len(surfs_t0) == 2
    assert "Baseline H0 (t = 0)" in fig_t0.to_json()

    # Step past Borewell A (t=0.1) and Borewell B (t=0.35) active pumping (step 200 ~ t=0.694 d)
    ctrl.step_n(200)
    idx_pump = len(ctrl.telemetry_frames) - 1
    fields_pump = {aq.aquifer_id: ctrl.get_3d_field(idx_pump, "operational", aquifer_id=aq.aquifer_id) for aq in solved_aqs}
    fig_pump = build_aquifer_3d_figure(
        field=next(iter(fields_pump.values())),
        mode="operational",
        observable_context=ctrl.observable_context,
        aquifer_fields=fields_pump,
        latest_telemetry=ctrl.telemetry_frames[idx_pump],
    )
    surfs_pump = [tr for tr in fig_pump.data if tr.type == "surface" and tr.legendgroup == "hydraulics"]
    deep_t0_min = float(np.min(surfs_t0[1].surfacecolor))
    deep_pump_min = float(np.min(surfs_pump[1].surfacecolor))
    assert deep_pump_min < deep_t0_min - 0.5  # Deep potentiometric head dropped visibly

    # Drawdown metric anchors relief downward from each aquifer's roof elevation
    fig_dd = build_aquifer_3d_figure(
        field=next(iter(fields_pump.values())),
        mode="operational",
        observable_context=ctrl.observable_context,
        aquifer_fields=fields_pump,
        hydraulic_metric="drawdown",
        latest_telemetry=ctrl.telemetry_frames[idx_pump],
    )
    surfs_dd = [tr for tr in fig_dd.data if tr.type == "surface" and tr.legendgroup == "hydraulics"]
    assert np.max(surfs_dd[0].z) <= (50.0 - 12.0) * 5.0 + 1e-6  # Shallow roof 12 m bgl
    assert np.max(surfs_dd[1].z) <= (50.0 - 32.0) * 5.0 + 1e-6  # Deep roof 32 m bgl

    # Complete simulation through shutdown (t=1.2) and recovery (t=2.0)
    ctrl.run_complete()
    idx_shut = next(i for i, tf in enumerate(ctrl.telemetry_frames) if tf.timestamp_days >= 1.25)
    idx_end = len(ctrl.telemetry_frames) - 1
    deep_shut = ctrl.get_3d_field(idx_shut, "operational", aquifer_id="aq_deep_confined")
    deep_end = ctrl.get_3d_field(idx_end, "operational", aquifer_id="aq_deep_confined")
    assert float(np.min(deep_end.head_m)) > float(np.min(deep_shut.head_m)) + 0.3  # Head recovering upward

    # Verify all 5 visualization styles & camera presets execute cleanly
    for preset, style in [
        ("default", "cutaway"),
        ("default", "transparent"),
        ("cross_section", "cutaway"),
        ("top_down", "transparent"),
        ("default", "hydraulic"),
    ]:
        fig_mode = build_aquifer_3d_figure(
            field=next(iter(fields_pump.values())),
            mode="operational",
            observable_context=ctrl.observable_context,
            aquifer_fields=fields_pump,
            camera_preset=preset,
            view_style=style,  # type: ignore[arg-type]
        )
        assert len(fig_mode.data) >= 5


def test_stage5_missing_telemetry_s14_isolation_and_overview_apptest() -> None:
    # 9, 10, 11: Missing telemetry + S14 hidden truth isolation + S13 Overview AppTest
    cfg14 = load_scenario("S14")
    ctrl14 = DigitalTwinController(config=cfg14, scenario_id="S14")
    ctrl14.step_n(220)  # Past t=0.60 hidden onset
    idx = len(ctrl14.telemetry_frames) - 1
    solved_aqs = ctrl14.observable_context.aquifer.get_solved_aquifers()
    op_fields = {aq.aquifer_id: ctrl14.get_3d_field(idx, "operational", aquifer_id=aq.aquifer_id) for aq in solved_aqs}

    # Inject MISSING WL measurement on pz_1
    tel_miss = ctrl14.telemetry_frames[idx].model_copy(deep=True)
    orig_pz = tel_miss.measurements["pz_1"]
    tel_miss.measurements["pz_1"] = orig_pz.model_copy(
        update={
            "measured_head_m": None,
            "channel_validity": orig_pz.channel_validity.model_copy(update={"water_level": ChannelStatus.MISSING}),
            "quality_flags": [SensorQualityFlag.MISSING],
        }
    )
    fig_miss = build_aquifer_3d_figure(
        field=next(iter(op_fields.values())),
        mode="operational",
        observable_context=ctrl14.observable_context,
        truth_config=cfg14,  # Must stay strictly ignored in operational mode
        aquifer_fields=op_fields,
        latest_telemetry=tel_miss,
        latest_residuals=ctrl14.residual_frames[idx],
        latest_detections=ctrl14.detection_frames[idx],
    )
    fig_json = fig_miss.to_json()
    assert "borewell_c" not in fig_json
    assert "HIDDEN" not in fig_json
    assert "Observed Head: pz_1" not in fig_json
    assert "Observed Head: UNAVAILABLE" in fig_json

    # AppTest verifying S13 Overview renders cleanly at t=0 and updates after stepping
    at = AppTest.from_file(APP_PATH, default_timeout=60).run()
    assert not at.exception
    at.sidebar.selectbox(key="sidebar_scenario_select").set_value("S13").run()
    at.sidebar.button(key="btn_load_scenario").click().run()
    assert not at.exception
    assert "Two-aquifer monitoring environment" in "\n".join(m.value for m in at.markdown)
    at.sidebar.button(key="btn_run_50").click().run()
    assert not at.exception
