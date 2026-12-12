"""Deterministic virtual sensor base engine with Layer A fault isolation."""

from __future__ import annotations

import hashlib
import math

import numpy as np

from aquatrace.schemas.telemetry import ChannelStatus
from aquatrace.schemas.wells import VirtualSensorConfig


def derive_sensor_seed(base_seed: int, *tags: str) -> int:
    """Derive a cross-run deterministic 32-bit unsigned seed independent of execution order."""
    payload = "|".join([str(base_seed), *tags]).encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    return int.from_bytes(digest[:8], byteorder="big", signed=False) & 0xFFFFFFFF


class VirtualSensorChannel:
    """Single deterministic sensor simulator.

    Important isolation rule:
    `active_faults` returned by `sample()` is privileged Layer A ground-truth metadata
    and must NEVER enter Layer B `ObservableMeasurement` or `SensorQualityFlag`.
    """

    def __init__(
        self,
        config: VirtualSensorConfig,
        base_seed: int,
        sensor_tag: str,
        timestep_days: float,
        default_sampling_interval_days: float | None = None,
        non_negative: bool = False,
    ) -> None:
        self.config = config.model_copy(deep=True)
        self.base_seed = int(base_seed)
        self.sensor_tag = str(sensor_tag)
        self.timestep_days = float(timestep_days)
        self.sampling_interval_days = float(
            config.sampling_interval_days
            if config.sampling_interval_days is not None
            else (default_sampling_interval_days if default_sampling_interval_days is not None else timestep_days)
        )
        self.non_negative = bool(non_negative)
        self.reset()

    def reset(self) -> None:
        self._rng = np.random.default_rng(derive_sensor_seed(self.base_seed, self.sensor_tag))
        self._frozen_value: float | None = None
        self._last_valid_value: float | None = None
        self._last_sampled_step: int | None = None

    def _is_sample_tick(self, time_days: float) -> bool:
        if self.sampling_interval_days <= self.timestep_days + 1e-12:
            return True
        ratio = time_days / self.sampling_interval_days
        nearest = round(ratio)
        return abs(time_days - nearest * self.sampling_interval_days) <= (0.5 * self.timestep_days + 1e-12)

    def _is_in_window(self, t: float, start: float | None, end: float | None) -> bool:
        if start is None:
            return False
        if t < start - 1e-12:
            return False
        if end is None:
            return True
        return t <= end + 1e-12

    def sample(self, time_days: float, true_value: float) -> tuple[float | None, ChannelStatus, list[str]]:
        """Sample virtual channel at `time_days`, returning `(observed_value, status, layer_a_faults)`."""
        t = float(time_days)
        # Advance deterministic noise draw uniformly per step for replay consistency
        noise = float(self._rng.normal(0.0, self.config.noise_std)) if self.config.noise_std > 0.0 else 0.0

        if not self._is_sample_tick(t):
            return None, ChannelStatus.NOT_SAMPLED, []

        active_faults: list[str] = []

        if self._is_in_window(t, self.config.dropout_start_days, self.config.dropout_end_days):
            active_faults.append("dropout")
            return None, ChannelStatus.MISSING, active_faults

        val = float(true_value) + float(self.config.bias)
        if abs(self.config.bias) > 1e-12:
            active_faults.append("bias")

        if self.config.drift_per_day != 0.0 and t >= self.config.drift_start_days - 1e-12:
            drift_elapsed = max(0.0, t - self.config.drift_start_days)
            val += self.config.drift_per_day * drift_elapsed
            if drift_elapsed > 0.0:
                active_faults.append("drift")

        if self.config.noise_std > 0.0:
            val += noise
            active_faults.append("noise")

        if self.config.spike_magnitude != 0.0 and self.config.spike_times_days:
            tol = 0.5 * self.timestep_days + 1e-12
            if any(abs(t - st) <= tol for st in self.config.spike_times_days):
                val += self.config.spike_magnitude
                active_faults.append("spike")

        if self.non_negative:
            val = max(0.0, val)
            if self.config.zero_cutoff > 0.0 and val < self.config.zero_cutoff and float(true_value) == 0.0:
                val = 0.0

        if self.config.precision_decimals is not None:
            val = round(val, self.config.precision_decimals)

        if self._is_in_window(t, self.config.frozen_start_days, self.config.frozen_end_days):
            active_faults.append("frozen")
            if self._frozen_value is None:
                self._frozen_value = self._last_valid_value if self._last_valid_value is not None else val
            return self._frozen_value, ChannelStatus.VALID, active_faults

        self._frozen_value = None
        if not math.isfinite(val):
            return None, ChannelStatus.MISSING, [*active_faults, "non_finite"]

        self._last_valid_value = val
        return val, ChannelStatus.VALID, active_faults
