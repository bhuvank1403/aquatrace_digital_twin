"""Pydantic v2 contracts for confined aquifer properties, grid bounds, and background trends."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AquiferConfig(BaseModel):
    """Idealized homogeneous, isotropic, laterally infinite confined aquifer parameters."""

    model_config = ConfigDict(extra="forbid")

    transmissivity_m2_per_day: float = Field(
        default=120.0,
        gt=0.0,
        description="Aquifer transmissivity T in m^2/day.",
    )
    storativity: float = Field(
        default=2.0e-4,
        gt=0.0,
        lt=1.0,
        description="Dimensionless confined storativity S in (0, 1).",
    )
    initial_head_m: float = Field(
        default=45.0,
        description="Configured initial static potentiometric head H0 in metres.",
    )
    thickness_m: float = Field(
        default=25.0,
        gt=0.0,
        description="Saturated confined aquifer thickness b in metres (used for K = T/b).",
    )
    effective_porosity: float | None = Field(
        default=None,
        gt=0.0,
        le=1.0,
        description=(
            "Optional dimensionless effective porosity n_e for optional pore-velocity display "
            "(explicitly distinct from Darcy specific discharge)."
        ),
    )

    @model_validator(mode="after")
    def _check_finite(self) -> AquiferConfig:
        for name in ("transmissivity_m2_per_day", "storativity", "initial_head_m", "thickness_m"):
            if not math.isfinite(getattr(self, name)):
                raise ValueError(f"{name} must be finite.")
        if self.effective_porosity is not None and not math.isfinite(self.effective_porosity):
            raise ValueError("effective_porosity must be finite when provided.")
        return self


class GridConfig(BaseModel):
    """Finite 2D visualization grid bounds over the infinite analytical aquifer."""

    model_config = ConfigDict(extra="forbid")

    x_min_m: float = -100.0
    x_max_m: float = 100.0
    y_min_m: float = -100.0
    y_max_m: float = 100.0
    nx: int = Field(default=41, ge=5, le=101)
    ny: int = Field(default=41, ge=5, le=101)

    @model_validator(mode="after")
    def _check_bounds(self) -> GridConfig:
        vals = (self.x_min_m, self.x_max_m, self.y_min_m, self.y_max_m)
        if not all(math.isfinite(v) for v in vals):
            raise ValueError("Grid coordinate bounds must be finite.")
        if self.x_min_m >= self.x_max_m:
            raise ValueError("x_min_m must be strictly less than x_max_m.")
        if self.y_min_m >= self.y_max_m:
            raise ValueError("y_min_m must be strictly less than y_max_m.")
        return self


class PrescribedBackgroundTrend(BaseModel):
    """Prescribed non-pumping external head offset (NOT physically solved distributed recharge)."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["none", "linear", "sinusoidal"] = "none"
    linear_rate_m_per_day: float = 0.0
    amplitude_m: float = Field(default=0.0, ge=0.0)
    period_days: float = Field(default=1.0, gt=0.0)

    @model_validator(mode="after")
    def _check_finite(self) -> PrescribedBackgroundTrend:
        for name in ("linear_rate_m_per_day", "amplitude_m", "period_days"):
            if not math.isfinite(getattr(self, name)):
                raise ValueError(f"{name} must be finite.")
        return self
