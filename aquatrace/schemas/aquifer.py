"""Pydantic v2 contracts for confined aquifer properties, grid bounds, and background trends."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class GeologicalStratumSpec(BaseModel):
    """Illustrative non-aquifer geological unit (confining aquitard, overburden, or bedrock).

    Explicitly NOT a hydraulically solved aquifer; used solely for stratigraphic context.
    """

    model_config = ConfigDict(extra="forbid")

    stratum_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    top_depth_m: float = Field(..., ge=0.0)
    bottom_depth_m: float = Field(..., gt=0.0)
    material_label: str = Field(
        default="Illustrative Geological Stratum (Not Hydraulically Solved)",
        min_length=1,
    )
    is_hydraulically_solved: Literal[False] = False

    @model_validator(mode="after")
    def _validate_depths(self) -> GeologicalStratumSpec:
        if not (math.isfinite(self.top_depth_m) and math.isfinite(self.bottom_depth_m)):
            raise ValueError("GeologicalStratumSpec depths must be finite.")
        if self.bottom_depth_m <= self.top_depth_m:
            raise ValueError("bottom_depth_m must be strictly greater than top_depth_m.")
        return self


class AquiferLayerSpec(BaseModel):
    """Hydraulically solved confined aquifer layer modeled by independent Theis superposition."""

    model_config = ConfigDict(extra="forbid")

    aquifer_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    top_depth_m: float = Field(..., ge=0.0)
    bottom_depth_m: float = Field(..., gt=0.0)
    transmissivity_m2_per_day: float = Field(..., gt=0.0)
    storativity: float = Field(..., gt=0.0, lt=1.0)
    initial_head_m: float = Field(...)
    effective_porosity: float | None = Field(default=None, gt=0.0, le=1.0)
    is_hydraulically_solved: Literal[True] = True

    @property
    def thickness_m(self) -> float:
        return float(self.bottom_depth_m - self.top_depth_m)

    @model_validator(mode="after")
    def _validate_layer(self) -> AquiferLayerSpec:
        for attr in ("top_depth_m", "bottom_depth_m", "transmissivity_m2_per_day", "storativity", "initial_head_m"):
            if not math.isfinite(getattr(self, attr)):
                raise ValueError(f"AquiferLayerSpec.{attr} must be finite.")
        if self.bottom_depth_m <= self.top_depth_m:
            raise ValueError("AquiferLayerSpec bottom_depth_m must be strictly greater than top_depth_m.")
        if self.effective_porosity is not None and not math.isfinite(self.effective_porosity):
            raise ValueError("AquiferLayerSpec.effective_porosity must be finite when provided.")
        return self


class AquiferConfig(BaseModel):
    """Idealized homogeneous, isotropic, laterally infinite confined aquifer system (max 2 solved aquifers)."""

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
    ground_surface_elevation_m: float = Field(
        default=50.0,
        description="Reference land-surface datum elevation (metres above datum).",
    )
    default_aquifer_id: str = Field(
        default="aq_primary",
        min_length=1,
        description="Default solved aquifer ID used when entities omit aquifer_layer_id.",
    )
    solved_aquifers: list[AquiferLayerSpec] = Field(
        default_factory=list,
        max_length=2,
        description="Up to two hydraulically independent confined aquifers (non-leaky).",
    )
    geological_strata: list[GeologicalStratumSpec] = Field(
        default_factory=list,
        description="Illustrative confining/bedrock strata ONLY (never solved hydraulically).",
    )

    @model_validator(mode="after")
    def _check_finite(self) -> AquiferConfig:
        for name in (
            "transmissivity_m2_per_day",
            "storativity",
            "initial_head_m",
            "thickness_m",
            "ground_surface_elevation_m",
        ):
            if not math.isfinite(getattr(self, name)):
                raise ValueError(f"{name} must be finite.")
        if self.effective_porosity is not None and not math.isfinite(self.effective_porosity):
            raise ValueError("effective_porosity must be finite when provided.")

        if len(self.solved_aquifers) > 2:
            raise ValueError("A maximum of 2 hydraulically solved confined aquifers is supported.")

        if self.solved_aquifers:
            aq_ids = [a.aquifer_id for a in self.solved_aquifers]
            if len(aq_ids) != len(set(aq_ids)):
                raise ValueError("solved_aquifers aquifer_id values must be unique.")
            if self.default_aquifer_id not in aq_ids:
                raise ValueError(
                    f"default_aquifer_id '{self.default_aquifer_id}' must reference a solved aquifer in {aq_ids}."
                )
            sorted_aq = sorted(self.solved_aquifers, key=lambda a: a.top_depth_m)
            for i in range(len(sorted_aq) - 1):
                if sorted_aq[i].bottom_depth_m > sorted_aq[i + 1].top_depth_m + 1e-9:
                    raise ValueError(
                        f"Solved aquifers '{sorted_aq[i].aquifer_id}' and '{sorted_aq[i + 1].aquifer_id}' overlap in depth."
                    )

        if self.geological_strata:
            st_ids = [s.stratum_id for s in self.geological_strata]
            if len(st_ids) != len(set(st_ids)):
                raise ValueError("geological_strata stratum_id values must be unique.")
            for st in self.geological_strata:
                for aq in self.solved_aquifers:
                    if min(st.bottom_depth_m, aq.bottom_depth_m) > max(st.top_depth_m, aq.top_depth_m) + 1e-9:
                        raise ValueError(
                            f"Geological stratum '{st.stratum_id}' overlaps solved aquifer '{aq.aquifer_id}'."
                        )
        return self

    def get_solved_aquifers(self) -> list[AquiferLayerSpec]:
        """Return configured solved aquifers or synthesize single legacy aquifer view."""
        if self.solved_aquifers:
            return list(self.solved_aquifers)
        return [
            AquiferLayerSpec(
                aquifer_id=self.default_aquifer_id,
                name="Primary Confined Aquifer",
                top_depth_m=0.0,
                bottom_depth_m=float(self.thickness_m),
                transmissivity_m2_per_day=float(self.transmissivity_m2_per_day),
                storativity=float(self.storativity),
                initial_head_m=float(self.initial_head_m),
                effective_porosity=self.effective_porosity,
            )
        ]

    def get_aquifer_spec(self, aquifer_id: str | None = None) -> AquiferLayerSpec:
        target = aquifer_id or self.default_aquifer_id
        for aq in self.get_solved_aquifers():
            if aq.aquifer_id == target:
                return aq
        raise KeyError(f"Unknown solved aquifer_id: {target!r}")

    def as_aquifer_config_for_layer(self, aquifer_id: str | None = None) -> AquiferConfig:
        """Return single-layer AquiferConfig view compatible with Phase 1 hydraulics kernels."""
        spec = self.get_aquifer_spec(aquifer_id)
        return AquiferConfig(
            transmissivity_m2_per_day=spec.transmissivity_m2_per_day,
            storativity=spec.storativity,
            initial_head_m=spec.initial_head_m,
            thickness_m=spec.thickness_m,
            effective_porosity=spec.effective_porosity,
            ground_surface_elevation_m=self.ground_surface_elevation_m,
            default_aquifer_id=spec.aquifer_id,
        )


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
