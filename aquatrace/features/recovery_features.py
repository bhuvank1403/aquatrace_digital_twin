"""Causal post-cessation hydraulic recovery feature extractor."""

from __future__ import annotations

from aquatrace.features.rolling import time_aware_rate
from aquatrace.schemas.telemetry import ChannelStatus


class RecoveryFeatureExtractor:
    """Tracks registered pumping cessation events and observable recovery slope/completeness."""

    def __init__(self, point_id: str, cessation_head_freshness_days: float = 0.05) -> None:
        self.point_id = str(point_id)
        self.cessation_head_freshness_days = float(cessation_head_freshness_days)
        self.reset()

    def reset(self) -> None:
        self._any_active_seen: bool = False
        self._currently_recovering: bool = False
        self._cessation_time: float | None = None
        self._cessation_head: float | None = None
        self._last_valid_wl: tuple[float, float] | None = None
        self._prev_valid_wl: tuple[float, float] | None = None

    def update(
        self,
        timestamp_days: float,
        all_monitored_flow_states: dict[str, tuple[ChannelStatus, float | None]],
        wl_status: ChannelStatus,
        head_m: float | None,
        baseline_head_m: float | None,
    ) -> tuple[dict[str, float | None], dict[str, bool], dict[str, list[str]]]:
        t = float(timestamp_days)
        if wl_status == ChannelStatus.VALID and head_m is not None:
            if self._last_valid_wl is None or abs(t - self._last_valid_wl[0]) > 1e-12:
                self._prev_valid_wl = self._last_valid_wl
                self._last_valid_wl = (t, float(head_m))

        valid_flows = [
            rate
            for st, rate in all_monitored_flow_states.values()
            if st == ChannelStatus.VALID and rate is not None
        ]
        all_valid = (
            len(all_monitored_flow_states) > 0
            and len(valid_flows) == len(all_monitored_flow_states)
        )
        any_active = any(r > 0.0 for r in valid_flows)

        if any_active:
            self._any_active_seen = True
            self._currently_recovering = False
            self._cessation_time = None
            self._cessation_head = None
        elif self._any_active_seen and all_valid and all(r == 0.0 for r in valid_flows):
            if not self._currently_recovering:
                self._currently_recovering = True
                self._cessation_time = t
                if (
                    self._last_valid_wl is not None
                    and (t - self._last_valid_wl[0]) <= self.cessation_head_freshness_days + 1e-12
                ):
                    self._cessation_head = self._last_valid_wl[1]
                else:
                    self._cessation_head = None

        feats: dict[str, float | None] = {
            "elapsed_recovery_days": None,
            "recovery_rate_m_per_day": None,
            "recovery_completeness_pct": None,
        }
        valid: dict[str, bool] = {k: False for k in feats}
        prov: dict[str, list[str]] = {k: [] for k in feats}
        flow_provs = [f"{w_id}:flow" for w_id in sorted(all_monitored_flow_states)]

        if self._currently_recovering and self._cessation_time is not None:
            feats["elapsed_recovery_days"] = max(0.0, t - self._cessation_time)
            valid["elapsed_recovery_days"] = True
            prov["elapsed_recovery_days"] = flow_provs

            if wl_status == ChannelStatus.VALID and head_m is not None:
                if self._prev_valid_wl is not None:
                    rate = time_aware_rate(self._prev_valid_wl[0], self._prev_valid_wl[1], t, float(head_m))
                    if rate is not None:
                        feats["recovery_rate_m_per_day"] = rate
                        valid["recovery_rate_m_per_day"] = True
                        prov["recovery_rate_m_per_day"] = [f"{self.point_id}:water_level"]

                if baseline_head_m is not None and self._cessation_head is not None:
                    s_cess = float(baseline_head_m) - self._cessation_head
                    if s_cess > 0.02:  # Denominator guard against negligible initial drawdown
                        pct = 100.0 * (float(head_m) - self._cessation_head) / s_cess
                        feats["recovery_completeness_pct"] = max(-50.0, min(150.0, pct))
                        valid["recovery_completeness_pct"] = True
                        prov["recovery_completeness_pct"] = [
                            f"{self.point_id}:water_level",
                            "context:baseline_head",
                            *flow_provs,
                        ]

        return feats, valid, prov
