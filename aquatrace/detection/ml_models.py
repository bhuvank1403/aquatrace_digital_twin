"""Unsupervised ML (Isolation Forest) & Robust Statistical anomaly comparison on episode splits."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np
from pydantic import BaseModel, ConfigDict, Field
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from aquatrace.detection.expected_response import ExpectedHydraulicResponseEngine
from aquatrace.features.pipeline import CausalFeaturePipeline
from aquatrace.schemas.aquifer import AquiferConfig, PrescribedBackgroundTrend
from aquatrace.schemas.detection import HydraulicResidualFrame
from aquatrace.schemas.simulation import ObservableSimulationContext, SimulationConfig
from aquatrace.schemas.telemetry import CausalFeatureSet
from aquatrace.schemas.wells import PumpingStepEvent, VirtualSensorConfig, WellConfig
from aquatrace.simulation.engine import SimulationSession
from aquatrace.simulation.observable import extract_observable_inputs

MIN_ML_TRAINING_SAMPLES = 20

FEATURE_NAMES_V1: tuple[str, ...] = (
    "standardized_head_residual",
    "standardized_rolling_residual_mean",
    "standardized_residual_innovation",
    "standardized_rolling_residual_std",
    "drawdown_m",
    "standardized_drawdown_innovation",
    "standardized_noise_ratio",
)


class MLModelMetadata(BaseModel):
    """Explicit feature-schema, episode-group split, and threshold tracking metadata."""

    model_config = ConfigDict(extra="forbid")

    model_version: str = "iforest-v2"
    feature_schema: list[str] = Field(default_factory=lambda: list(FEATURE_NAMES_V1))
    training_seed: int
    n_train_episodes: int
    n_val_episodes: int = 0
    n_train_samples: int
    episode_group_ids: list[str]
    val_group_ids: list[str] = Field(default_factory=list)
    contamination: float
    iforest_threshold: float
    threshold_calibration_method: str = "val_block_bootstrap_q96"
    robust_stat_mad_scale: float
    robust_stat_median: float


@dataclass
class EpisodeArtifact:
    episode_id: str
    group_id: str
    has_unregistered_extraction: bool
    anomaly_onset_days: float | None
    context: ObservableSimulationContext
    feature_frames: list[dict[str, CausalFeatureSet]]
    residual_frames: list[HydraulicResidualFrame]
    target_point_id: str


def extract_ml_feature_vector(
    feature_set: CausalFeatureSet | None,
    residual_point,
) -> tuple[list[float] | None, bool]:
    """Assemble strictly causal observable ML feature vector (returns None when required inputs missing)."""
    if feature_set is None or residual_point is None:
        return None, False
    if not residual_point.residual_available or not residual_point.uncertainty_available:
        return None, False

    raw_vals = [
        residual_point.head_residual_m,
        residual_point.rolling_residual_mean_m,
        residual_point.residual_rate_m_per_day,
        residual_point.rolling_residual_std_m,
        feature_set.features.get("drawdown_m"),
        feature_set.features.get("drawdown_rate_m_per_day"),
        feature_set.features.get("detrended_noise_std_m"),
        residual_point.residual_uncertainty_m,
    ]
    if any(v is None or not math.isfinite(float(v)) for v in raw_vals):
        return None, False

    r_head = float(raw_vals[0])  # type: ignore[arg-type]
    r_mean = float(raw_vals[1])  # type: ignore[arg-type]
    r_rate = float(raw_vals[2])  # type: ignore[arg-type]
    r_std = float(raw_vals[3])  # type: ignore[arg-type]
    dd_m = float(raw_vals[4])  # type: ignore[arg-type]
    dd_rate = float(raw_vals[5])  # type: ignore[arg-type]
    det_noise = float(raw_vals[6])  # type: ignore[arg-type]
    sigma_r = max(1e-4, float(raw_vals[7]))  # type: ignore[arg-type]
    dt = max(1e-4, float(feature_set.coverage_metadata.sampling_interval_days))
    return [
        r_head / sigma_r,
        r_mean / sigma_r,
        (r_rate * dt) / sigma_r,
        r_std / sigma_r,
        dd_m,
        (dd_rate * dt) / sigma_r,
        min(2.0, det_noise / sigma_r),
    ], True


def generate_varied_normal_episodes(
    base_context: ObservableSimulationContext,
    base_seed: int = 1000,
    n_episodes: int = 30,
    step_days: float = 0.025,
) -> list[EpisodeArtifact]:
    """Generate diverse normal operating episodes across rates, recovery, aquifer uncertainty, noise & mild trends.

    Priors mirror plausible uncertainty envelopes (T +-18%, S +-25%, pz noise 0.003-0.055 m,
    mild natural background variation <= 0.035 m/d) stratified across independent 2-episode groups
    for low-variance, zero-leakage train/validation/test splits.
    """
    episodes: list[EpisodeArtifact] = []
    if not base_context.monitored_wells or not base_context.piezometers:
        return episodes

    rng = np.random.default_rng(base_seed)
    pz = base_context.piezometers[0]
    dur = min(2.0, float(base_context.duration_days))
    eff_dt = float(step_days)
    if eff_dt > dur:
        return episodes

    rate_palette = [0.0, 90.0, 150.0, 210.0, 280.0, 340.0]
    noise_bands = [(0.003, 0.015), (0.015, 0.035), (0.035, 0.055)]
    order = rng.permutation(n_episodes)

    for raw_i in range(n_episodes):
        i = int(order[raw_i])
        ep_seed = int(base_seed + raw_i * 37)
        rate = float(rate_palette[i % len(rate_palette)])
        lo_t = min(0.05, 0.1 * dur)
        hi_t = max(lo_t + 1e-6, min(0.35, 0.4 * dur))
        t_start = float(rng.uniform(lo_t, hi_t)) if rate > 0.0 else 0.0
        include_stop = bool(i % 3 == 2 and rate > 0.0)
        sched = [PumpingStepEvent(time_days=t_start, rate_m3_per_day=rate)] if rate > 0.0 else []
        if include_stop:
            t_stop = max(t_start + 0.1 * dur, min(dur * 0.7, t_start + 0.7))
            if t_stop < dur:
                sched.append(PumpingStepEvent(time_days=t_stop, rate_m3_per_day=0.0))

        # Balanced physical uncertainty coverage across groups
        t_jit = base_context.aquifer.transmissivity_m2_per_day * float(rng.uniform(0.82, 1.18))
        s_jit = min(0.95, max(1e-6, base_context.aquifer.storativity * float(rng.uniform(0.75, 1.25))))
        n_lo, n_hi = noise_bands[i % len(noise_bands)]
        pz_noise = float(rng.uniform(n_lo, n_hi))
        bg_rate = float(rng.uniform(-0.035, 0.035)) if (i % 4 == 1) else 0.0
        bg_trend = PrescribedBackgroundTrend(
            mode="linear" if abs(bg_rate) > 1e-6 else "none",
            linear_rate_m_per_day=bg_rate,
        )

        lo_w = min(0.1, 0.1 * dur)
        hi_w = max(lo_w + 1e-6, min(0.5, 0.5 * dur))
        ep_wells: list[WellConfig] = []
        for w_idx, w_view in enumerate(base_context.monitored_wells):
            w_sched = (
                sched
                if w_idx == 0
                else (
                    [
                        PumpingStepEvent(
                            time_days=float(rng.uniform(lo_w, hi_w)),
                            rate_m3_per_day=float(rng.choice([0.0, 120.0, 200.0])),
                        )
                    ]
                    if i % 2 == 1
                    else []
                )
            )
            ep_wells.append(
                WellConfig(
                    well_id=w_view.well_id,
                    label=w_view.label,
                    role="registered",
                    monitored=True,
                    x_m=w_view.x_m,
                    y_m=w_view.y_m,
                    effective_radius_m=w_view.effective_radius_m,
                    reference_elevation_m=w_view.reference_elevation_m,
                    schedule=w_sched,
                    flow_sensor=VirtualSensorConfig(noise_std=0.5, precision_decimals=2, zero_cutoff=1.0),
                )
            )

        cfg = SimulationConfig(
            scenario_id=f"NORM_{i:02d}",
            name=f"Synthetic Normal Episode {i}",
            random_seed=ep_seed,
            duration_days=dur,
            timestep_days=eff_dt,
            aquifer=AquiferConfig(
                transmissivity_m2_per_day=t_jit,
                storativity=s_jit,
                initial_head_m=base_context.aquifer.initial_head_m,
                thickness_m=base_context.aquifer.thickness_m,
            ),
            grid=base_context.grid.model_copy(deep=True),
            background_trend=bg_trend,
            wells=ep_wells,
            piezometers=[
                {
                    "piezometer_id": p_view.piezometer_id,
                    "label": p_view.label,
                    "x_m": p_view.x_m,
                    "y_m": p_view.y_m,
                    "observation_depth_m": p_view.observation_depth_m,
                    "reference_elevation_m": p_view.reference_elevation_m,
                    "faults": {"noise_std": pz_noise, "precision_decimals": 3},
                }
                for p_view in base_context.piezometers
            ],
            baseline_mode=base_context.baseline_mode,
            measured_baseline_window_days=base_context.measured_baseline_window_days,
        )
        sim = SimulationSession(cfg)
        sim.run_all()
        bundle = extract_observable_inputs(sim)
        det_ctx = base_context.model_copy(update={"duration_days": dur, "timestep_days": eff_dt})
        feats = CausalFeaturePipeline(det_ctx).process_bundle(bundle)
        ress = ExpectedHydraulicResponseEngine(det_ctx).evaluate_bundle(bundle, feature_frames=feats)
        episodes.append(
            EpisodeArtifact(
                episode_id=f"NORM_{raw_i:02d}",
                group_id=f"norm_group_{raw_i // 2}",
                has_unregistered_extraction=False,
                anomaly_onset_days=None,
                context=det_ctx,
                feature_frames=feats,
                residual_frames=ress,
                target_point_id=pz.piezometer_id,
            )
        )
    return episodes


def split_episodes_by_group(
    episodes: Sequence[EpisodeArtifact],
    train_fraction: float = 0.7,
    seed: int = 42,
) -> tuple[list[EpisodeArtifact], list[EpisodeArtifact]]:
    """Split complete episodes strictly by `group_id` so related runs never straddle train/test."""
    groups = sorted({ep.group_id for ep in episodes})
    if len(groups) <= 1:
        n_tr = max(1, int(round(len(episodes) * train_fraction)))
        return list(episodes[:n_tr]), list(episodes[n_tr:])

    rng = np.random.default_rng(seed)
    shuffled = list(groups)
    rng.shuffle(shuffled)
    n_train_g = max(1, min(len(shuffled) - 1, int(round(len(shuffled) * train_fraction))))
    train_groups = set(shuffled[:n_train_g])
    train_eps = [ep for ep in episodes if ep.group_id in train_groups]
    test_eps = [ep for ep in episodes if ep.group_id not in train_groups]
    return train_eps, test_eps


def split_episodes_train_val_test(
    episodes: Sequence[EpisodeArtifact],
    seed: int = 42,
) -> tuple[list[EpisodeArtifact], list[EpisodeArtifact], list[EpisodeArtifact]]:
    """Three-way disjoint episode-group split (train / validation / held-out test)."""
    groups = sorted({ep.group_id for ep in episodes})
    if len(groups) < 3:
        tr, te = split_episodes_by_group(episodes, train_fraction=0.7, seed=seed)
        return tr, [], te

    rng = np.random.default_rng(seed)
    shuffled = list(groups)
    rng.shuffle(shuffled)
    n_g = len(shuffled)
    n_test = max(1, n_g // 5)
    n_val = max(1, (n_g + 1) // 4)
    if (n_g - n_val - n_test) < 1:
        n_val = max(1, n_g // 5)
    n_train = max(1, n_g - n_val - n_test)
    tr_g = set(shuffled[:n_train])
    val_g = set(shuffled[n_train : n_train + n_val])
    te_g = set(shuffled[n_train + n_val :])
    return (
        [ep for ep in episodes if ep.group_id in tr_g],
        [ep for ep in episodes if ep.group_id in val_g],
        [ep for ep in episodes if ep.group_id in te_g],
    )


def _collect_episode_vectors(episodes: Sequence[EpisodeArtifact]) -> tuple[list[list[float]], list[float], set[str]]:
    rows: list[list[float]] = []
    raw_residuals: list[float] = []
    group_ids: set[str] = set()
    for ep in episodes:
        if ep.has_unregistered_extraction:
            raise ValueError("Unsupervised normal training/validation must never include anomaly episodes.")
        group_ids.add(ep.group_id)
        pt_id = ep.target_point_id
        for f_map, r_frame in zip(ep.feature_frames, ep.residual_frames):
            r_pt = r_frame.points.get(pt_id)
            vec, ok = extract_ml_feature_vector(f_map.get(pt_id), r_pt)
            if ok and vec is not None and r_pt is not None and r_pt.head_residual_m is not None:
                rows.append(vec)
                raw_residuals.append(float(r_pt.head_residual_m))
    return rows, raw_residuals, group_ids


class AnomalyModelBundle:
    """Container holding training-fitted IsolationForest + Robust Statistical baseline + metadata."""

    def __init__(
        self,
        scaler: StandardScaler,
        iforest: IsolationForest,
        metadata: MLModelMetadata,
    ) -> None:
        self.scaler = scaler
        self.iforest = iforest
        self.metadata = metadata

    @classmethod
    def try_fit_on_training_episodes(
        cls,
        train_episodes: Sequence[EpisodeArtifact],
        val_episodes: Sequence[EpisodeArtifact] = (),
        seed: int = 42,
        contamination: float = 0.02,
        min_samples: int = MIN_ML_TRAINING_SAMPLES,
    ) -> tuple[AnomalyModelBundle | None, str]:
        """Gracefully fit model bundle or return `(None, status_reason)` when samples are insufficient."""
        rows, raw_res, group_ids = _collect_episode_vectors(train_episodes)
        if len(rows) < min_samples:
            return None, f"DEFERRED_INSUFFICIENT_SAMPLES ({len(rows)} < {min_samples})"
        bundle = cls.fit_on_training_episodes(
            train_episodes=train_episodes,
            val_episodes=val_episodes,
            seed=seed,
            contamination=contamination,
            min_samples=min_samples,
        )
        return bundle, f"READY ({bundle.metadata.model_version})"

    @classmethod
    def fit_on_training_episodes(
        cls,
        train_episodes: Sequence[EpisodeArtifact],
        val_episodes: Sequence[EpisodeArtifact] = (),
        seed: int = 42,
        contamination: float = 0.02,
        min_samples: int = MIN_ML_TRAINING_SAMPLES,
    ) -> AnomalyModelBundle:
        """Fit StandardScaler & IsolationForest strictly on training episodes; calibrate threshold on validation."""
        rows, res_values, group_ids = _collect_episode_vectors(train_episodes)
        if len(rows) < min_samples:
            raise ValueError(f"Insufficient valid causal samples for ML training: got {len(rows)}.")

        x_train = np.asarray(rows, dtype=np.float64)
        scaler = StandardScaler()
        x_scaled = scaler.fit_transform(x_train)

        iforest = IsolationForest(
            n_estimators=250,
            max_samples=min(512, len(x_train)),
            contamination=float(contamination),
            random_state=int(seed),
            n_jobs=1,
        )
        iforest.fit(x_scaled)

        # Calibrate anomaly threshold via episode-level block-bootstrap median of q=0.96 on held-out
        # normal validation episodes (accounts for temporal autocorrelation and eliminates single-episode
        # extreme-quantile variance across training seeds without touching test or ground-truth data).
        val_ep_score_lists: list[np.ndarray] = []
        val_groups: set[str] = set()
        val_total_rows = 0
        for vep in val_episodes:
            v_rows, _, v_grps = _collect_episode_vectors([vep])
            val_groups.update(v_grps)
            if v_rows:
                xv = scaler.transform(np.asarray(v_rows, dtype=np.float64))
                val_ep_score_lists.append(-iforest.decision_function(xv))
                val_total_rows += len(v_rows)

        if len(val_ep_score_lists) >= 3 and val_total_rows >= 20:
            rng_cal = np.random.default_rng(int(seed) + 17)
            n_ve = len(val_ep_score_lists)
            boot_qs = [
                float(
                    np.quantile(
                        np.concatenate([val_ep_score_lists[int(idx)] for idx in rng_cal.integers(0, n_ve, size=n_ve)]),
                        0.96,
                    )
                )
                for _ in range(200)
            ]
            if_thresh = float(np.median(boot_qs))
            cal_method = "val_block_bootstrap_q96"
        elif val_total_rows >= 10:
            val_scores = np.concatenate(val_ep_score_lists)
            if_thresh = float(np.quantile(val_scores, 0.96))
            cal_method = "val_pooled_q96"
        else:
            train_scores = -iforest.decision_function(x_scaled)
            if_thresh = float(np.quantile(train_scores, max(0.5, 1.0 - float(contamination))))
            cal_method = "train_fallback_quantile"

        med = float(np.median(res_values))
        mad = float(np.median(np.abs(np.asarray(res_values) - med))) * 1.4826
        mad = max(mad, 0.01)

        sig_src = f"{seed}:{len(train_episodes)}:{len(rows)}:{sorted(group_ids)}".encode("utf-8")
        ver = "iforest-" + hashlib.sha256(sig_src).hexdigest()[:8]

        meta = MLModelMetadata(
            model_version=ver,
            training_seed=int(seed),
            n_train_episodes=len(train_episodes),
            n_val_episodes=len(val_episodes),
            n_train_samples=len(rows),
            episode_group_ids=sorted(group_ids),
            val_group_ids=sorted(val_groups),
            contamination=float(contamination),
            iforest_threshold=if_thresh,
            threshold_calibration_method=cal_method,
            robust_stat_mad_scale=mad,
            robust_stat_median=med,
        )
        return cls(scaler=scaler, iforest=iforest, metadata=meta)

    def score_step(
        self,
        feature_set: CausalFeatureSet | None,
        residual_point,
    ) -> tuple[float | None, bool | None, float | None, bool | None]:
        """Return `(iforest_anomaly_score, iforest_flagged, robust_z, robust_flagged)`."""
        vec, ok = extract_ml_feature_vector(feature_set, residual_point)
        if not ok or vec is None or residual_point.head_residual_m is None:
            return None, None, None, None

        x_s = self.scaler.transform(np.asarray([vec], dtype=np.float64))
        if_score = float(-self.iforest.decision_function(x_s)[0])
        if_flagged = if_score > self.metadata.iforest_threshold

        r_head = float(residual_point.head_residual_m)
        raw_sigma_r = float(residual_point.residual_uncertainty_m) if residual_point.residual_uncertainty_m is not None else 0.0
        sigma_r = max(raw_sigma_r, self.metadata.robust_stat_mad_scale)
        robust_z = (r_head - self.metadata.robust_stat_median) / sigma_r
        robust_flagged = robust_z >= 3.0
        return if_score, if_flagged, robust_z, robust_flagged
