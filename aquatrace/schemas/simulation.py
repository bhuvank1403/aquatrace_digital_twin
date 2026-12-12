"""Pydantic v2 contracts for full SimulationConfig (Layer A) and allowlisted ObservableSimulationContext (Layer B)."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aquatrace.schemas.aquifer import AquiferConfig, GridConfig, PrescribedBackgroundTrend
from aquatrace.schemas.wells import PiezometerConfig, WellConfig

BaselineMode = Literal["configured_initial_head", "measured_pre_pumping"]


class SimulationGroundTruthLabels(BaseModel):
    """Layer A / Layer E scenario metadata (NEVER exposed to Layer C/D inference)."""

    model_config = ConfigDict(extra="forbid")

    has_unregistered_extraction: bool = False
    anomaly_onset_days: float | None = Field(default=None, ge=0.0)
    injected_sensor_faults: list[str] = Field(default_factory=list)
    expected_behavior: str = ""
    notes: str = ""


class SimulationConfig(BaseModel):
    """Complete declarative scenario configuration (contains privileged Layer A setup)."""

    model_config = ConfigDict(extra="forbid")

    scenario_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    description: str = ""
    random_seed: int = Field(default=42, ge=0)
    duration_days: float = Field(default=2.0, gt=0.0)
    timestep_days: float = Field(default=5.0 / 1440.0, gt=0.0)
    max_history_frames: int = Field(default=5000, ge=10, le=50000)
    aquifer: AquiferConfig = Field(default_factory=AquiferConfig)
    grid: GridConfig = Field(default_factory=GridConfig)
    background_trend: PrescribedBackgroundTrend = Field(default_factory=PrescribedBackgroundTrend)
    wells: list[WellConfig] = Field(..., min_length=1)
    piezometers: list[PiezometerConfig] = Field(..., min_length=1)
    baseline_mode: BaselineMode = "configured_initial_head"
    measured_baseline_window_days: float = Field(default=0.1, gt=0.0)
    ground_truth_labels: SimulationGroundTruthLabels = Field(default_factory=SimulationGroundTruthLabels)

    @model_validator(mode="after")
    def _validate_sim(self) -> SimulationConfig:
        if not (math.isfinite(self.duration_days) and math.isfinite(self.timestep_days)):
            raise ValueError("duration_days and timestep_days must be finite.")
        if self.timestep_days > self.duration_days:
            raise ValueError("timestep_days must not exceed duration_days.")
        w_ids = [w.well_id for w in self.wells]
        p_ids = [p.piezometer_id for p in self.piezometers]
        if len(w_ids) != len(set(w_ids)):
            raise ValueError("Well IDs must be unique within a scenario.")
        if len(p_ids) != len(set(p_ids)):
            raise ValueError("Piezometer IDs must be unique within a scenario.")
        if set(w_ids) & set(p_ids):
            raise ValueError("Well IDs and Piezometer IDs must not collide.")

        solved_map = {aq.aquifer_id: aq for aq in self.aquifer.get_solved_aquifers()}
        default_aq = self.aquifer.default_aquifer_id

        for w in self.wells:
            w_aq = w.aquifer_layer_id or default_aq
            if w_aq not in solved_map:
                raise ValueError(
                    f"Well '{w.well_id}' references unknown aquifer_layer_id '{w_aq}'; "
                    f"available solved aquifers: {sorted(solved_map)}"
                )
            if w.screen_top_depth_m is not None and w.screen_bottom_depth_m is not None:
                aq_spec = solved_map[w_aq]
                if (
                    w.screen_top_depth_m < aq_spec.top_depth_m - 1e-9
                    or w.screen_bottom_depth_m > aq_spec.bottom_depth_m + 1e-9
                ):
                    raise ValueError(
                        f"Well '{w.well_id}' screen interval [{w.screen_top_depth_m}, {w.screen_bottom_depth_m}] m "
                        f"falls outside assigned aquifer '{w_aq}' depth interval "
                        f"[{aq_spec.top_depth_m}, {aq_spec.bottom_depth_m}] m."
                    )

        for pz in self.piezometers:
            p_aq = pz.aquifer_layer_id or default_aq
            if p_aq not in solved_map:
                raise ValueError(
                    f"Piezometer '{pz.piezometer_id}' references unknown aquifer_layer_id '{p_aq}'; "
                    f"available solved aquifers: {sorted(solved_map)}"
                )
            if pz.screen_top_depth_m is not None and pz.screen_bottom_depth_m is not None:
                aq_spec = solved_map[p_aq]
                if (
                    pz.screen_top_depth_m < aq_spec.top_depth_m - 1e-9
                    or pz.screen_bottom_depth_m > aq_spec.bottom_depth_m + 1e-9
                ):
                    raise ValueError(
                        f"Piezometer '{pz.piezometer_id}' screen interval [{pz.screen_top_depth_m}, {pz.screen_bottom_depth_m}] m "
                        f"falls outside assigned aquifer '{p_aq}' depth interval "
                        f"[{aq_spec.top_depth_m}, {aq_spec.bottom_depth_m}] m."
                    )
        return self


class ObservableWellView(BaseModel):
    """Allowlisted monitored well metadata exposed to Layer C/D (strictly omits schedule & unmonitored wells)."""

    model_config = ConfigDict(extra="forbid")

    well_id: str
    label: str
    x_m: float
    y_m: float
    effective_radius_m: float = Field(..., gt=0.0)
    reference_elevation_m: float
    aquifer_layer_id: str = "aq_primary"
    screen_top_depth_m: float | None = None
    screen_bottom_depth_m: float | None = None
    water_level_monitored: bool = True
    flow_sampling_interval_days: float | None = None


class ObservablePiezometerView(BaseModel):
    """Allowlisted piezometer metadata exposed to Layer C/D (strictly omits fault parameters)."""

    model_config = ConfigDict(extra="forbid")

    piezometer_id: str
    label: str
    x_m: float
    y_m: float
    observation_depth_m: float
    reference_elevation_m: float
    aquifer_layer_id: str = "aq_primary"
    screen_top_depth_m: float | None = None
    screen_bottom_depth_m: float | None = None
    sampling_interval_days: float


class ObservableSimulationContext(BaseModel):
    """Sanitized public & operational context passed to Layer C/D (ZERO hidden schedules or faults)."""

    model_config = ConfigDict(extra="forbid")

    aquifer: AquiferConfig
    grid: GridConfig
    timestep_days: float = Field(..., gt=0.0)
    duration_days: float = Field(..., gt=0.0)
    monitored_wells: list[ObservableWellView]
    piezometers: list[ObservablePiezometerView]
    baseline_mode: BaselineMode = "configured_initial_head"
    measured_baseline_window_days: float = Field(default=0.1, gt=0.0)
