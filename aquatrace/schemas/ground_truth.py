"""Pydantic v2 contracts for Layer A (Privileged Hidden Simulation Ground Truth).

NEVER permitted inside Layer C (features) or Layer D (detection / ML / recovery) or Operational UI.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class HydraulicFieldSnapshot(BaseModel):
    """Layer A full 2D spatial field driven by ALL true wells (including unmonitored wells)."""

    model_config = ConfigDict(extra="forbid")

    timestamp_days: float = Field(..., ge=0.0)
    step_index: int = Field(..., ge=0)
    aquifer_id: str = "aq_primary"
    is_ground_truth: bool = True
    x_coords_m: list[float]
    y_coords_m: list[float]
    head_m: list[list[float]]
    total_drawdown_m: list[list[float]]
    per_well_drawdown_m: dict[str, list[list[float]]]
    grad_head_x: list[list[float]]
    grad_head_y: list[list[float]]
    darcy_flux_x_m_per_day: list[list[float]]
    darcy_flux_y_m_per_day: list[list[float]]
    pore_velocity_x_m_per_day: list[list[float]] | None = None
    pore_velocity_y_m_per_day: list[list[float]] | None = None
    background_head_offset_m: float = 0.0


class GroundTruthSnapshot(BaseModel):
    """Layer A exact physical truth at simulation timestamp t (restricted to truth view & Layer E)."""

    model_config = ConfigDict(extra="forbid")

    timestamp_days: float = Field(..., ge=0.0)
    step_index: int = Field(..., ge=0)
    actual_well_rates_m3_per_day: dict[str, float]
    actual_cumulative_volumes_m3: dict[str, float]
    hidden_well_ids: list[str] = Field(default_factory=list)
    hidden_extraction_active_any: bool = False
    true_heads_m: dict[str, float]
    true_drawdowns_m: dict[str, float]
    true_per_well_drawdown_m: dict[str, dict[str, float]]
    background_head_offset_m: float = 0.0
    true_sensor_faults_active: dict[str, list[str]] = Field(default_factory=dict)
