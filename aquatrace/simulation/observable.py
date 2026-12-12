"""Layer A -> Layer B observable sanitization & operational spatial field evaluator."""

from __future__ import annotations

from typing import TYPE_CHECKING, Sequence

from pydantic import BaseModel, ConfigDict

from aquatrace.hydraulics.field import evaluate_spatial_field
from aquatrace.schemas.ground_truth import HydraulicFieldSnapshot
from aquatrace.schemas.simulation import (
    ObservablePiezometerView,
    ObservableSimulationContext,
    ObservableWellView,
    SimulationConfig,
)
from aquatrace.schemas.telemetry import TelemetryFrame
from aquatrace.schemas.wells import WellConfig

if TYPE_CHECKING:
    from aquatrace.simulation.engine import SimulationSession


class ObservableDetectionBundle(BaseModel):
    """Deep-copied, allowlisted bundle safe for Layer C & Layer D consumers."""

    model_config = ConfigDict(extra="forbid")

    context: ObservableSimulationContext
    telemetry_frames: list[TelemetryFrame]


def build_observable_context(config: SimulationConfig) -> ObservableSimulationContext:
    """Allowlist public aquifer/geometry metadata + monitored wells ONLY (strips hidden wells & schedules)."""
    if not isinstance(config, SimulationConfig):
        raise TypeError(f"Expected SimulationConfig, got {type(config).__name__}.")

    default_aq = config.aquifer.default_aquifer_id
    monitored_wells = [
        ObservableWellView(
            well_id=w.well_id,
            label=w.label,
            x_m=float(w.x_m),
            y_m=float(w.y_m),
            effective_radius_m=float(w.effective_radius_m),
            reference_elevation_m=float(w.reference_elevation_m),
            aquifer_layer_id=w.aquifer_layer_id or default_aq,
            screen_top_depth_m=w.screen_top_depth_m,
            screen_bottom_depth_m=w.screen_bottom_depth_m,
            water_level_monitored=bool(w.water_level_monitored),
            flow_sampling_interval_days=w.flow_sensor.sampling_interval_days,
        )
        for w in config.wells
        if w.monitored
    ]

    piezometers = [
        ObservablePiezometerView(
            piezometer_id=pz.piezometer_id,
            label=pz.label,
            x_m=float(pz.x_m),
            y_m=float(pz.y_m),
            observation_depth_m=float(pz.observation_depth_m),
            reference_elevation_m=float(pz.reference_elevation_m),
            aquifer_layer_id=pz.aquifer_layer_id or default_aq,
            screen_top_depth_m=pz.screen_top_depth_m,
            screen_bottom_depth_m=pz.screen_bottom_depth_m,
            sampling_interval_days=float(
                pz.sampling_interval_days if pz.sampling_interval_days is not None else config.timestep_days
            ),
        )
        for pz in config.piezometers
    ]

    return ObservableSimulationContext(
        aquifer=config.aquifer.model_copy(deep=True),
        grid=config.grid.model_copy(deep=True),
        timestep_days=float(config.timestep_days),
        duration_days=float(config.duration_days),
        monitored_wells=monitored_wells,
        piezometers=piezometers,
        baseline_mode=config.baseline_mode,
        measured_baseline_window_days=float(config.measured_baseline_window_days),
    )


def extract_observable_inputs(session: SimulationSession) -> ObservableDetectionBundle:
    """Extract deep-copied sanitized context and observable telemetry frames from a session."""
    return ObservableDetectionBundle(
        context=session.get_observable_context(),
        telemetry_frames=session.get_telemetry_history(),
    )


def evaluate_operational_hydraulic_field(
    context: ObservableSimulationContext,
    reconstructed_monitored_wells: Sequence[WellConfig],
    time_days: float,
    step_index: int,
    aquifer_id: str | None = None,
) -> HydraulicFieldSnapshot:
    """Compute the Operational Mode 3D potentiometric surface strictly from observable inputs.

    NEVER accesses hidden wells, hidden pumping schedules, or Layer A truth snapshots.
    """
    if not isinstance(context, ObservableSimulationContext):
        raise TypeError("evaluate_operational_hydraulic_field requires ObservableSimulationContext.")

    target_aq = aquifer_id or context.aquifer.default_aquifer_id
    aq_cfg = context.aquifer.as_aquifer_config_for_layer(target_aq)
    well_aq_map = {w.well_id: w.aquifer_layer_id for w in context.monitored_wells}
    allowed_ids = set(well_aq_map)

    filtered_wells: list[WellConfig] = []
    for well in reconstructed_monitored_wells:
        if well.well_id not in allowed_ids:
            raise ValueError(
                f"Well '{well.well_id}' is not in ObservableSimulationContext.monitored_wells."
            )
        if well_aq_map[well.well_id] == target_aq:
            filtered_wells.append(well)

    snap = evaluate_spatial_field(
        wells=filtered_wells,
        grid=context.grid,
        time_days=time_days,
        step_index=step_index,
        aquifer=aq_cfg,
        background_trend=None,
        is_ground_truth=False,
    )
    snap.aquifer_id = target_aq
    return snap
