"""Composite virtual sensor suites for monitored wells and observation piezometers."""

from __future__ import annotations

import math

from aquatrace.schemas.telemetry import (
    ChannelStatus,
    ChannelValidity,
    ObservableMeasurement,
    SensorQualityFlag,
    SyntheticElectricalTelemetry,
)
from aquatrace.schemas.wells import PiezometerConfig, WellConfig
from aquatrace.sensors.base import VirtualSensorChannel


def synthetic_electrical_truth(true_rate_m3_per_day: float) -> tuple[float, float]:
    """Coarse synthetic motor current (A) & line voltage (V) — NOT physically validated pump physics."""
    true_current = 2.0 + 0.05 * max(0.0, true_rate_m3_per_day) if true_rate_m3_per_day > 0.0 else 0.0
    true_voltage = 400.0
    return true_current, true_voltage


class PiezometerSensorSuite:
    """Manages water-level virtual sensor channel for one observation piezometer."""

    def __init__(self, config: PiezometerConfig, base_seed: int, timestep_days: float) -> None:
        self.config = config.model_copy(deep=True)
        self.water_level = VirtualSensorChannel(
            config=config.faults,
            base_seed=base_seed,
            sensor_tag=f"pz:{config.piezometer_id}:wl",
            timestep_days=timestep_days,
            default_sampling_interval_days=config.sampling_interval_days,
            non_negative=False,
        )

    def reset(self) -> None:
        self.water_level.reset()

    def sample(self, time_days: float, true_head_m: float) -> tuple[ObservableMeasurement, list[str]]:
        obs_head, wl_status, active_faults = self.water_level.sample(time_days, true_head_m)
        depth_m = (
            round(self.config.reference_elevation_m - obs_head, 6)
            if (wl_status == ChannelStatus.VALID and obs_head is not None)
            else None
        )
        # Observable flags reflect ONLY observable validity (missingness), never hidden truth labels
        q_flags = [SensorQualityFlag.VALID if wl_status == ChannelStatus.VALID else SensorQualityFlag.MISSING]

        meas = ObservableMeasurement(
            timestamp_days=float(time_days),
            point_id=self.config.piezometer_id,
            point_kind="piezometer",
            measured_head_m=obs_head,
            measured_depth_to_water_m=depth_m,
            channel_validity=ChannelValidity(
                water_level=wl_status,
                flow=ChannelStatus.NOT_APPLICABLE,
                current=ChannelStatus.NOT_APPLICABLE,
                voltage=ChannelStatus.NOT_APPLICABLE,
            ),
            quality_flags=q_flags,
        )
        return meas, active_faults


class MonitoredWellSensorSuite:
    """Manages independent water-level, flow, current, and voltage sensors for a registered well."""

    def __init__(self, config: WellConfig, base_seed: int, timestep_days: float) -> None:
        self.config = config.model_copy(deep=True)
        w_id = config.well_id
        self.water_level = VirtualSensorChannel(config.water_level_sensor, base_seed, f"w:{w_id}:wl", timestep_days)
        self.flow = VirtualSensorChannel(
            config.flow_sensor, base_seed, f"w:{w_id}:flow", timestep_days, non_negative=True
        )
        self.current = VirtualSensorChannel(
            config.current_sensor, base_seed, f"w:{w_id}:current", timestep_days, non_negative=True
        )
        self.voltage = VirtualSensorChannel(
            config.voltage_sensor, base_seed, f"w:{w_id}:voltage", timestep_days, non_negative=True
        )

    def reset(self) -> None:
        self.water_level.reset()
        self.flow.reset()
        self.current.reset()
        self.voltage.reset()

    def sample(
        self,
        time_days: float,
        true_head_m: float,
        true_rate_m3_per_day: float,
    ) -> tuple[ObservableMeasurement, dict[str, list[str]]]:
        if self.config.water_level_monitored:
            obs_head, wl_status, wl_faults = self.water_level.sample(time_days, true_head_m)
            depth_m = (
                round(self.config.reference_elevation_m - obs_head, 6)
                if (wl_status == ChannelStatus.VALID and obs_head is not None)
                else None
            )
        else:
            obs_head = None
            wl_status = ChannelStatus.NOT_APPLICABLE
            wl_faults = []
            depth_m = None

        obs_flow, fl_status, fl_faults = self.flow.sample(time_days, true_rate_m3_per_day)

        true_cur, true_volt = synthetic_electrical_truth(true_rate_m3_per_day)
        obs_cur, cur_status, cur_faults = self.current.sample(time_days, true_cur)
        obs_volt, volt_status, volt_faults = self.voltage.sample(time_days, true_volt)

        pump_power_kw: float | None = None
        if (
            cur_status == ChannelStatus.VALID
            and volt_status == ChannelStatus.VALID
            and obs_cur is not None
            and obs_volt is not None
        ):
            pump_power_kw = round(math.sqrt(3.0) * obs_volt * obs_cur * 0.85 / 1000.0, 4)

        pump_obs: str
        if fl_status == ChannelStatus.VALID and obs_flow is not None:
            pump_obs = "FLOW_ACTIVE" if obs_flow > 0.0 else "FLOW_ZERO"
        else:
            pump_obs = "UNKNOWN"

        q_flags: list[SensorQualityFlag] = []
        active_statuses = ([wl_status] if self.config.water_level_monitored else []) + [fl_status]
        if all(st == ChannelStatus.VALID for st in active_statuses):
            q_flags.append(SensorQualityFlag.VALID)
        elif any(st == ChannelStatus.MISSING for st in active_statuses):
            q_flags.append(SensorQualityFlag.MISSING)
        else:
            q_flags.append(SensorQualityFlag.PARTIAL)

        meas = ObservableMeasurement(
            timestamp_days=float(time_days),
            point_id=self.config.well_id,
            point_kind="monitored_well",
            measured_head_m=obs_head,
            measured_depth_to_water_m=depth_m,
            registered_pumping_rate_m3_per_day=obs_flow,
            pump_status_observable=pump_obs,  # type: ignore[arg-type]
            channel_validity=ChannelValidity(
                water_level=wl_status,
                flow=fl_status,
                current=cur_status,
                voltage=volt_status,
            ),
            quality_flags=q_flags,
            electrical_telemetry=SyntheticElectricalTelemetry(
                is_synthetic=True,
                pump_current_a=obs_cur,
                pump_voltage_v=obs_volt,
                pump_power_kw=pump_power_kw,
            ),
        )
        faults_by_channel = {
            "water_level": wl_faults,
            "flow": fl_faults,
            "current": cur_faults,
            "voltage": volt_faults,
        }
        return meas, faults_by_channel
