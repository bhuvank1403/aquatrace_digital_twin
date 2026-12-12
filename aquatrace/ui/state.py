"""Streamlit session state controller decoupling deterministic simulation from UI reruns."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal

from aquatrace.detection.event_segmenter import OperationalEventSegmenter
from aquatrace.detection.expected_response import ExpectedHydraulicResponseEngine
from aquatrace.detection.fingerprinting import FingerprintEngine
from aquatrace.detection.hybrid_detector import HybridAnomalyDetector
from aquatrace.detection.ml_models import (
    MIN_ML_TRAINING_SAMPLES,
    AnomalyModelBundle,
    generate_varied_normal_episodes,
    split_episodes_train_val_test,
)
from aquatrace.detection.multi_pz_fingerprint import MultiPiezometerFingerprintAssessor
from aquatrace.detection.recovery_monitor import RecoveryMonitor
from aquatrace.evaluation.exporter import build_operational_event_report
from aquatrace.evaluation.metrics import benchmark_methods_dataframe, evaluate_detection_run
from aquatrace.features.pipeline import CausalFeaturePipeline
from aquatrace.scenarios.loader import load_scenario
from aquatrace.schemas.detection import (
    AquiferEventStatusSnapshot,
    AquiferMultiPiezometerResponse,
    DetectionOutput,
    HydraulicResidualFrame,
    OperationalEventReport,
    OperationalEventSegment,
    RecoveryAssessment,
)
from aquatrace.schemas.ground_truth import HydraulicFieldSnapshot
from aquatrace.schemas.simulation import ObservableSimulationContext, SimulationConfig
from aquatrace.schemas.telemetry import CausalFeatureSet, ChannelStatus, TelemetryFrame
from aquatrace.schemas.wells import PumpingStepEvent, WellConfig
from aquatrace.simulation.engine import SimulationSession
from aquatrace.simulation.observable import evaluate_operational_hydraulic_field


@dataclass
class DigitalTwinController:
    """Rerun-safe simulation and inference session orchestrator.

    Strict isolation invariant:
    Layer C/D instances (`feature_pipeline`, `residual_engine`, `detector`, `recovery_monitor`)
    NEVER hold a reference to `session` (Layer A); they receive only deep-copied sanitized
    `ObservableSimulationContext` and `TelemetryFrame` objects step-by-step.
    """

    config: SimulationConfig
    scenario_id: str
    session: SimulationSession = field(init=False)
    observable_context: ObservableSimulationContext = field(init=False)
    feature_pipeline: CausalFeaturePipeline = field(init=False)
    residual_engine: ExpectedHydraulicResponseEngine = field(init=False)
    detector: HybridAnomalyDetector = field(init=False)
    recovery_monitor: RecoveryMonitor = field(init=False)
    fingerprint_engine: FingerprintEngine = field(init=False)
    multi_pz_assessor: MultiPiezometerFingerprintAssessor = field(init=False)
    event_segmenter: OperationalEventSegmenter = field(init=False)
    anomaly_models: AnomalyModelBundle | None = field(default=None)

    telemetry_frames: list[TelemetryFrame] = field(default_factory=list)
    feature_frames: list[dict[str, CausalFeatureSet]] = field(default_factory=list)
    residual_frames: list[HydraulicResidualFrame] = field(default_factory=list)
    detection_frames: list[dict[str, DetectionOutput]] = field(default_factory=list)
    recovery_frames: list[dict[str, RecoveryAssessment]] = field(default_factory=list)
    multi_pz_frames: list[dict[str, AquiferMultiPiezometerResponse]] = field(default_factory=list)
    event_snapshots: list[dict[str, AquiferEventStatusSnapshot]] = field(default_factory=list)
    reconstructed_well_history: list[list[WellConfig]] = field(default_factory=list)
    operational_field_cache: dict[int, HydraulicFieldSnapshot] = field(default_factory=dict)

    selected_point_id: str = field(init=False)
    is_paused: bool = False
    ml_status: str = "UNINITIALIZED"
    _ml_trained_for_signature: tuple | None = field(default=None, init=False)
    _ui_pump_overrides: dict[str, dict[str, object]] = field(default_factory=dict, init=False)
    _last_nonzero_pump_rate: dict[str, float] = field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        self._init_run(self.config, fit_ml=False)

    def _context_signature(self, ctx: ObservableSimulationContext) -> tuple:
        solved_aqs_sig = tuple(
            (
                aq.aquifer_id,
                round(float(aq.top_depth_m), 6),
                round(float(aq.bottom_depth_m), 6),
                round(float(aq.transmissivity_m2_per_day), 6),
                round(float(aq.storativity), 8),
                round(float(aq.initial_head_m), 4),
                aq.effective_porosity,
            )
            for aq in ctx.aquifer.get_solved_aquifers()
        )
        strata_sig = tuple(
            (
                st.stratum_id,
                round(float(st.top_depth_m), 6),
                round(float(st.bottom_depth_m), 6),
            )
            for st in ctx.aquifer.geological_strata
        )
        return (
            round(float(ctx.aquifer.transmissivity_m2_per_day), 6),
            round(float(ctx.aquifer.storativity), 8),
            round(float(ctx.aquifer.initial_head_m), 4),
            round(float(ctx.aquifer.thickness_m), 6),
            ctx.aquifer.effective_porosity,
            round(float(ctx.aquifer.ground_surface_elevation_m), 6),
            ctx.aquifer.default_aquifer_id,
            solved_aqs_sig,
            strata_sig,
            round(float(ctx.duration_days), 8),
            round(float(ctx.timestep_days), 8),
            ctx.baseline_mode,
            round(float(ctx.measured_baseline_window_days), 8),
            int(self.config.random_seed),
            tuple(
                (
                    w.well_id,
                    round(float(w.x_m), 6),
                    round(float(w.y_m), 6),
                    round(float(w.effective_radius_m), 6),
                    w.aquifer_layer_id,
                    w.screen_top_depth_m,
                    w.screen_bottom_depth_m,
                    bool(w.water_level_monitored),
                    w.flow_sampling_interval_days,
                )
                for w in ctx.monitored_wells
            ),
            tuple(
                (
                    p.piezometer_id,
                    round(float(p.x_m), 6),
                    round(float(p.y_m), 6),
                    p.aquifer_layer_id,
                    p.screen_top_depth_m,
                    p.screen_bottom_depth_m,
                    round(float(p.sampling_interval_days), 8),
                )
                for p in ctx.piezometers
            ),
        )

    def ensure_ml_and_fingerprints(self) -> None:
        """Fit unsupervised IsolationForest & fingerprints safely on episode-split normal data.

        Multi-aquifer IsolationForest training remains deferred: never pools independent confined
        aquifers into one normal training distribution. Never fabricates samples or treats an
        untrained model as trained when coarse timesteps or short durations yield fewer than
        `MIN_ML_TRAINING_SAMPLES` valid causal vectors.
        """
        sig = self._context_signature(self.observable_context)
        if self._ml_trained_for_signature == sig and self.ml_status != "UNINITIALIZED":
            return

        if len(self.observable_context.aquifer.get_solved_aquifers()) > 1:
            self.anomaly_models = None
            self.detector.anomaly_models = None
            self.fingerprint_engine = FingerprintEngine()
            self.detector.fingerprint_engine = None
            self.ml_status = "DEFERRED_MULTI_AQUIFER"
            self._ml_trained_for_signature = sig
            return

        dt_sim = float(self.observable_context.timestep_days)
        # Keep ML episode step spacing aligned with simulation timestep while covering 30 stratified episodes
        train_step_days = max(0.025, dt_sim)
        episodes = generate_varied_normal_episodes(
            self.observable_context,
            base_seed=900 + self.config.random_seed,
            n_episodes=30,
            step_days=train_step_days,
        )
        train_eps, val_eps, _ = split_episodes_train_val_test(episodes, seed=self.config.random_seed)
        if not train_eps:
            self.anomaly_models = None
            self.detector.anomaly_models = None
            self.ml_status = "UNAVAILABLE_NO_EPISODES"
            self._ml_trained_for_signature = sig
            return

        bundle, status_msg = AnomalyModelBundle.try_fit_on_training_episodes(
            train_episodes=train_eps,
            val_episodes=val_eps,
            seed=self.config.random_seed,
            min_samples=MIN_ML_TRAINING_SAMPLES,
        )
        self.anomaly_models = bundle
        self.detector.anomaly_models = bundle
        self.ml_status = status_msg

        fp = FingerprintEngine()
        fp.fit_from_episodes(
            self.observable_context,
            [(ep.feature_frames, ep.residual_frames) for ep in train_eps],
            target_point_id=self.selected_point_id,
        )
        self.fingerprint_engine = fp
        self.detector.fingerprint_engine = fp
        self._ml_trained_for_signature = sig

    def _init_run(self, config: SimulationConfig, fit_ml: bool = True) -> None:
        self.config = config.model_copy(deep=True)
        self.scenario_id = self.config.scenario_id
        self.session = SimulationSession(self.config)
        self.observable_context = self.session.get_observable_context()
        self.selected_point_id = (
            self.observable_context.piezometers[0].piezometer_id
            if self.observable_context.piezometers
            else self.observable_context.monitored_wells[0].well_id
        )

        self.feature_pipeline = CausalFeaturePipeline(self.observable_context)
        self.residual_engine = ExpectedHydraulicResponseEngine(self.observable_context)
        self.recovery_monitor = RecoveryMonitor(self.observable_context)
        self.multi_pz_assessor = MultiPiezometerFingerprintAssessor(self.observable_context)
        self.event_segmenter = OperationalEventSegmenter(self.observable_context)
        sig = self._context_signature(self.observable_context)
        reuse_ml = self._ml_trained_for_signature == sig and self.anomaly_models is not None
        if not reuse_ml:
            self.anomaly_models = None
            self.ml_status = "UNINITIALIZED"
        prev_fp = getattr(self, "fingerprint_engine", None)
        self.fingerprint_engine = prev_fp if (reuse_ml and prev_fp is not None) else FingerprintEngine()
        self.detector = HybridAnomalyDetector(
            self.observable_context,
            anomaly_models=self.anomaly_models if reuse_ml else None,
            fingerprint_engine=self.fingerprint_engine if reuse_ml else None,
        )

        self.telemetry_frames = []
        self.feature_frames = []
        self.residual_frames = []
        self.detection_frames = []
        self.recovery_frames = []
        self.multi_pz_frames = []
        self.event_snapshots = []
        self.reconstructed_well_history = []
        self.operational_field_cache = {}
        self._ui_pump_overrides = {}
        self._last_nonzero_pump_rate = {w.well_id: 150.0 for w in self.observable_context.monitored_wells}
        self.is_paused = False

        if fit_ml:
            self.ensure_ml_and_fingerprints()

    def load_new_config(self, config: SimulationConfig, fit_ml: bool = True) -> None:
        self._init_run(config, fit_ml=fit_ml)

    def reset(self) -> None:
        """Reset simulation, clock, sensors, and all Layer C/D causal state deterministically."""
        self.session.reset()
        self.observable_context = self.session.get_observable_context()
        self.feature_pipeline.reset()
        self.residual_engine.reset()
        self.detector.reset()
        self.event_segmenter.reset()
        self.telemetry_frames.clear()
        self.feature_frames.clear()
        self.residual_frames.clear()
        self.detection_frames.clear()
        self.recovery_frames.clear()
        self.multi_pz_frames.clear()
        self.event_snapshots.clear()
        self.reconstructed_well_history.clear()
        self.operational_field_cache.clear()
        self._ui_pump_overrides.clear()
        self._last_nonzero_pump_rate = {w.well_id: 150.0 for w in self.observable_context.monitored_wells}
        self.is_paused = False

    def set_well_pump_state(
        self,
        well_id: str,
        is_on: bool,
        rate_m3_per_day: float | None = None,
        override_future_events: bool = True,
        max_rate_m3_per_day: float = 5000.0,
    ) -> dict[str, object]:
        """Interactive operational ON/OFF control for a registered monitored borewell."""
        monitored_ids = {w.well_id for w in self.observable_context.monitored_wells}
        if well_id not in monitored_ids:
            raise ValueError(
                f"Well '{well_id}' is not an operational monitored well; hidden wells cannot be controlled operationally."
            )
        if rate_m3_per_day is not None:
            if not math.isfinite(float(rate_m3_per_day)) or float(rate_m3_per_day) < 0.0 or float(rate_m3_per_day) > max_rate_m3_per_day:
                raise ValueError(
                    f"rate_m3_per_day must be finite and in [0.0, {max_rate_m3_per_day}], got {rate_m3_per_day!r}."
                )

        if is_on:
            target_rate = (
                float(rate_m3_per_day)
                if (rate_m3_per_day is not None and float(rate_m3_per_day) > 0.0)
                else float(self._last_nonzero_pump_rate.get(well_id, 150.0))
            )
            self._last_nonzero_pump_rate[well_id] = target_rate
        else:
            target_rate = 0.0

        ev = self.session.update_well_rate(
            well_id, target_rate, override_future_events=override_future_events
        )
        state_entry = {
            "well_id": well_id,
            "is_on": bool(is_on),
            "target_rate_m3_per_day": float(ev.rate_m3_per_day),
            "applied_at_sim_time_days": float(ev.time_days),
        }
        self._ui_pump_overrides[well_id] = state_entry
        return dict(state_entry)

    def apply_runtime_pumping_schedule(
        self,
        well_id: str,
        future_events: list[PumpingStepEvent],
        max_rate_m3_per_day: float = 5000.0,
    ) -> list[PumpingStepEvent]:
        """Apply validated future runtime pumping schedule events for a registered monitored well."""
        monitored_ids = {w.well_id for w in self.observable_context.monitored_wells}
        if well_id not in monitored_ids:
            raise ValueError(f"Well '{well_id}' is not an operational monitored well.")
        for ev in future_events:
            if not math.isfinite(ev.rate_m3_per_day) or ev.rate_m3_per_day < 0.0 or ev.rate_m3_per_day > max_rate_m3_per_day:
                raise ValueError(f"Invalid schedule rate {ev.rate_m3_per_day!r}; allowed [0, {max_rate_m3_per_day}].")
        updated = self.session.schedule_future_well_events(well_id, future_events, replace_future=True)
        for ev in updated:
            if ev.rate_m3_per_day > 0.0:
                self._last_nonzero_pump_rate[well_id] = float(ev.rate_m3_per_day)
        return updated

    def set_hidden_sandbox_well_state(
        self,
        well_id: str,
        is_on: bool,
        rate_m3_per_day: float = 220.0,
        override_future_events: bool = True,
    ) -> PumpingStepEvent:
        """Strictly Layer A simulation sandbox control for an unmonitored well (never operational UI)."""
        monitored_ids = {w.well_id for w in self.observable_context.monitored_wells}
        if well_id in monitored_ids:
            raise ValueError(f"Well '{well_id}' is monitored; use set_well_pump_state() instead.")
        if not math.isfinite(rate_m3_per_day) or rate_m3_per_day < 0.0:
            raise ValueError("Hidden sandbox well rate must be finite and >= 0.")
        target = float(rate_m3_per_day) if is_on else 0.0
        return self.session.update_well_rate(
            well_id, target, override_future_events=override_future_events
        )

    def get_registered_pump_states(self) -> list[dict[str, object]]:
        """Return UI-synchronized operational status per registered monitored borewell (no Layer A)."""
        latest_tf = self.telemetry_frames[-1] if self.telemetry_frames else None
        out: list[dict[str, object]] = []
        for w in self.observable_context.monitored_wells:
            meas = latest_tf.measurements.get(w.well_id) if latest_tf is not None else None
            override = self._ui_pump_overrides.get(w.well_id)
            obs_rate = (
                meas.registered_pumping_rate_m3_per_day
                if (meas is not None and meas.channel_validity.flow == ChannelStatus.VALID)
                else None
            )
            obs_on = (obs_rate > 0.0) if obs_rate is not None else None
            ui_is_on = (
                bool(override["is_on"])
                if override is not None
                else (bool(obs_on) if obs_on is not None else False)
            )
            target_rate = (
                float(override["target_rate_m3_per_day"])
                if override is not None
                else (float(obs_rate) if obs_rate is not None else 0.0)
            )
            out.append(
                {
                    "well_id": w.well_id,
                    "label": w.label,
                    "aquifer_layer_id": w.aquifer_layer_id,
                    "water_level_monitored": w.water_level_monitored,
                    "is_on": ui_is_on,
                    "target_rate_m3_per_day": target_rate,
                    "latest_measured_flow_m3_per_day": obs_rate,
                    "flow_status": meas.channel_validity.flow.value if meas is not None else "UNINITIALIZED",
                    "power_kw": meas.electrical_telemetry.pump_power_kw if (meas and meas.electrical_telemetry) else None,
                }
            )
        return out

    def step_once(self) -> bool:
        """Advance exactly one simulation step and propagate strictly sanitized Layer B->C->D."""
        if not self.session.clock.has_next():
            return False
        self.ensure_ml_and_fingerprints()
        tf, _ = self.session.step()  # GroundTruthSnapshot intentionally discarded from operational pipeline
        # Sync pending manual override indicators once observable flow reflects the active step timestamp
        for w_id in list(self._ui_pump_overrides):
            meas = tf.measurements.get(w_id)
            ov = self._ui_pump_overrides[w_id]
            if tf.timestamp_days > float(ov["applied_at_sim_time_days"]) + 1e-12 and meas is not None:
                if meas.channel_validity.flow == ChannelStatus.VALID and meas.registered_pumping_rate_m3_per_day is not None:
                    self._ui_pump_overrides[w_id]["is_on"] = meas.registered_pumping_rate_m3_per_day > 0.5

        feats = self.feature_pipeline.process_frame(tf)
        res = self.residual_engine.evaluate_step(tf, features=feats)
        recon_wells = [w.model_copy(deep=True) for w in self.residual_engine.get_reconstructed_well_configs()]

        rec_map: dict[str, RecoveryAssessment] = {}
        det_map: dict[str, DetectionOutput] = {}
        for pt_id in res.points:
            rec_pt = self.recovery_monitor.assess(
                tf.timestamp_days,
                feats.get(pt_id),
                res.points.get(pt_id),
                recon_wells,
            )
            det_pt = self.detector.detect_step(pt_id, res, feats, recovery=rec_pt)
            rec_map[pt_id] = rec_pt
            det_map[pt_id] = det_pt

        mpz_map = self.multi_pz_assessor.evaluate_step(tf, res, det_map)
        ev_snaps = self.event_segmenter.process_step(tf, feats, res, det_map, rec_map, mpz_map)
        if not self.session.clock.has_next():
            self.event_segmenter.finalize()

        max_hist = self.config.max_history_frames
        self.telemetry_frames.append(tf)
        self.feature_frames.append(feats)
        self.residual_frames.append(res)
        self.recovery_frames.append(rec_map)
        self.detection_frames.append(det_map)
        self.multi_pz_frames.append(mpz_map)
        self.event_snapshots.append(ev_snaps)
        self.reconstructed_well_history.append(recon_wells)

        if len(self.telemetry_frames) > max_hist:
            self.telemetry_frames.pop(0)
            self.feature_frames.pop(0)
            self.residual_frames.pop(0)
            self.recovery_frames.pop(0)
            self.detection_frames.pop(0)
            self.multi_pz_frames.pop(0)
            self.event_snapshots.pop(0)
            self.reconstructed_well_history.pop(0)
        return True

    def finalize_events(self) -> list[OperationalEventSegment]:
        return self.event_segmenter.finalize()

    def get_operational_events(
        self, aquifer_id: str | None = None, include_milestones: bool = True
    ) -> list[OperationalEventSegment]:
        return self.event_segmenter.get_events(aquifer_id=aquifer_id, include_milestones=include_milestones)

    def generate_operational_event_report(self, event_id: str) -> OperationalEventReport:
        """Build strictly observable OperationalEventReport for `event_id` (zero Layer A truth)."""
        target = next((e for e in self.event_segmenter.get_events() if e.event_id == event_id), None)
        if target is None:
            raise KeyError(f"Unknown operational event_id: {event_id!r}")
        t_gen = self.telemetry_frames[-1].timestamp_days if self.telemetry_frames else 0.0
        return build_operational_event_report(
            context=self.observable_context,
            scenario_id=self.scenario_id,
            segment=target,
            telemetry_frames=self.telemetry_frames,
            residual_frames=self.residual_frames,
            detection_frames=self.detection_frames,
            generated_at_sim_time_days=t_gen,
        )

    def step_n(self, n_steps: int) -> int:
        self.is_paused = False
        done = 0
        for _ in range(int(n_steps)):
            if not self.step_once():
                break
            done += 1
        return done

    def run_complete(self) -> int:
        self.is_paused = False
        done = 0
        while self.step_once():
            done += 1
        return done

    def get_3d_field(
        self,
        step_index: int,
        mode: Literal["operational", "simulation_truth"],
    ) -> HydraulicFieldSnapshot | None:
        """Return 3D field for the requested mode.

        Operational Mode computes expected potentiometric field solely from monitored reconstructed flow.
        Simulation Truth Mode returns privileged Layer A HydraulicFieldSnapshot (for inspection tab only).
        """
        if not self.telemetry_frames:
            return None

        if mode == "simulation_truth":
            return self.session.get_hydraulic_field(step_index)

        if step_index in self.operational_field_cache:
            return self.operational_field_cache[step_index]

        for idx, tf in enumerate(self.telemetry_frames):
            if tf.step_index == step_index:
                op_field = evaluate_operational_hydraulic_field(
                    self.observable_context,
                    self.reconstructed_well_history[idx],
                    tf.timestamp_days,
                    tf.step_index,
                )
                if len(self.operational_field_cache) > 64:
                    self.operational_field_cache.clear()
                self.operational_field_cache[step_index] = op_field
                return op_field
        return None

    def compute_post_hoc_evaluation(self, point_id: str | None = None):
        """Layer E post-hoc comparison computed strictly on demand for Evaluation & Reporting view."""
        pt = point_id or self.selected_point_id
        gt = self.session.get_ground_truth_history()
        dets = [d[pt] for d in self.detection_frames if pt in d]
        if not dets or len(dets) != len(gt):
            return None, None
        return evaluate_detection_run(pt, dets, gt), benchmark_methods_dataframe(pt, dets, gt)


def get_or_init_controller(session_state: dict) -> DigitalTwinController:
    """Retrieve or initialize singleton DigitalTwinController in Streamlit session_state."""
    key = "aquatrace_controller"
    if key not in session_state or not isinstance(session_state[key], DigitalTwinController):
        cfg = load_scenario("S02")
        ctrl = DigitalTwinController(config=cfg, scenario_id=cfg.scenario_id)
        session_state[key] = ctrl
    return session_state[key]
