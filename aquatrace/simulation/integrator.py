"""Volume integration: exact schedule integration (Layer A) and gap-aware registered flow (Layer B)."""

from __future__ import annotations

import math
from typing import Literal, Sequence

from aquatrace.hydraulics.superposition import collapse_pumping_schedule
from aquatrace.schemas.telemetry import ChannelStatus
from aquatrace.schemas.wells import PumpingStepEvent


def integrate_schedule_volume(
    schedule: Sequence[PumpingStepEvent],
    t_start_days: float,
    t_end_days: float,
) -> float:
    """Exact analytical integral of piecewise-constant pumping rate Q(t) over [t_start, t_end] in m^3."""
    if t_end_days <= t_start_days:
        return 0.0
    collapsed = collapse_pumping_schedule(schedule)
    if not collapsed:
        return 0.0

    intervals: list[tuple[float, float, float]] = []
    for idx, (ev_t, rate) in enumerate(collapsed):
        next_t = collapsed[idx + 1][0] if idx + 1 < len(collapsed) else math.inf
        intervals.append((ev_t, next_t, rate))

    total_vol = 0.0
    for a, b, rate in intervals:
        lo = max(float(t_start_days), a)
        hi = min(float(t_end_days), b)
        if hi > lo and rate > 0.0:
            total_vol += (hi - lo) * rate
    return float(total_vol)


class RegisteredFlowIntegrator:
    """Causal trapezoidal integrator for observable registered flow telemetry (Layer B).

    Invariants:
    - Never uses Layer A hidden pumping schedules.
    - Never converts MISSING flow to 0.0 m^3/day.
    - Rejects duplicate/out-of-order timestamps safely without double counting.
    - Never bridges gaps exceeding `max_gap_days`, tracking exact time coverage ratio.
    """

    def __init__(self, nominal_sampling_interval_days: float, max_gap_days: float | None = None) -> None:
        if nominal_sampling_interval_days <= 0.0 or not math.isfinite(nominal_sampling_interval_days):
            raise ValueError("nominal_sampling_interval_days must be finite and > 0.")
        self.nominal_sampling_interval_days = float(nominal_sampling_interval_days)
        self.max_gap_days = (
            float(max_gap_days) if max_gap_days is not None else 2.25 * self.nominal_sampling_interval_days
        )
        self.reset()

    def reset(self) -> None:
        self._cumulative_volume_m3: float = 0.0
        self._covered_time_days: float = 0.0
        self._last_timestamp_days: float | None = None
        self._last_valid_time: float | None = None
        self._last_valid_rate: float | None = None
        self._has_valid_sample: bool = False
        self._any_unbridged_gap: bool = False
        self._any_missing: bool = False

    def update(
        self,
        timestamp_days: float,
        flow_status: ChannelStatus,
        flow_rate_m3_per_day: float | None,
    ) -> tuple[float | None, Literal["complete", "partial", "unavailable"], float | None]:
        t = float(timestamp_days)
        if self._last_timestamp_days is not None and t <= self._last_timestamp_days + 1e-12:
            # Duplicate / out-of-order frame ignored safely without re-integrating
            return self.status_snapshot(self._last_timestamp_days)

        self._last_timestamp_days = t

        if flow_status == ChannelStatus.VALID and flow_rate_m3_per_day is not None:
            rate = float(flow_rate_m3_per_day)
            if not self._has_valid_sample:
                self._has_valid_sample = True
                if t > 1e-12:
                    # Flow history before first valid sample is unobservable
                    self._any_missing = True
                self._last_valid_time = t
                self._last_valid_rate = rate
                return self.status_snapshot(t)

            assert self._last_valid_time is not None and self._last_valid_rate is not None
            dt = t - self._last_valid_time
            if dt <= self.max_gap_days + 1e-12:
                self._cumulative_volume_m3 += 0.5 * (self._last_valid_rate + rate) * dt
                self._covered_time_days += dt
            else:
                self._any_unbridged_gap = True
                self._any_missing = True

            self._last_valid_time = t
            self._last_valid_rate = rate
            return self.status_snapshot(t)

        if flow_status == ChannelStatus.MISSING:
            self._any_missing = True
            if self._last_valid_time is not None and (t - self._last_valid_time) > self.max_gap_days + 1e-12:
                self._any_unbridged_gap = True
            return self.status_snapshot(t)

        # NOT_SAMPLED / NOT_APPLICABLE: check gap elongation relative to last valid observation
        if self._last_valid_time is not None and (t - self._last_valid_time) > self.max_gap_days + 1e-12:
            self._any_unbridged_gap = True
        return self.status_snapshot(t)

    def status_snapshot(
        self, timestamp_days: float
    ) -> tuple[float | None, Literal["complete", "partial", "unavailable"], float | None]:
        if not self._has_valid_sample:
            return None, "unavailable", 0.0 if timestamp_days > 0.0 else None

        if timestamp_days <= 1e-12:
            return round(self._cumulative_volume_m3, 6), "complete", 1.0

        # Active span accounted up to last valid observation (or current time if missing ongoing)
        ratio = min(1.0, max(0.0, self._covered_time_days / float(timestamp_days)))
        if self._any_unbridged_gap or self._any_missing:
            cov: Literal["complete", "partial", "unavailable"] = "partial"
        elif self._last_valid_time is not None and (timestamp_days - self._last_valid_time) > self.nominal_sampling_interval_days + 1e-12:
            cov = "partial"
        else:
            cov = "complete"
            ratio = 1.0 if not self._any_missing else ratio
        return round(self._cumulative_volume_m3, 6), cov, round(ratio, 6)
