# AQUATRACE — Causal Rule-Based Operational Event Segmentation Specification

**Scope:** Stage 0 Corrections 8 & 10 (Causal Deterministic State Machine Prior to ML Expansion; Simultaneous Pumping, Partial Shutdown, Sensor Faults, Incomplete Recovery, and Ambiguous Residuals)

---

## 1. Architectural Mandate: Rule-Based Segmentation Before ML Expansion

Inspecting [ui/state.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/state.py#L100-L146) and [detection/ml_models.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/ml_models.py#L130) confirms that the Stage 3 `IsolationForest` pipeline is validated strictly on single-piezometer (`piezometers[0]`) episodic training runs. Expanding ML to multi-well/multi-aquifer live ON/OFF controls before establishing a deterministic, inspectable **rule-based event segmenter** would obscure pump-event cause and effect behind opaque outlier scores.

Therefore:
1. **New Layer D Module:** `aquatrace/detection/event_segmenter.py` (`OperationalEventSegmenter`).
2. **Causal & Isolation Guarantees:** Consumes strictly post-step observable outputs (`ObservableSimulationContext`, `TelemetryFrame`, `dict[str, CausalFeatureSet]`, `HydraulicResidualFrame`, `dict[str, DetectionOutput]`, `dict[str, RecoveryAssessment]`). Rejects `SimulationSession`, `SimulationConfig`, `GroundTruthSnapshot`, and `HydraulicFieldSnapshot` with `TypeError`. Never peeks at `t > t_k`.
3. **ML Dependency:** `OperationalEventSegmenter` requires **zero ML dependencies** to emit all 9 event states. Existing `IsolationForest` and `Robust Statistical` scores remain optional corroborating evidence metadata attached inside `DetectionEvidence.method_scores`. Multi-piezometer ML retraining/recalibration is **deferred** until after Stage 3.

---

## 2. Feasibility & Formal Transition Rules for All 9 Candidate Event States

The segmenter maintains an operational **Site-Level (or Per-Aquifer) Event State** plus **Discrete Milestone Markers** (`PUMPING_STARTED`, `PUMPING_STOPPED`) over time:

| State | Supported by Existing Telemetry? | Exact Deterministic Operational Rule (Layers B–D Only) | Edge Cases / Layer A Distinction |
| :--- | :--- | :--- | :--- |
| **`BASELINE`** | **Already supported** | At initial quiescent steps before pumping (`latched_rate == 0` across all monitored wells in aquifer $k$, all valid piezometers in `DetectionState.NORMAL`), or immediately following `EVENT_COMPLETED` cleanup while flows stay `0.0`. | Under `configured_initial_head`, cannot detect an unmonitored well already active since `t = 0` unless its drawdown produces residual exceeding threshold. |
| **`PUMPING_STARTED`** | **Already supported (Registered Wells Only)** | Discrete transition event (emits timestamped marker + opens/switches active pumping segment) whenever any monitored well steps from `latched_rate == 0 → rate > deadband_abs` OR steps significantly upward (`ΔQ > tol`). | Fires **only** for monitored registered wells (`A, B, D`). Never fires when hidden `Borewell C` starts (hidden from Layer B). |
| **`ACTIVE_PUMPING`** | **Already supported** | Ongoing hydraulic regime while `any(latched_rate > 0)` in aquifer $k$ AND all valid piezometers in aquifer $k$ remain `NORMAL` (no active anomaly, fault, or ambiguity). Lists active registered well IDs & rates. | Tracks cumulative multi-well pumping duration cleanly across simultaneous pumping (`A + B`). |
| **`PUMPING_STOPPED`** | **Already supported (Registered Wells Only)** | Discrete transition marker when a monitored well drops `latched_rate > 0 → 0.0` OR steps significantly downward. Distinguishes **Partial Well Shutdown** (`some well still > 0`) vs **Full Aquifer Cessation** (`all wells == 0`). | Cannot detect hidden `Borewell C` shutdown. Partial shutdown keeps site in `ACTIVE_PUMPING` (with unloading note) rather than triggering full-aquifer `RECOVERY`. |
| **`RECOVERY`** | **Requires modification** (per-aquifer grouping + unloading distinction) | Enters continuous recovery segment when **all** monitored wells in aquifer $k$ confirm `0.0` flow after `ACTIVE_PUMPING` AND `RecoveryMonitor.assess()` reports `ACTIVE_RECOVERY` (without `DISTURBED_RECOVERY` / excess residual). | If one registered well (`B`) stops while `A` stays ON, `ExpectedHydraulicResponseEngine` reflects partial recovery smoothly in `H_expected`, while segmenter records `PUMPING_STOPPED (B) — Partial Aquifer Unloading`. |
| **`POSSIBLE_UNEXPLAINED_EXTRACTION`** | **Already supported** | Precedence alert whenever ≥1 valid piezometer on aquifer $k$ enters `DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN` or `RECOVERY_DEVIATION` (`z_phys >= 3.0` sustained for `>= entry_persistence_steps`), assuming no higher-priority outage/frozen fault disables residual evaluation. | Never asserts hidden `Borewell C` identity or illegal extraction; records affected piezometers (`PZ-3`, `PZ-1`), peak `R_head`, uncertainty `σ_R`, and `alternative_explanations`. |
| **`SENSOR_QUALITY_WARNING`** | **Requires modification** (aggregate multi-channel segment rule) | Highest quality-precedence warning whenever any required channel enters `MISSING` (`UNAVAILABLE_MISSING_HEAD`/`FLOW`), `UNAVAILABLE_FLOW_GAP`, `SENSOR_FAULT` (`observable_frozen_suspected`), `EQUIPMENT_ANOMALY` (`flow_electrical_conflict_detected`), `stale_alert`, or high detrended sensor noise / `PARTIAL_EVIDENCE`. | Detects **observable** outages/conflicts/constant streaks only; injected hidden drift/bias ground-truth labels remain strictly inside Layer A. |
| **`AMBIGUOUS_RESPONSE`** | **Requires new implementation** | Fires when observations depart from clean `NORMAL` without meeting confirmed `POSSIBLE_UNEXPLAINED_EXTRACTION` or hard `SENSOR_QUALITY_WARNING`: **(a)** sustained moderate residual (`1.8 <= z_phys < 3.0` for `>= 6` steps); **(b)** `IsolationForest` / `RobustStat` flags while `z_phys < 3.0`; **(c)** only `1` piezometer valid on a multi-PZ aquifer during exceedance; or **(d)** spatially uniform offset across connected piezometers consistent with background drift/trend (`background_trend`). | Distinguishes weak/borderline anomalies & non-identifiable uniform drifts from confident extraction alerts without relying on Layer A truth. |
| **`EVENT_COMPLETED`** | **Requires new implementation** | Deterministic closing event triggered when **(a)** `RECOVERY` reaches `RecoveryPhase.RECOVERED` (`recovery_completeness_pct >= 90%` and `z_phys < 2.2` for release steps), **(b)** an anomaly/ambiguity returns below `release_z_threshold` for `>= release_persistence_steps` and flows return to `0`, or **(c)** `SimulationClock.state == COMPLETED` closes open active segments with `completion_reason = "simulation_end"` (preserving `incomplete_recovery=True` if still recovering). | Operationally, an unexplained drawdown segment closes only when observed head returns within `2.2 σ_R` or when the simulation ends—not immediately when hidden `Borewell C` shuts off internally. |

---

## 3. Priority Hierarchy & Complex Regime Handling (Correction 10)

### 3.1 Precedence Hierarchy at Timestep $t$ (Per Solved Aquifer $k$)

1. **Outage / Severe Sensor Fault (`SENSOR_QUALITY_WARNING`):** All piezometers on aquifer $k$ missing/frozen OR monitored well flow unbridged gap (`UNAVAILABLE_FLOW_GAP`) → open/update `SENSOR_QUALITY_WARNING` and **do NOT emit** `POSSIBLE_UNEXPLAINED_EXTRACTION` on missing data.
2. **Confirmed Persistent Stress (`POSSIBLE_UNEXPLAINED_EXTRACTION`):** ≥1 valid piezometer reaches `DetectionState.POSSIBLE_UNEXPLAINED_DRAWDOWN` / `RECOVERY_DEVIATION` (even if an auxiliary piezometer has partial missingness, provided the triggering piezometer's channels & aquifer flows are valid).
3. **Ambiguous Departure (`AMBIGUOUS_RESPONSE`):** Sub-threshold persistent residual (`1.8 <= z_phys < 3.0`), ML-vs-Physics split, or `FLOW_ELECTRICAL_CONFLICT` with moderate head residual.
4. **Transient Partial Quality Warning (`SENSOR_QUALITY_WARNING`):** Single-channel degradation (e.g., electrical conflict with `NORMAL` residual, single PZ dropout while another PZ operates cleanly, or `PARTIAL_EVIDENCE` flow history).
5. **Hydraulic Operating Regimes:** Instantaneous milestone markers (`PUMPING_STARTED` / `PUMPING_STOPPED`) → sustained regime (`RECOVERY`, `ACTIVE_PUMPING`, `BASELINE`), closed via `EVENT_COMPLETED`.

### 3.2 Explicit Handling Rules for Five Key Operational Challenges

- **Simultaneous Pumping (`A + B` same aquifer; `A + D` across aquifers):** Track active wells per aquifer as a sorted tuple `(well_id, rate)`; when `B` starts while `A` is active, log a `PUMPING_STARTED (borewell_b)` marker without closing the parent `ACTIVE_PUMPING` interval, updating `active_wells` metadata (`["borewell_a", "borewell_b"]`).
- **Partial Pump Shutdown (`B` stops while `A` stays ON):** Emit `PUMPING_STOPPED (borewell_b)` milestone marker with note `"Partial aquifer unloading; borewell_a remains active — site-wide Recovery % deferred"`, update `H_expected` continuously via superposition, and keep regime in `ACTIVE_PUMPING`.
- **Sensor Faults (`MISSING`, `CONSTANT_STREAK`, `FLOW_ELECTRICAL_CONFLICT`):** Segmented as `SENSOR_QUALITY_WARNING`; missing readings remain `None` (gaps preserved in UI); recovery & unexplained extraction assertions abstain while affected channels fail.
- **Incomplete Recovery (`dur` ends early or `s_cess < 0.05 m` or pump restarts):**
  - If pump restarts mid-recovery: emit `PUMPING_STARTED`, close `RECOVERY` with `completion_reason = "interrupted_by_pumping_restart"`.
  - If simulation ends while `RecoveryPhase == ACTIVE_RECOVERY` or `recovery_percentage is None`: close segment with `EVENT_COMPLETED`, setting `incomplete_recovery = True` and `final_recovery_percentage = rec.recovery_percentage` (`None` rendered safely as `"Not computable / Incomplete"`).
- **Ambiguous Residuals:** Never coerce `1.8 <= z_phys < 3.0` into either `NORMAL` or `POSSIBLE_UNEXPLAINED_EXTRACTION`; capture in `AMBIGUOUS_RESPONSE` with explicit evidence scores and competing physical hypotheses (`weak distant stress`, `T/S prior variance`, `prescribed regional trend`, `unflagged drift`).

---

## 4. Requirement Classification Table (Event Segmentation)

| Requirement | Classification | Affected Modules |
| :--- | :--- | :--- |
| Flow step & shutdown detection (`_ObservableWellScheduleTracker`) | **Already supported** | `detection/expected_response.py` |
| Persistence hysteresis (`entry_z=3.0`, `release_z=2.2`, `entry_steps=6`) | **Already supported** | `detection/hybrid_detector.py` |
| Per-aquifer recovery state grouping & partial-shutdown handling | **Requires modification** | `features/recovery_features.py`, `detection/recovery_monitor.py` |
| Online `OperationalEventSegmenter` (9 states + Layer A `TypeError` guards) | **Requires new implementation** | New `detection/event_segmenter.py`, `schemas/detection.py` |
| `AMBIGUOUS_RESPONSE` sub-threshold & multi-PZ disagreement rules | **Requires new implementation** | `detection/event_segmenter.py` |
| Multi-piezometer recalibrated ML expansion beyond Stage 3 `piezometers[0]` | **Deferred** | `detection/ml_models.py` (deferred until post-Stage 3 ML phase) |
