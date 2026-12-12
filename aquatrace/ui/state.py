"""Streamlit session state controller decoupling deterministic simulation from UI reruns."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from aquatrace.detection.expected_response import ExpectedHydraulicResponseEngine
from aquatrace.detection.fingerprinting import FingerprintEngine
from aquatrace.detection.hybrid_detector import HybridAnomalyDetector
from aquatrace.detection.ml_models import (
    MIN_ML_TRAINING_SAMPLES,
    AnomalyModelBundle,
    generate_varied_normal_episodes,
    split_episodes_train_val_test,
)
from aquatrace.detection.recovery_monitor import RecoveryMonitor
from aquatrace.evaluation.metrics import benchmark_methods_dataframe, evaluate_detection_run
from aquatrace.features.pipeline import CausalFeaturePipeline
from aquatrace.scenarios.loader import load_scenario
from aquatrace.schemas.detection import DetectionOutput, HydraulicResidualFrame, RecoveryAssessment
from aquatrace.schemas.ground_truth import HydraulicFieldSnapshot
from aquatrace.schemas.simulation import ObservableSimulationContext, SimulationConfig
from aquatrace.schemas.telemetry import CausalFeatureSet, TelemetryFrame
from aquatrace.schemas.wells import WellConfig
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
    anomaly_models: AnomalyModelBundle | None = field(default=None)

    telemetry_frames: list[TelemetryFrame] = field(default_factory=list)
    feature_frames: list[dict[str, CausalFeatureSet]] = field(default_factory=list)
    residual_frames: list[HydraulicResidualFrame] = field(default_factory=list)
    detection_frames: list[dict[str, DetectionOutput]] = field(default_factory=list)
    recovery_frames: list[dict[str, RecoveryAssessment]] = field(default_factory=list)
    reconstructed_well_history: list[list[WellConfig]] = field(default_factory=list)
    operational_field_cache: dict[int, HydraulicFieldSnapshot] = field(default_factory=dict)

    selected_point_id: str = field(init=False)
    is_paused: bool = False
    ml_status: str = "UNINITIALIZED"
    _ml_trained_for_signature: tuple | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        self._init_run(self.config, fit_ml=False)

    def _context_signature(self, ctx: ObservableSimulationContext) -> tuple:
        return (
            round(float(ctx.aquifer.transmissivity_m2_per_day), 6),
            round(float(ctx.aquifer.storativity), 8),
            round(float(ctx.aquifer.initial_head_m), 4),
            round(float(ctx.aquifer.thickness_m), 6),
            ctx.aquifer.effective_porosity,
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
                    w.flow_sampling_interval_days,
                )
                for w in ctx.monitored_wells
            ),
            tuple(
                (
                    p.piezometer_id,
                    round(float(p.x_m), 6),
                    round(float(p.y_m), 6),
                    round(float(p.sampling_interval_days), 8),
                )
                for p in ctx.piezometers
            ),
        )

    def ensure_ml_and_fingerprints(self) -> None:
        """Fit unsupervised IsolationForest & fingerprints safely on episode-split normal data.

        Never fabricates samples or treats an untrained model as trained when coarse timesteps
        or short durations yield fewer than `MIN_ML_TRAINING_SAMPLES` valid causal vectors.
        """
        sig = self._context_signature(self.observable_context)
        if self._ml_trained_for_signature == sig and self.ml_status != "UNINITIALIZED":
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
        self.reconstructed_well_history = []
        self.operational_field_cache = {}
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
        self.telemetry_frames.clear()
        self.feature_frames.clear()
        self.residual_frames.clear()
        self.detection_frames.clear()
        self.recovery_frames.clear()
        self.reconstructed_well_history.clear()
        self.operational_field_cache.clear()
        self.is_paused = False

    def step_once(self) -> bool:
        """Advance exactly one simulation step and propagate strictly sanitized Layer B->C->D."""
        if not self.session.clock.has_next():
            return False
        self.ensure_ml_and_fingerprints()
        tf, _ = self.session.step()  # GroundTruthSnapshot intentionally discarded from operational pipeline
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

        max_hist = self.config.max_history_frames
        self.telemetry_frames.append(tf)
        self.feature_frames.append(feats)
        self.residual_frames.append(res)
        self.recovery_frames.append(rec_map)
        self.detection_frames.append(det_map)
        self.reconstructed_well_history.append(recon_wells)

        if len(self.telemetry_frames) > max_hist:
            self.telemetry_frames.pop(0)
            self.feature_frames.pop(0)
            self.residual_frames.pop(0)
            self.recovery_frames.pop(0)
            self.detection_frames.pop(0)
            self.reconstructed_well_history.pop(0)
        return True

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
