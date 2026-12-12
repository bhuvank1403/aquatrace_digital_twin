"""Pydantic v2 contracts for Layer B (Observable Telemetry) and Layer C (Causal Features)."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ChannelStatus(str, Enum):
    VALID = "VALID"
    MISSING = "MISSING"
    NOT_SAMPLED = "NOT_SAMPLED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class SensorQualityFlag(str, Enum):
    VALID = "VALID"
    NOISY = "NOISY"
    MISSING = "MISSING"
    PARTIAL = "PARTIAL"
    CONSTANT_STREAK = "CONSTANT_STREAK"
    FLOW_ELECTRICAL_CONFLICT = "FLOW_ELECTRICAL_CONFLICT"


class ChannelValidity(BaseModel):
    """Independent per-channel availability status (missing flow never invalidates head)."""

    model_config = ConfigDict(extra="forbid")

    water_level: ChannelStatus
    flow: ChannelStatus = ChannelStatus.NOT_APPLICABLE
    current: ChannelStatus = ChannelStatus.NOT_APPLICABLE
    voltage: ChannelStatus = ChannelStatus.NOT_APPLICABLE


class SyntheticElectricalTelemetry(BaseModel):
    """Synthetic pump electrical readings (explicitly NOT physically validated)."""

    model_config = ConfigDict(extra="forbid")

    is_synthetic: bool = True
    pump_current_a: float | None = Field(default=None, ge=0.0)
    pump_voltage_v: float | None = Field(default=None, ge=0.0)
    pump_power_kw: float | None = Field(default=None, ge=0.0)


class ObservableMeasurement(BaseModel):
    """Single observation point measurement visible to Layer C/D (missing stays None, never 0)."""

    model_config = ConfigDict(extra="forbid")

    timestamp_days: float = Field(..., ge=0.0)
    point_id: str
    point_kind: Literal["monitored_well", "piezometer"]
    measured_head_m: float | None = None
    measured_depth_to_water_m: float | None = None
    registered_pumping_rate_m3_per_day: float | None = Field(default=None, ge=0.0)
    registered_cumulative_volume_m3: float | None = Field(default=None, ge=0.0)
    registered_volume_coverage: Literal["complete", "partial", "unavailable"] | None = None
    registered_volume_coverage_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    pump_status_observable: Literal["FLOW_ACTIVE", "FLOW_ZERO", "UNKNOWN"] | None = None
    channel_validity: ChannelValidity
    quality_flags: list[SensorQualityFlag] = Field(default_factory=lambda: [SensorQualityFlag.VALID])
    electrical_telemetry: SyntheticElectricalTelemetry | None = None


class TelemetryFrame(BaseModel):
    """Observable telemetry snapshot across all monitored points at simulation time t."""

    model_config = ConfigDict(extra="forbid")

    timestamp_days: float = Field(..., ge=0.0)
    step_index: int = Field(..., ge=0)
    measurements: dict[str, ObservableMeasurement]


class FeatureCoverageMetadata(BaseModel):
    """Channel availability and warm-up metadata carried with every causal feature record."""

    model_config = ConfigDict(extra="forbid")

    water_level_status: ChannelStatus
    flow_status: ChannelStatus = ChannelStatus.NOT_APPLICABLE
    current_status: ChannelStatus = ChannelStatus.NOT_APPLICABLE
    voltage_status: ChannelStatus = ChannelStatus.NOT_APPLICABLE
    registered_volume_coverage: Literal["complete", "partial", "unavailable"] | None = None
    registered_volume_coverage_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    sampling_interval_days: float | None = Field(default=None, ge=0.0)
    measurement_freshness_days: float | None = Field(default=None, ge=0.0)
    missing_wl_duration_days: float = Field(default=0.0, ge=0.0)
    warmup_complete: bool = False
    window_sample_count: int = Field(default=0, ge=0)


class CausalFeatureSet(BaseModel):
    """Strictly causal (<= t) derived feature dictionary for one observation point at timestamp t."""

    model_config = ConfigDict(extra="forbid")

    timestamp_days: float = Field(..., ge=0.0)
    step_index: int = Field(..., ge=0)
    point_id: str
    point_kind: Literal["monitored_well", "piezometer"]
    baseline_mode: Literal["configured_initial_head", "measured_pre_pumping"]
    baseline_head_m: float | None = None
    baseline_available: bool = False
    features: dict[str, float | None] = Field(default_factory=dict)
    feature_validity: dict[str, bool] = Field(default_factory=dict)
    provenance: dict[str, list[str]] = Field(default_factory=dict)
    coverage_metadata: FeatureCoverageMetadata
    notes: list[str] = Field(default_factory=list)
