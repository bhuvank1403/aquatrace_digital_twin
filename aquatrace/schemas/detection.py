"""Pydantic v2 contracts for Layer D (Expected Response, Uncertainty, Fingerprints, ML, Detection) & Layer E."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ExpectedResponseStatus(str, Enum):
    VALID = "VALID"
    PARTIAL_EVIDENCE = "PARTIAL_EVIDENCE"
    UNAVAILABLE_MISSING_HEAD = "UNAVAILABLE_MISSING_HEAD"
    UNAVAILABLE_MISSING_FLOW = "UNAVAILABLE_MISSING_FLOW"
    UNAVAILABLE_FLOW_GAP = "UNAVAILABLE_FLOW_GAP"
    UNAVAILABLE_BASELINE = "UNAVAILABLE_BASELINE"
    IGNORED_DUPLICATE_OR_OUT_OF_ORDER = "IGNORED_DUPLICATE_OR_OUT_OF_ORDER"


class ExpectedResponseUncertaintyConfig(BaseModel):
    """Configurable synthetic 1-sigma priors for first-order sensitivity propagation."""

    model_config = ConfigDict(extra="forbid")

    transmissivity_rel_std: float = Field(default=0.10, ge=0.0, le=1.0)
    storativity_rel_std: float = Field(default=0.15, ge=0.0, le=1.0)
    flow_rel_std: float = Field(default=0.02, ge=0.0, le=1.0)
    flow_abs_std_m3_per_day: float = Field(default=0.5, ge=0.0, le=1000.0)
    baseline_head_std_m: float = Field(default=0.02, ge=0.0, le=10.0)
    piezometer_noise_floor_std_m: float = Field(default=0.005, ge=0.0, le=5.0)
    structural_model_rel_std: float = Field(default=0.03, ge=0.0, le=1.0)
    structural_model_floor_m: float = Field(default=0.005, ge=0.0, le=5.0)
    partial_flow_base_std_m: float = Field(default=0.02, ge=0.0, le=5.0)
    partial_flow_rel_penalty: float = Field(default=0.15, ge=0.0, le=2.0)
    flow_electrical_conflict_std_m: float = Field(default=0.15, ge=0.0, le=10.0)
    frozen_sensor_penalty_std_m: float = Field(default=0.10, ge=0.0, le=10.0)
    stale_measurement_penalty_std_m: float = Field(default=0.05, ge=0.0, le=10.0)


class UncertaintyBreakdown(BaseModel):
    """Per-source 1-sigma uncertainty contributions in metres (independent linearised priors)."""

    model_config = ConfigDict(extra="forbid")

    transmissivity_std_m: float | None = Field(default=None, ge=0.0)
    storativity_std_m: float | None = Field(default=None, ge=0.0)
    flow_std_m: float | None = Field(default=None, ge=0.0)
    baseline_head_std_m: float | None = Field(default=None, ge=0.0)
    structural_std_m: float | None = Field(default=None, ge=0.0)
    coverage_and_quality_std_m: float | None = Field(default=None, ge=0.0)
    observed_head_std_m: float | None = Field(default=None, ge=0.0)


class PointExpectedResponseAndResidual(BaseModel):
    """Layer D expected response, canonical residual (R_head = H_expected - H_observed), and uncertainty."""

    model_config = ConfigDict(extra="forbid")

    timestamp_days: float = Field(..., ge=0.0)
    point_id: str
    point_kind: Literal["monitored_well", "piezometer"]
    baseline_mode: Literal["configured_initial_head", "measured_pre_pumping"]
    baseline_head_m: float | None = None
    expected_drawdown_m: float | None = None
    expected_head_m: float | None = None
    per_well_expected_drawdown_m: dict[str, float] = Field(default_factory=dict)
    observed_head_m: float | None = None
    observed_drawdown_m: float | None = None
    head_residual_m: float | None = Field(
        default=None,
        description="Canonical R_head = expected_head_m - observed_head_m (m); positive means head lower than expected.",
    )
    drawdown_residual_m: float | None = Field(
        default=None,
        description="observed_drawdown_m - expected_drawdown_m (identical in sign to head_residual_m).",
    )
    rolling_residual_mean_m: float | None = None
    rolling_residual_std_m: float | None = None
    residual_rate_m_per_day: float | None = None
    expected_head_uncertainty_m: float | None = Field(default=None, ge=0.0)
    observed_head_uncertainty_m: float | None = Field(default=None, ge=0.0)
    residual_uncertainty_m: float | None = Field(default=None, ge=0.0)
    uncertainty_breakdown: UncertaintyBreakdown | None = None
    status: ExpectedResponseStatus
    expected_available: bool = False
    residual_available: bool = False
    uncertainty_available: bool = False
    flow_history_partial: bool = False
    current_missing_flow_duration_days: float = Field(default=0.0, ge=0.0)
    cumulative_missing_flow_duration_days: float = Field(default=0.0, ge=0.0)
    flow_electrical_conflict_detected: bool = False
    observable_frozen_suspected: bool = False
    stale_measurement_detected: bool = False
    provenance: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class HydraulicResidualFrame(BaseModel):
    """Expected response and residuals across all observable points at simulation time t."""

    model_config = ConfigDict(extra="forbid")

    timestamp_days: float = Field(..., ge=0.0)
    step_index: int = Field(..., ge=0)
    points: dict[str, PointExpectedResponseAndResidual] = Field(default_factory=dict)


class DetectionState(str, Enum):
    NORMAL = "NORMAL"
    POSSIBLE_UNEXPLAINED_DRAWDOWN = "POSSIBLE_UNEXPLAINED_DRAWDOWN"
    EQUIPMENT_ANOMALY = "EQUIPMENT_ANOMALY"
    SENSOR_FAULT = "SENSOR_FAULT"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    RECOVERING = "RECOVERING"
    RECOVERY_DEVIATION = "RECOVERY_DEVIATION"


class RecoveryPhase(str, Enum):
    NOT_RECOVERING = "NOT_RECOVERING"
    ACTIVE_RECOVERY = "ACTIVE_RECOVERY"
    RECOVERED = "RECOVERED"
    DISTURBED_RECOVERY = "DISTURBED_RECOVERY"
    UNAVAILABLE = "UNAVAILABLE"


class MethodComparisonScores(BaseModel):
    """Parallel scores from independent detection methodologies (never single-algorithm blind trust)."""

    model_config = ConfigDict(extra="forbid")

    physics_z_score: float | None = None
    physics_exceedance: bool | None = None
    robust_stat_z_score: float | None = None
    robust_stat_flagged: bool | None = None
    isolation_forest_score: float | None = None
    isolation_forest_flagged: bool | None = None
    fingerprint_deviation_score: float | None = None
    model_version: str | None = None


class DetectionEvidence(BaseModel):
    """Explainable observable evidence supporting a detection state (never 'illegal extraction confirmed')."""

    model_config = ConfigDict(extra="forbid")

    summary: str
    deviating_measurements: list[str] = Field(default_factory=list)
    expected_head_m: float | None = None
    observed_head_m: float | None = None
    head_residual_m: float | None = None
    residual_uncertainty_m: float | None = None
    persistence_steps: int = Field(default=0, ge=0)
    persistence_duration_days: float = Field(default=0.0, ge=0.0)
    sensor_quality_summary: str = "VALID"
    method_scores: MethodComparisonScores = Field(default_factory=MethodComparisonScores)
    uncertainty_notes: list[str] = Field(default_factory=list)
    alternative_explanations: list[str] = Field(default_factory=list)


class DetectionOutput(BaseModel):
    """Independent Layer D detection output derived solely from observable Layers B & C."""

    model_config = ConfigDict(extra="forbid")

    timestamp_days: float = Field(..., ge=0.0)
    step_index: int = Field(..., ge=0)
    point_id: str
    state: DetectionState
    recovery_phase: RecoveryPhase = RecoveryPhase.NOT_RECOVERING
    head_residual_m: float | None = None
    residual_uncertainty_m: float | None = None
    persistence_steps: int = Field(default=0, ge=0)
    stale_alert: bool = False
    evidence: DetectionEvidence


class BorewellFingerprint(BaseModel):
    """Episode-derived normal hydraulic response statistics for a registered operating profile."""

    model_config = ConfigDict(extra="forbid")

    well_id: str
    reference_rate_m3_per_day: float
    elapsed_pumping_grid_days: list[float]
    mean_drawdown_m: list[float]
    std_drawdown_m: list[float]
    mean_recovery_fraction: list[float]
    std_recovery_fraction: list[float]
    episode_count: int = Field(..., ge=1)
    assumptions: list[str] = Field(default_factory=list)


class RecoveryAssessment(BaseModel):
    """Observable post-pumping recovery assessment and forward model projection."""

    model_config = ConfigDict(extra="forbid")

    timestamp_days: float = Field(..., ge=0.0)
    point_id: str
    phase: RecoveryPhase
    pre_pumping_baseline_head_m: float | None = None
    drawdown_at_cessation_m: float | None = None
    remaining_drawdown_m: float | None = None
    recovery_rate_m_per_day: float | None = None
    recovery_percentage: float | None = None
    expected_remaining_drawdown_m: float | None = None
    recovery_deviation_m: float | None = None
    time_to_50pct_days: float | None = None
    time_to_80pct_days: float | None = None
    time_to_90pct_days: float | None = None
    forecast_available: bool = False
    forecast_assumptions: list[str] = Field(default_factory=list)
    forecast_times_days: list[float] = Field(default_factory=list)
    forecast_expected_drawdown_m: list[float] = Field(default_factory=list)
    forecast_lower_drawdown_m: list[float] = Field(default_factory=list)
    forecast_upper_drawdown_m: list[float] = Field(default_factory=list)
