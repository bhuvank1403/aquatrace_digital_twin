"""Causal registered pumping, runtime, electrical telemetry, and conflict features."""

from __future__ import annotations

from aquatrace.features.rolling import CausalTimeWindowBuffer
from aquatrace.schemas.telemetry import ChannelStatus, ObservableMeasurement

DEFAULT_ACTIVE_CURRENT_THRESHOLD_A = 1.5


class PumpingFeatureExtractor:
    """Computes observable registered flow and electrical features without inferring OFF from missingness."""

    def __init__(
        self,
        well_id: str,
        window_days: float = 0.25,
        active_current_threshold_a: float = DEFAULT_ACTIVE_CURRENT_THRESHOLD_A,
    ) -> None:
        self.well_id = str(well_id)
        self.window_days = float(window_days)
        self.active_current_threshold_a = float(active_current_threshold_a)
        self.reset()

    def reset(self) -> None:
        self._flow_buf = CausalTimeWindowBuffer(self.window_days)
        self._last_valid_flow_t: float | None = None
        self._last_valid_flow_rate: float | None = None
        self._runtime_days: float = 0.0
        self._last_timestamp: float | None = None

    def update(
        self,
        timestamp_days: float,
        measurement: ObservableMeasurement | None,
    ) -> tuple[dict[str, float | None], dict[str, bool], dict[str, list[str]]]:
        t = float(timestamp_days)
        self._flow_buf.prune(t)
        feats: dict[str, float | None] = {
            "registered_pumping_rate_m3_per_day": None,
            "registered_cumulative_volume_m3": None,
            "rolling_flow_mean_m3_per_day": self._flow_buf.mean(),
            "rolling_flow_std_m3_per_day": self._flow_buf.std(),
            "pump_runtime_days": self._runtime_days,
            "synthetic_pump_current_a": None,
            "synthetic_pump_voltage_v": None,
            "synthetic_pump_power_kw": None,
            "flow_electrical_conflict": 0.0,
        }
        valid: dict[str, bool] = {k: False for k in feats}
        prov: dict[str, list[str]] = {k: [] for k in feats}
        fl_src = f"{self.well_id}:flow"
        cur_src = f"{self.well_id}:current"
        volt_src = f"{self.well_id}:voltage"

        if self._flow_buf.mean() is not None:
            valid["rolling_flow_mean_m3_per_day"] = True
            prov["rolling_flow_mean_m3_per_day"] = [fl_src]
        if self._flow_buf.std() is not None:
            valid["rolling_flow_std_m3_per_day"] = True
            prov["rolling_flow_std_m3_per_day"] = [fl_src]

        if measurement is None:
            return feats, valid, prov

        cv = measurement.channel_validity
        fl_valid = cv.flow == ChannelStatus.VALID and measurement.registered_pumping_rate_m3_per_day is not None
        if fl_valid and measurement.registered_pumping_rate_m3_per_day is not None:
            q = float(measurement.registered_pumping_rate_m3_per_day)
            if self._last_valid_flow_t is not None and self._last_valid_flow_rate is not None:
                if self._last_valid_flow_rate > 0.0 and q > 0.0:
                    self._runtime_days += max(0.0, t - self._last_valid_flow_t)
            self._last_valid_flow_t = t
            self._last_valid_flow_rate = q
            self._flow_buf.append(t, q)

            feats["registered_pumping_rate_m3_per_day"] = q
            valid["registered_pumping_rate_m3_per_day"] = True
            prov["registered_pumping_rate_m3_per_day"] = [fl_src]

            feats["rolling_flow_mean_m3_per_day"] = self._flow_buf.mean()
            valid["rolling_flow_mean_m3_per_day"] = feats["rolling_flow_mean_m3_per_day"] is not None
            prov["rolling_flow_mean_m3_per_day"] = [fl_src]

            feats["rolling_flow_std_m3_per_day"] = self._flow_buf.std()
            valid["rolling_flow_std_m3_per_day"] = feats["rolling_flow_std_m3_per_day"] is not None
            prov["rolling_flow_std_m3_per_day"] = [fl_src]

            feats["pump_runtime_days"] = self._runtime_days
            valid["pump_runtime_days"] = True
            prov["pump_runtime_days"] = [fl_src]

        if measurement.registered_cumulative_volume_m3 is not None:
            feats["registered_cumulative_volume_m3"] = float(measurement.registered_cumulative_volume_m3)
            valid["registered_cumulative_volume_m3"] = True
            prov["registered_cumulative_volume_m3"] = [fl_src]

        elec = measurement.electrical_telemetry
        cur_valid = cv.current == ChannelStatus.VALID and elec is not None and elec.pump_current_a is not None
        volt_valid = cv.voltage == ChannelStatus.VALID and elec is not None and elec.pump_voltage_v is not None

        if cur_valid and elec is not None and elec.pump_current_a is not None:
            feats["synthetic_pump_current_a"] = float(elec.pump_current_a)
            valid["synthetic_pump_current_a"] = True
            prov["synthetic_pump_current_a"] = [cur_src]
        if volt_valid and elec is not None and elec.pump_voltage_v is not None:
            feats["synthetic_pump_voltage_v"] = float(elec.pump_voltage_v)
            valid["synthetic_pump_voltage_v"] = True
            prov["synthetic_pump_voltage_v"] = [volt_src]
        if cur_valid and volt_valid and elec is not None and elec.pump_power_kw is not None:
            feats["synthetic_pump_power_kw"] = float(elec.pump_power_kw)
            valid["synthetic_pump_power_kw"] = True
            prov["synthetic_pump_power_kw"] = [cur_src, volt_src]

        if fl_valid and cur_valid and measurement.registered_pumping_rate_m3_per_day is not None and elec is not None and elec.pump_current_a is not None:
            flow_on = float(measurement.registered_pumping_rate_m3_per_day) > 0.0
            cur_on = float(elec.pump_current_a) >= self.active_current_threshold_a
            feats["flow_electrical_conflict"] = 1.0 if (flow_on != cur_on) else 0.0
            valid["flow_electrical_conflict"] = True
            prov["flow_electrical_conflict"] = [fl_src, cur_src]

        return feats, valid, prov
