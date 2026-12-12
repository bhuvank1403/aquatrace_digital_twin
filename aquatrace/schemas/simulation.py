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
