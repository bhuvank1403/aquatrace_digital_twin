"""Simulation session engine managing Layer A ground truth & Layer B virtual sensors."""

from __future__ import annotations

from collections import deque

from aquatrace.hydraulics.field import evaluate_spatial_field
from aquatrace.hydraulics.superposition import active_pumping_rate_at_time, evaluate_points_hydraulics
from aquatrace.schemas.ground_truth import GroundTruthSnapshot, HydraulicFieldSnapshot
from aquatrace.schemas.simulation import ObservableSimulationContext, SimulationConfig
from aquatrace.schemas.telemetry import ChannelStatus, TelemetryFrame
from aquatrace.schemas.wells import PumpingStepEvent, WellConfig
from aquatrace.sensors.channels import MonitoredWellSensorSuite, PiezometerSensorSuite
from aquatrace.simulation.clock import SimulationClock
from aquatrace.simulation.integrator import RegisteredFlowIntegrator, integrate_schedule_volume
from aquatrace.simulation.observable import build_observable_context


class SimulationSession:
    """Stateful deterministic simulation orchestrator.

    PRIVILEGED LAYER A OWNER: Holds true schedules, true fields, and injected sensor fault configs.
    Must NEVER be passed into Layer C (`features/`) or Layer D (`detection/`).
    """

    def __init__(self, config: SimulationConfig) -> None:
        if not isinstance(config, SimulationConfig):
            raise TypeError(f"SimulationSession requires SimulationConfig, got {type(config).__name__}.")
        self._initial_config = config.model_copy(deep=True)
        self.reset()

    @property
    def config(self) -> SimulationConfig:
        """Deep copy of privileged active SimulationConfig (Layer A / Layer E use only)."""
        return self._active_config.model_copy(deep=True)

    def reset(self) -> None:
        """Restore session, clock, RNG seeds, integrators, and histories to initial state."""
        self._active_config = self._initial_config.model_copy(deep=True)
        self.clock = SimulationClock(
            duration_days=self._active_config.duration_days,
            timestep_days=self._active_config.timestep_days,
        )
        max_len = self._active_config.max_history_frames

        self._monitored_suites: dict[str, MonitoredWellSensorSuite] = {}
        self._flow_integrators: dict[str, RegisteredFlowIntegrator] = {}
        for well in self._active_config.wells:
            if well.monitored:
                self._monitored_suites[well.well_id] = MonitoredWellSensorSuite(
                    well,
                    base_seed=self._active_config.random_seed,
                    timestep_days=self._active_config.timestep_days,
                )
                samp_dt = (
                    well.flow_sensor.sampling_interval_days
                    if well.flow_sensor.sampling_interval_days is not None
                    else self._active_config.timestep_days
                )
                self._flow_integrators[well.well_id] = RegisteredFlowIntegrator(
                    nominal_sampling_interval_days=samp_dt
                )

        self._pz_suites: dict[str, PiezometerSensorSuite] = {
            pz.piezometer_id: PiezometerSensorSuite(
                pz,
                base_seed=self._active_config.random_seed,
                timestep_days=self._active_config.timestep_days,
            )
            for pz in self._active_config.piezometers
        }

        self._telemetry_history: deque[TelemetryFrame] = deque(maxlen=max_len)
        self._ground_truth_history: deque[GroundTruthSnapshot] = deque(maxlen=max_len)
        self._field_history: deque[HydraulicFieldSnapshot] = deque(maxlen=max_len)
        self._latest_field: HydraulicFieldSnapshot | None = None

    def get_observable_context(self) -> ObservableSimulationContext:
        return build_observable_context(self._active_config)

    def update_well_rate(
        self,
        well_id: str,
        new_rate_m3_per_day: float,
        override_future_events: bool = False,
    ) -> PumpingStepEvent:
        """Append a live pumping-rate change event starting strictly at/after current simulation time."""
        if new_rate_m3_per_day < 0.0:
            raise ValueError("new_rate_m3_per_day must be >= 0.")

        target_well: WellConfig | None = None
        for w in self._active_config.wells:
            if w.well_id == well_id:
                target_well = w
                break
        if target_well is None:
            raise KeyError(f"Unknown well_id: {well_id!r}")

        t_now = max(0.0, self.clock.current_time_days)
        future_events = [ev for ev in target_well.schedule if ev.time_days > t_now + 1e-12]
        if future_events and not override_future_events:
            raise ValueError(
                f"Well '{well_id}' already has scheduled future events after t={t_now:.4f} d; "
                "pass override_future_events=True to replace future schedule entries."
            )

        target_well.schedule = [ev for ev in target_well.schedule if ev.time_days <= t_now + 1e-12]
        new_event = PumpingStepEvent(time_days=t_now, rate_m3_per_day=float(new_rate_m3_per_day))
        target_well.schedule.append(new_event)
        return new_event

    def step(self) -> tuple[TelemetryFrame, GroundTruthSnapshot]:
        """Advance simulation by one discrete timestep and emit Layer A & Layer B frames."""
        step_idx, t_days = self.clock.advance_step()
        wells = self._active_config.wells

        # 1. Layer A spatial field & point evaluation across ALL wells (monitored + unmonitored)
        field_snap = evaluate_spatial_field(
            wells=wells,
            grid=self._active_config.grid,
            time_days=t_days,
            step_index=step_idx,
            aquifer=self._active_config.aquifer,
            background_trend=self._active_config.background_trend,
            is_ground_truth=True,
        )
        self._latest_field = field_snap
        self._field_history.append(field_snap)

        obs_points: list[tuple[str, float, float]] = []
        for w in wells:
            if w.monitored:
                obs_points.append((w.well_id, w.x_m, w.y_m))
        for pz in self._active_config.piezometers:
            obs_points.append((pz.piezometer_id, pz.x_m, pz.y_m))

        hyd = evaluate_points_hydraulics(
            wells=wells,
            points_x_m=[p[1] for p in obs_points],
            points_y_m=[p[2] for p in obs_points],
            time_days=t_days,
            aquifer=self._active_config.aquifer,
            background_trend=self._active_config.background_trend,
        )
        heads_arr = hyd["head_m"]
        dd_arr = hyd["total_drawdown_m"]
        per_well_dd = hyd["well_contributions_m"]
        bg_offset = float(hyd["background_head_offset_m"])  # type: ignore[arg-type]

        true_heads: dict[str, float] = {}
        true_drawdowns: dict[str, float] = {}
        true_per_well: dict[str, dict[str, float]] = {}
        for idx, (pt_id, _, _) in enumerate(obs_points):
            true_heads[pt_id] = float(heads_arr[idx])  # type: ignore[index]
            true_drawdowns[pt_id] = float(dd_arr[idx])  # type: ignore[index]
            true_per_well[pt_id] = {
                w_id: float(arr[idx]) for w_id, arr in per_well_dd.items()  # type: ignore[union-attr]
            }

        actual_rates: dict[str, float] = {}
        actual_vols: dict[str, float] = {}
        hidden_ids: list[str] = []
        hidden_active = False
        for w in wells:
            rate = active_pumping_rate_at_time(w.schedule, t_days)
            vol = integrate_schedule_volume(w.schedule, 0.0, t_days)
            actual_rates[w.well_id] = rate
            actual_vols[w.well_id] = vol
            if not w.monitored:
                hidden_ids.append(w.well_id)
                if rate > 0.0:
                    hidden_active = True

        # 2. Layer B virtual sensor sampling (for monitored entities ONLY)
        measurements = {}
        true_faults: dict[str, list[str]] = {}

        for w_id, suite in self._monitored_suites.items():
            meas, ch_faults = suite.sample(t_days, true_heads[w_id], actual_rates[w_id])
            reg_vol, cov_state, cov_ratio = self._flow_integrators[w_id].update(
                t_days, meas.channel_validity.flow, meas.registered_pumping_rate_m3_per_day
            )
            meas.registered_cumulative_volume_m3 = reg_vol
            meas.registered_volume_coverage = cov_state
            meas.registered_volume_coverage_ratio = cov_ratio
            measurements[w_id] = meas
            active_list = [f"{ch}:{fl}" for ch, fls in ch_faults.items() for fl in fls if fl != "noise"]
            if active_list:
                true_faults[w_id] = active_list

        for pz_id, suite in self._pz_suites.items():
            meas, wl_faults = suite.sample(t_days, true_heads[pz_id])
            measurements[pz_id] = meas
            active_list = [f"water_level:{fl}" for fl in wl_faults if fl != "noise"]
            if active_list:
                true_faults[pz_id] = active_list

        telemetry_frame = TelemetryFrame(
            timestamp_days=t_days,
            step_index=step_idx,
            measurements=measurements,
        )
        gt_snap = GroundTruthSnapshot(
            timestamp_days=t_days,
            step_index=step_idx,
            actual_well_rates_m3_per_day=actual_rates,
            actual_cumulative_volumes_m3=actual_vols,
            hidden_well_ids=hidden_ids,
            hidden_extraction_active_any=hidden_active,
            true_heads_m=true_heads,
            true_drawdowns_m=true_drawdowns,
            true_per_well_drawdown_m=true_per_well,
            background_head_offset_m=bg_offset,
            true_sensor_faults_active=true_faults,
        )
        self._telemetry_history.append(telemetry_frame)
        self._ground_truth_history.append(gt_snap)
        return telemetry_frame.model_copy(deep=True), gt_snap.model_copy(deep=True)

    def run_steps(self, n_steps: int) -> list[tuple[TelemetryFrame, GroundTruthSnapshot]]:
        out: list[tuple[TelemetryFrame, GroundTruthSnapshot]] = []
        for _ in range(int(n_steps)):
            if not self.clock.has_next():
                break
            out.append(self.step())
        return out

    def run_all(self) -> list[tuple[TelemetryFrame, GroundTruthSnapshot]]:
        out: list[tuple[TelemetryFrame, GroundTruthSnapshot]] = []
        while self.clock.has_next():
            out.append(self.step())
        return out

    def get_telemetry_history(self) -> list[TelemetryFrame]:
        return [f.model_copy(deep=True) for f in self._telemetry_history]

    def get_ground_truth_history(self) -> list[GroundTruthSnapshot]:
        return [g.model_copy(deep=True) for g in self._ground_truth_history]

    def get_field_history(self) -> list[HydraulicFieldSnapshot]:
        return [h.model_copy(deep=True) for h in self._field_history]

    def get_hydraulic_field(self, step_index: int | None = None) -> HydraulicFieldSnapshot | None:
        if step_index is None:
            return self._latest_field.model_copy(deep=True) if self._latest_field is not None else None
        for f in self._field_history:
            if f.step_index == step_index:
                return f.model_copy(deep=True)
        return None
