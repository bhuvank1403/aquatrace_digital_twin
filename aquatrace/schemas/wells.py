"""Pydantic v2 schemas for wells, pumping schedules, piezometers, and virtual sensors."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PumpingStepEvent(BaseModel):
    """Single chronological pumping-rate change event (rate held constant from time_days onward)."""

    model_config = ConfigDict(extra="forbid")

    time_days: float = Field(..., ge=0.0)
    rate_m3_per_day: float = Field(..., ge=0.0)

    @model_validator(mode="after")
    def _check_finite(self) -> PumpingStepEvent:
        if not math.isfinite(self.time_days) or not math.isfinite(self.rate_m3_per_day):
            raise ValueError("PumpingStepEvent fields must be finite.")
        return self


class VirtualSensorConfig(BaseModel):
    """Fault, noise, sampling interval, and precision settings for a virtual sensor channel."""

    model_config = ConfigDict(extra="forbid")

    noise_std: float = Field(default=0.0, ge=0.0)
    bias: float = Field(default=0.0)
    drift_per_day: float = Field(default=0.0)
    drift_start_days: float = Field(default=0.0, ge=0.0)
    spike_times_days: list[float] = Field(default_factory=list)
    spike_magnitude: float = Field(default=0.0)
    frozen_start_days: float | None = Field(default=None, ge=0.0)
    frozen_end_days: float | None = Field(default=None, ge=0.0)
    dropout_start_days: float | None = Field(default=None, ge=0.0)
    dropout_end_days: float | None = Field(default=None, ge=0.0)
    sampling_interval_days: float | None = Field(default=None, gt=0.0)
    precision_decimals: int | None = Field(default=4, ge=0, le=10)
    zero_cutoff: float = Field(
        default=0.0,
        ge=0.0,
        description="Optional low-flow cutoff magnitude below which noisy readings clamp to 0.0.",
    )

    @model_validator(mode="after")
    def _check_intervals(self) -> VirtualSensorConfig:
        if self.frozen_start_days is not None and self.frozen_end_days is not None:
            if self.frozen_end_days < self.frozen_start_days:
                raise ValueError("frozen_end_days must be >= frozen_start_days.")
        if self.dropout_start_days is not None and self.dropout_end_days is not None:
            if self.dropout_end_days < self.dropout_start_days:
                raise ValueError("dropout_end_days must be >= dropout_start_days.")
        for t in self.spike_times_days:
            if not math.isfinite(t) or t < 0.0:
                raise ValueError("spike_times_days must contain finite values >= 0.")
        for attr in ("noise_std", "bias", "drift_per_day", "drift_start_days", "spike_magnitude", "zero_cutoff"):
            if not math.isfinite(getattr(self, attr)):
                raise ValueError(f"{attr} must be finite.")
        return self


class WellConfig(BaseModel):
    """Pumping borewell definition (monitored registered well OR hidden unmonitored source)."""

    model_config = ConfigDict(extra="forbid")

    well_id: str = Field(..., min_length=1)
    label: str = Field(..., min_length=1)
    role: Literal["registered", "unmonitored"] = "registered"
    monitored: bool = True
    x_m: float
    y_m: float
    effective_radius_m: float = Field(default=0.15, gt=0.0)
    reference_elevation_m: float = 50.0
    aquifer_layer_id: str | None = Field(
        default=None,
        min_length=1,
        description="Assigned solved confined aquifer layer ID (None resolves to aquifer.default_aquifer_id).",
    )
    screen_top_depth_m: float | None = Field(default=None, ge=0.0)
    screen_bottom_depth_m: float | None = Field(default=None, gt=0.0)
    water_level_monitored: bool = Field(
        default=True,
        description="Whether this pumping borewell independently monitors groundwater head (False -> NOT_APPLICABLE).",
    )
    schedule: list[PumpingStepEvent] = Field(default_factory=list)
    water_level_sensor: VirtualSensorConfig = Field(
        default_factory=lambda: VirtualSensorConfig(noise_std=0.005, precision_decimals=3)
    )
    flow_sensor: VirtualSensorConfig = Field(
        default_factory=lambda: VirtualSensorConfig(noise_std=0.5, precision_decimals=2, zero_cutoff=1.0)
    )
    current_sensor: VirtualSensorConfig = Field(
        default_factory=lambda: VirtualSensorConfig(noise_std=0.1, precision_decimals=2)
    )
    voltage_sensor: VirtualSensorConfig = Field(
        default_factory=lambda: VirtualSensorConfig(noise_std=0.5, precision_decimals=1)
    )

    @model_validator(mode="after")
    def _validate_well(self) -> WellConfig:
        if not (math.isfinite(self.x_m) and math.isfinite(self.y_m) and math.isfinite(self.reference_elevation_m)):
            raise ValueError("Well coordinates and reference_elevation_m must be finite.")
        if (self.screen_top_depth_m is None) != (self.screen_bottom_depth_m is None):
            raise ValueError(f"Well '{self.well_id}' must specify both screen_top_depth_m and screen_bottom_depth_m.")
        if self.screen_top_depth_m is not None and self.screen_bottom_depth_m is not None:
            if not (math.isfinite(self.screen_top_depth_m) and math.isfinite(self.screen_bottom_depth_m)):
                raise ValueError(f"Well '{self.well_id}' screen depths must be finite.")
            if self.screen_bottom_depth_m <= self.screen_top_depth_m:
                raise ValueError(f"Well '{self.well_id}' screen_bottom_depth_m must exceed screen_top_depth_m.")
        prev_t = -math.inf
        for ev in self.schedule:
            if ev.time_days < prev_t:
                raise ValueError(f"Well '{self.well_id}' schedule events must be chronologically sorted.")
            prev_t = ev.time_days
        return self


class PiezometerConfig(BaseModel):
    """Non-pumping hydraulic head observation piezometer."""

    model_config = ConfigDict(extra="forbid")

    piezometer_id: str = Field(..., min_length=1)
    label: str = Field(..., min_length=1)
    x_m: float
    y_m: float
    observation_depth_m: float = Field(default=35.0, ge=0.0)
    reference_elevation_m: float = 50.0
    aquifer_layer_id: str | None = Field(
        default=None,
        min_length=1,
        description="Assigned solved confined aquifer layer ID (None resolves to aquifer.default_aquifer_id).",
    )
    screen_top_depth_m: float | None = Field(default=None, ge=0.0)
    screen_bottom_depth_m: float | None = Field(default=None, gt=0.0)
    sampling_interval_days: float | None = Field(default=None, gt=0.0)
    faults: VirtualSensorConfig = Field(
        default_factory=lambda: VirtualSensorConfig(noise_std=0.005, precision_decimals=3)
    )

    @model_validator(mode="after")
    def _check_finite(self) -> PiezometerConfig:
        if not all(
            math.isfinite(v)
            for v in (self.x_m, self.y_m, self.observation_depth_m, self.reference_elevation_m)
        ):
            raise ValueError("Piezometer spatial fields must be finite.")
        if (self.screen_top_depth_m is None) != (self.screen_bottom_depth_m is None):
            raise ValueError(
                f"Piezometer '{self.piezometer_id}' must specify both screen_top_depth_m and screen_bottom_depth_m."
            )
        if self.screen_top_depth_m is not None and self.screen_bottom_depth_m is not None:
            if not (math.isfinite(self.screen_top_depth_m) and math.isfinite(self.screen_bottom_depth_m)):
                raise ValueError(f"Piezometer '{self.piezometer_id}' screen depths must be finite.")
            if self.screen_bottom_depth_m <= self.screen_top_depth_m:
                raise ValueError(
                    f"Piezometer '{self.piezometer_id}' screen_bottom_depth_m must exceed screen_top_depth_m."
                )
            if not (self.screen_top_depth_m - 1e-9 <= self.observation_depth_m <= self.screen_bottom_depth_m + 1e-9):
                raise ValueError(
                    f"Piezometer '{self.piezometer_id}' observation_depth_m ({self.observation_depth_m}) "
                    f"must lie within screen interval [{self.screen_top_depth_m}, {self.screen_bottom_depth_m}]."
                )
        return self
