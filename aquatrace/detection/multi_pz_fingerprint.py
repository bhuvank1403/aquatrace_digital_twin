"""Deterministic multi-piezometer response fingerprint assessment (Layers B-D strictly)."""

from __future__ import annotations

import math

import numpy as np

from aquatrace.schemas.detection import (
    AquiferMultiPiezometerResponse,
    DetectionOutput,
    DetectionState,
    ExpectedResponseStatus,
    HydraulicResidualFrame,
    PiezometerFingerprintAssessment,
    SpatialConsistencyKind,
)
from aquatrace.schemas.ground_truth import GroundTruthSnapshot, HydraulicFieldSnapshot
from aquatrace.schemas.simulation import ObservableSimulationContext, SimulationConfig
from aquatrace.schemas.telemetry import ChannelStatus, TelemetryFrame


class MultiPiezometerFingerprintAssessor:
    """Evaluates aquifer-scoped multi-piezometer consistency against expected registered response.

    Never accesses Layer A hidden ground truth and never performs inverse source localization
    or hidden pumping-rate estimation from sparse piezometers.
    """

    def __init__(self, context: ObservableSimulationContext) -> None:
        if not isinstance(context, ObservableSimulationContext):
            raise TypeError(
                "MultiPiezometerFingerprintAssessor requires ObservableSimulationContext; "
                f"rejected {type(context).__name__}."
            )
        self.context = context.model_copy(deep=True)
        default_aq = self.context.aquifer.default_aquifer_id
        self._aquifer_ids = [aq.aquifer_id for aq in self.context.aquifer.get_solved_aquifers()]
        self._wells_by_aq: dict[str, list[str]] = {aq_id: [] for aq_id in self._aquifer_ids}
        for w in self.context.monitored_wells:
            w_aq = w.aquifer_layer_id or default_aq
            self._wells_by_aq.setdefault(w_aq, []).append(w.well_id)

        self._pzs_by_aq: dict[str, list[str]] = {aq_id: [] for aq_id in self._aquifer_ids}
        for p in self.context.piezometers:
            p_aq = p.aquifer_layer_id or default_aq
            self._pzs_by_aq.setdefault(p_aq, []).append(p.piezometer_id)

    def evaluate_step(
        self,
        telemetry_frame: TelemetryFrame,
        residual_frame: HydraulicResidualFrame,
        detection_map: dict[str, DetectionOutput],
    ) -> dict[str, AquiferMultiPiezometerResponse]:
        for obj in (telemetry_frame, residual_frame):
            if isinstance(obj, (GroundTruthSnapshot, HydraulicFieldSnapshot, SimulationConfig)):
                raise TypeError(f"Forbidden Layer A object passed to MultiPiezometerFingerprintAssessor: {type(obj).__name__}")
        if not isinstance(telemetry_frame, TelemetryFrame):
            raise TypeError(f"Expected TelemetryFrame, got {type(telemetry_frame).__name__}.")
        if not isinstance(residual_frame, HydraulicResidualFrame):
            raise TypeError(f"Expected HydraulicResidualFrame, got {type(residual_frame).__name__}.")

        t = float(telemetry_frame.timestamp_days)
        step_idx = int(telemetry_frame.step_index)
        out: dict[str, AquiferMultiPiezometerResponse] = {}

        for aq_id in self._aquifer_ids:
            reg_wells = list(self._wells_by_aq.get(aq_id, []))
            pz_ids = list(self._pzs_by_aq.get(aq_id, []))

            per_pz: dict[str, PiezometerFingerprintAssessment] = {}
            valid_pzs: list[str] = []
            affected_pzs: list[str] = []
            unaffected_pzs: list[str] = []
            faulted_pzs: list[str] = []

            obs_dd_vec: list[float] = []
            exp_dd_vec: list[float] = []
            valid_residuals: list[float] = []
            valid_sigmas: list[float] = []
            valid_z_scores: list[float] = []

            for pz_id in pz_ids:
                meas = telemetry_frame.measurements.get(pz_id)
                rp = residual_frame.points.get(pz_id)
                det = detection_map.get(pz_id)

                wl_st = meas.channel_validity.water_level.value if meas is not None else ChannelStatus.NOT_SAMPLED.value
                res_st = rp.status.value if rp is not None else "MISSING"

                sensor_fault = (
                    wl_st in (ChannelStatus.MISSING.value, ChannelStatus.NOT_SAMPLED.value)
                    or rp is None
                    or not rp.residual_available
                    or not rp.uncertainty_available
                    or bool(rp.observable_frozen_suspected)
                    or (det is not None and det.state in (DetectionState.SENSOR_FAULT, DetectionState.INSUFFICIENT_EVIDENCE))
                )

                obs_dd = rp.observed_drawdown_m if (rp is not None and not sensor_fault) else None
                exp_dd = rp.expected_drawdown_m if rp is not None else None
                r_head = rp.head_residual_m if (rp is not None and not sensor_fault) else None
                sig_r = rp.residual_uncertainty_m if (rp is not None and not sensor_fault) else None

                phys_z = None
                if r_head is not None and sig_r is not None:
                    phys_z = float(r_head) / max(1e-6, float(sig_r))

                ratio = None
                if obs_dd is not None and exp_dd is not None and exp_dd > 0.05:
                    ratio = float(obs_dd) / max(0.10, float(exp_dd))

                exceeds = phys_z is not None and phys_z >= 3.0
                persisting = det is not None and det.state in (
                    DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN,
                    DetectionState.RECOVERY_DEVIATION,
                )

                per_pz[pz_id] = PiezometerFingerprintAssessment(
                    piezometer_id=pz_id,
                    aquifer_layer_id=aq_id,
                    water_level_status=wl_st,
                    residual_status=res_st,
                    observed_drawdown_m=obs_dd,
                    expected_drawdown_m=exp_dd,
                    head_residual_m=r_head,
                    residual_uncertainty_m=sig_r,
                    physics_z_score=round(phys_z, 4) if phys_z is not None else None,
                    normalized_compliance_ratio=round(ratio, 4) if ratio is not None else None,
                    is_exceeding_3sigma=exceeds,
                    is_persisting_anomaly=persisting,
                    has_sensor_fault=sensor_fault,
                )

                if sensor_fault:
                    faulted_pzs.append(pz_id)
                else:
                    valid_pzs.append(pz_id)
                    assert r_head is not None and sig_r is not None and phys_z is not None
                    valid_residuals.append(float(r_head))
                    valid_sigmas.append(float(sig_r))
                    valid_z_scores.append(float(phys_z))
                    if obs_dd is not None and exp_dd is not None:
                        obs_dd_vec.append(float(obs_dd))
                        exp_dd_vec.append(float(exp_dd))
                    if persisting or exceeds:
                        affected_pzs.append(pz_id)
                    else:
                        unaffected_pzs.append(pz_id)

            cos_sim = None
            if len(obs_dd_vec) >= 2:
                v_obs = np.asarray(obs_dd_vec, dtype=np.float64)
                v_exp = np.asarray(exp_dd_vec, dtype=np.float64)
                n_obs = float(np.linalg.norm(v_obs))
                n_exp = float(np.linalg.norm(v_exp))
                if n_obs > 0.05 and n_exp > 0.05:
                    cos_sim = float(np.clip(np.dot(v_obs, v_exp) / (n_obs * n_exp), -1.0, 1.0))

            any_flow_fault = any(
                rp is not None
                and (
                    rp.status in (ExpectedResponseStatus.UNAVAILABLE_MISSING_FLOW, ExpectedResponseStatus.UNAVAILABLE_FLOW_GAP)
                    or rp.flow_electrical_conflict_detected
                )
                for rp in (residual_frame.points.get(p) for p in pz_ids)
            )
            any_explicit_wl_fault = any(
                (det is not None and det.state == DetectionState.SENSOR_FAULT)
                or (residual_frame.points.get(p) is not None and residual_frame.points[p].observable_frozen_suspected)
                for p in pz_ids
            )

            has_contradictory_neg = (
                len(valid_pzs) >= 2
                and bool(affected_pzs)
                and any(z <= -2.5 and r <= -0.10 for z, r in zip(valid_z_scores, valid_residuals))
            )

            consistency: SpatialConsistencyKind
            if not valid_pzs:
                consistency = "FAULT_DOMINATED" if (any_explicit_wl_fault or any_flow_fault or faulted_pzs) else "INSUFFICIENT_COVERAGE"
                interp = f"No valid piezometer residual coverage currently available in aquifer '{aq_id}'."
            elif has_contradictory_neg:
                consistency = "CONTRADICTORY_MULTI_PZ_RESPONSE"
                interp = (
                    f"Contradictory multi-piezometer residuals in '{aq_id}' "
                    f"(positive excess at {', '.join(affected_pzs)} alongside strong negative residual "
                    f"{min(valid_residuals):+.3f} m); inconsistent with a single homogeneous drawdown stress."
                )
            elif len(affected_pzs) >= 2:
                spread = max(valid_residuals) - min(valid_residuals)
                sig_floor = max(0.05, 1.5 * max(valid_sigmas))
                if min(valid_residuals) > 0.0 and spread <= sig_floor:
                    consistency = "SPATIALLY_UNIFORM_OFFSET"
                    interp = (
                        f"All {len(affected_pzs)} affected piezometers shifted uniformly ({min(valid_residuals):+.3f} to "
                        f"{max(valid_residuals):+.3f} m), indistinguishable from background trend, prior offset, or distant stress."
                    )
                else:
                    consistency = "COHERENT_MULTI_PZ_EXCESS"
                    interp = (
                        f"Coherent spatially differentiated excess drawdown across {len(affected_pzs)} piezometers in '{aq_id}' "
                        f"({', '.join(affected_pzs)}); consistent with localized unobserved hydraulic stress, drift, or T/S mismatch."
                    )
            elif len(affected_pzs) == 1:
                consistency = "SINGLE_PZ_ISOLATED_ANOMALY"
                unaff_note = (
                    f" while {', '.join(unaffected_pzs)} remain within uncertainty"
                    if unaffected_pzs
                    else " (single-piezometer coverage in this aquifer)"
                )
                interp = (
                    f"Single-piezometer positive residual exceeding threshold at {affected_pzs[0]}{unaff_note}; "
                    "isolated sensor drift/bias cannot be ruled out without multi-piezometer corroboration."
                )
            elif any_explicit_wl_fault or any_flow_fault or len(faulted_pzs) > 0:
                consistency = "FAULT_DOMINATED"
                interp = (
                    f"Sensor fault or missing telemetry on {', '.join(faulted_pzs) or aq_id}; "
                    f"remaining valid piezometers ({', '.join(unaffected_pzs) or 'none'}) match registered expectations."
                )
            else:
                consistency = "CONSISTENT_WITH_REGISTERED"
                interp = (
                    f"All {len(valid_pzs)} valid piezometers in '{aq_id}' match registered confined-aquifer "
                    "expectations within uncertainty bounds."
                )

            out[aq_id] = AquiferMultiPiezometerResponse(
                timestamp_days=t,
                step_index=step_idx,
                aquifer_id=aq_id,
                registered_wells_in_aquifer=reg_wells,
                connected_piezometers=pz_ids,
                valid_piezometers=valid_pzs,
                affected_piezometers=affected_pzs,
                unaffected_piezometers=unaffected_pzs,
                faulted_or_missing_piezometers=faulted_pzs,
                per_piezometer=per_pz,
                mean_head_residual_m=round(float(sum(valid_residuals) / len(valid_residuals)), 4)
                if valid_residuals
                else None,
                max_head_residual_m=round(float(max(valid_residuals)), 4) if valid_residuals else None,
                max_z_score=round(float(max(valid_z_scores)), 4) if valid_z_scores else None,
                spatial_cosine_similarity=round(cos_sim, 4) if cos_sim is not None else None,
                spatial_consistency=consistency,
                sensor_vs_aquifer_interpretation=interp,
                limitations=[
                    "Sparse piezometer residuals cannot uniquely invert unknown well coordinates or hidden flow rates (hydraulic equifinality).",
                    "Evaluates strictly connected aquifer wells assuming idealized confined non-leaky Theis behavior.",
                ],
            )
        return out
