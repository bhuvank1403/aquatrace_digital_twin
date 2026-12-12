"""Causal Layer C feature engineering exports."""

from aquatrace.features.pipeline import CausalFeaturePipeline
from aquatrace.features.rolling import (
    CausalDetrendedNoiseEstimator,
    CausalTimeWindowBuffer,
    irregular_midpoint_acceleration,
    time_aware_rate,
)

__all__ = [
    "CausalDetrendedNoiseEstimator",
    "CausalFeaturePipeline",
    "CausalTimeWindowBuffer",
    "irregular_midpoint_acceleration",
    "time_aware_rate",
]
