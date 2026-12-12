# AquaTrace Digital Twin — Post-Remediation Independent Verification Audit

**Verdict:** **PASS WITH LIMITATIONS (Not Yet Ready for Unconditional Stage 3 Acceptance)**  
**Audit Mode:** Strictly Read-Only (zero repository source, test, scenario, or configuration modifications)  
**Test Execution:** `.\.venv\Scripts\python.exe -m pytest -v` — **37 passed in 214.53s (0:03:34)**, `0` failed, `0` skipped  
**Recommendation:** Resolve the two newly identified defects (Medium stale deferral signature lock in `DigitalTwinController._context_signature()` and High seed-dependent `IsolationForest` threshold/recall collapse in `AnomalyModelBundle`) before launching a fresh Stage 3 acceptance run. Do **not** declare final project acceptance yet.

---

## 1. Exact Files Inspected

- **Specs & Acceptance Criteria:** [docs/acceptance_criteria.md](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/docs/acceptance_criteria.md), [docs/data_flow_and_isolation.md](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/docs/data_flow_and_isolation.md), [aquatrace/scenarios/presets/S06_unregistered_extraction.json](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/scenarios/presets/S06_unregistered_extraction.json)
- **Hydraulics & Schemas:** [aquatrace/hydraulics/__init__.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/hydraulics/__init__.py), [aquatrace/hydraulics/field.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/hydraulics/field.py), [aquatrace/schemas/simulation.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/schemas/simulation.py), [aquatrace/schemas/detection.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/schemas/detection.py), [aquatrace/schemas/wells.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/schemas/wells.py)
- **Simulation & Features:** [aquatrace/simulation/engine.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/simulation/engine.py), [aquatrace/features/rolling.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/features/rolling.py), [aquatrace/features/pipeline.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/features/pipeline.py)
- **Detection, ML & Evaluation:** [aquatrace/detection/__init__.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/__init__.py), [aquatrace/detection/expected_response.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/expected_response.py), [aquatrace/detection/ml_models.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/ml_models.py), [aquatrace/detection/hybrid_detector.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/hybrid_detector.py), [aquatrace/evaluation/metrics.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/evaluation/metrics.py), [aquatrace/evaluation/exporter.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/evaluation/exporter.py)
- **UI & Orchestration:** [app.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/app.py), [aquatrace/ui/state.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/state.py), [aquatrace/ui/panels.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/panels.py), [aquatrace/ui/plot_3d.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/plot_3d.py)
- **Remediation Claimed Report (not trusted as proof):** [reports/remediation_report.md](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/reports/remediation_report.md)

---

## 2. Repository Integrity & SHA-256 Hashes (Before and After)

Before inspecting or running any audit script, SHA-256 hashes were computed across all **74** repository files (excluding `.venv`, `.git`, `__pycache__`, `.pytest_cache`) and saved externally (`%TEMP%\aquatrace_audit_before_hashes.txt`). After running all independent checks and the full `pytest` suite, hashes were recomputed and matched **74 / 74** (`ADDED=[]`, `REMOVED=[]`, `CHANGED=[]`), verifying zero repository edits prior to authoring this deliverable.

<details>
<summary>Complete SHA-256 Inventory (74/74 identical before &amp; after audit execution)</summary>

```text
5faccf24ec156f7ce2226e21da90adc89590b4899e925ef95d09d851372471f0  .gitignore
7b8e037fa3eb6c51e46e8496c58b464213886c92b13f6cece109e5f87d81427b  app.py
40b8079d35cf39b22ffed12b308f24f306682bd4c6e26bbeeaa19f2aa441ee2d  aquatrace/__init__.py
5d77b29f0c6d49c03ad6ea63dba8fa39cbcd0a00a5efa44eaa1d2be22ef6d7b1  aquatrace/detection/__init__.py
6ffd3fca8b9fbbabff78f19f637baa388634a236d617441dbf95b739c4db2acc  aquatrace/detection/expected_response.py
46d03d6f5b018b687b9ddc7dc29a76ff90c54d08cb3b37e6ba990c27dec710ca  aquatrace/detection/fingerprinting.py
13dd174a54dcce3db5df4fa377e575cd668e8b8433e5897669bcba19aaa7179a  aquatrace/detection/hybrid_detector.py
5868db0101ab7f292427601f3578a37b3344122118c02e689e2b70419175f878  aquatrace/detection/ml_models.py
c2207e6ebf66b5bdbf0b8e8e167a3975f50cc9463035ddfcd8e7cd9d9d0892a8  aquatrace/detection/recovery_monitor.py
63060edd75ebc169559db806bee917d36b8b13acd6d863698f257358a6d71184  aquatrace/detection/uncertainty.py
a0cccf832b6107adc39f639ec3a1a5e33a75041c29c6fc31d13d1a34df19aad4  aquatrace/evaluation/__init__.py
1de4b874aa01d4c57ebe807743828194d9d2bec7c8a39f822397a1ea9e24cb49  aquatrace/evaluation/exporter.py
01d3b05860eeca1a1b7f5ee37a2880b4c8153a9a38b5ff1813fa1908939fd489  aquatrace/evaluation/metrics.py
8395c9eb8a53d89d43565c021377a169d6ea4f6818  aquatrace/features/__init__.py
63ac92d10367a92a258337c0bfacf01fc1f013556d0f104ac5df87fba3c88149  aquatrace/features/hydraulic_features.py
a497535e6f1ff1962324987287b585959d5a3e345bae2d873dd84a9f96d8198b  aquatrace/features/pipeline.py
4d11979d9c2ff3100e166b58c3d3f61d1af420725273e055596f5e5467405932  aquatrace/features/pumping_features.py
064bd8eea17a7f6346c8642a3933c587157c1974431289e457e71c124816f539  aquatrace/features/recovery_features.py
a7c1863aa4348e36cc0d3ea05c80104a9162e7ebea2f512ad1fda6ee1b1558a1  aquatrace/features/rolling.py
27d13893cd48cb972bd5a4e85a7d35acb2946eae6d75cdb713438be3c458e532  aquatrace/hydraulics/__init__.py
e8ad8c6277bdc90d8d197253ddaaa6b8f302e50ae747a4f263add79c1b90c063  aquatrace/hydraulics/field.py
3b7c3f21c3decbfaff535264573e1ac494af93103d87d083ddd955a2292d322a  aquatrace/hydraulics/superposition.py
cb406da524e455a8f867d88d6045b624e58cc38e0db96a0296ed2beff90125ce  aquatrace/hydraulics/theis.py
7b2d743cff54fd186723ace86d5cdf8cb7649feb74b380cc1b8b26aa1145da33  aquatrace/hydraulics/units.py
80fc12892e6f9ef562015fea0ddc467df02f34b17ef0247826855121cf2b710a  aquatrace/scenarios/__init__.py
f89340710d189fbb9175f73d2212decc0f888902332a7bae2eef6c4d631a6c22  aquatrace/scenarios/loader.py
fb195bc1394d235d40ea43493ab6856bd128c4a2e75da3f03df242606ef371cf  aquatrace/scenarios/presets/S01_no_pumping_baseline.json
4ecdbc7f45cc2f14c155965064553b58d3ffb77c96478d93dd3ededfa6fd1485  aquatrace/scenarios/presets/S02_single_registered_pumping.json
0421beabd5972ff0145c39bcbd7d76a3aa96bf04a7f78d06170f47bf80f2095c  aquatrace/scenarios/presets/S03_shutdown_and_recovery.json
508fab4242d03c39e3ec95a3df73a6c0b0e5f89bfec292f8e9513f1215d01367  aquatrace/scenarios/presets/S04_two_well_interference.json
343c597554e907694d57ad54a39c1180c8bd484c5e0b8b05ed255d163a892f98  aquatrace/scenarios/presets/S05_multiwell_superposition.json
5e18bb78e61ebe32a7bd3604a4c8d0e6617d24ea0cb5783c2be09809fdc08326  aquatrace/scenarios/presets/S06_unregistered_extraction.json
d31421a9e0df7b003e5205ebb6a86e0b427e417a058aedc370d963d30163b524  aquatrace/scenarios/presets/S07_high_demand_intermittent.json
e6146da8da81352a97232a3c2e94a122be6d7be9806c47c78c46fe6eefa650f3  aquatrace/scenarios/presets/S08_sensor_spikes_and_noise.json
526691b4c599fa455849994b90d6dc9eb9bbc38d5112ae6cd5bc698b750c149f  aquatrace/scenarios/presets/S09_sensor_drift.json
e9311fdcc1efbfff22e0c29f4756dece919ddf55a868c480726e69caee22da85  aquatrace/scenarios/presets/S10_frozen_sensor.json
8dc1a89948bfbbcf94af612c0144b193b60ddb62e458a5725792eb428e0925dc  aquatrace/scenarios/presets/S11_missing_telemetry.json
9e6f9614ffd99de7f0b691cc438c1911f08bc5f9326ebfb4bc544cf065147b9f  aquatrace/scenarios/presets/S12_background_trend.json
351486a22faa189c259a1bf0ac326e75425b8c6f8cb767701b45797a971d58e0  aquatrace/schemas/__init__.py
b7117523209df41a3aa767af9f111ab251df1b036a8171ef3adceeacb60158ea  aquatrace/schemas/aquifer.py
d7cb03c47d2cbde48f3cf2a1bc45c5782ff8edae1f8ab1ad9f9bf5e01005230a  aquatrace/schemas/detection.py
b342b1700921e2b8479bedfabbc4b2fb8a7ba995d2409bd4169134ad6efa52b6  aquatrace/schemas/ground_truth.py
f92de76f7b0e7ec8ff854d7d3799b16645b4c02ae19a539a26e4f42ce1a31961  aquatrace/schemas/simulation.py
12c37574e1c7d39719d6ee4e85e534e7aa32949a7d54c7c6d4445aed082ded1c  aquatrace/schemas/telemetry.py
88efdfc516441bf0b1db325f5b4692a21b24be8a477e75eac5dd0d474c73abae  aquatrace/schemas/wells.py
6d1f52c0184e4ea3f22667953fcc5401be06d5bf4cf3ca33c1ff86aaf5659087  aquatrace/sensors/__init__.py
31d67ecaddd2c3ad1476a4bf8babf76caa1fabae542610e85ba52e7313e84bbd  aquatrace/sensors/base.py
adc75993c4c0008f19290634d4cb49ff64492193470cc5422580e831e908aa3d  aquatrace/sensors/channels.py
f6a9821f8c3d781d3e3f6f5ed649229fa06e2315d3f3aa99f6414e284403a065  aquatrace/simulation/__init__.py
56dbb60d46d1af9500c1d791040090b658451d4e52deb87496516decebc23675  aquatrace/simulation/clock.py
ae2b048204a590e0e64fdfb0d964b1a5224fc6fc3f14a206ce2b0f0e911c9055  aquatrace/simulation/engine.py
ee6110eff8edd216945f0daca280a1d93ba5342654f75a48b6141755fd77a089  aquatrace/simulation/integrator.py
d1f1518e9eb07bedd25a82f0faa02c6a5bc479213f297c763a9217bbf0472855  aquatrace/simulation/observable.py
934fa486a26a0c5751e8cb164c7c50d92a7cdc193a920205d1de583be86f947b  aquatrace/ui/__init__.py
ea1c2aa390755110ffebbd6333f483005360cd84ba9b7f69daf688cc6439dcec  aquatrace/ui/charts.py
0fe701543f14fa06a91d92b7dc6dc08753e154b132a84cffe309d2d0448b3f3a  aquatrace/ui/controls.py
c15e872492a1a091d70006290e0b8ffcb88aea27e47e9f3f65e84f307bc481ee  aquatrace/ui/panels.py
f4340899f990f8be8f3132e0d6b16a09503f8d767c06e429a0d26b98e3a1f0f2  aquatrace/ui/plot_3d.py
e9d8c7b13792fd63fa9745f2f1b3e0c0c88f62d1b2510622d5d9e15823891773  aquatrace/ui/state.py
1d1bf800ebb2f161f47d93c93d5b910437d2010aa78675cdda61920783dcf93c  docs/acceptance_criteria.md
fcac0944a6bf9155d29b1b15e5a7927ce606376661fd485798141f3f12580745  docs/data_flow_and_isolation.md
2d6965d2a202a880d7668e21874347ab8f7b888365a807df6c10d2c9bf797fef  docs/scenario_specification.md
5c4b2e1c2353b7148660cd14991cf924758bc30e43754db540259b0cda47ba65  docs/scientific_assumptions.md
f59e0cf105a37748e3ad9b2a61e218cdaf34dd0629d7207b0cba3e12cd8b0932  docs/SRS.md
643b9649a4efa0b11cc2aa90de95377299c9075b25dea66a3a053be66dd44851  docs/system_architecture.md
82426cd0a7a245fdba1ddb20e3b1d90793d3bdbe2272d45bf5a66251cda25d83  pyproject.toml
d519eff34222e08f5cd95403b3b69c0c26e04514fba5f9b1305baea9250eae99  README.md
d5fd6aeae2c285c809b62937297f3a3f89e92be2384b7840e015c75d029a1278  reports/remediation_report.md
b8f0d79a347981f33d4f38c8ed98c9c398719c2ba44e6d58d2fe407a9b305d17  requirements.txt
6e0fb8f6d4572dd2c56256d7f0fedf486729baf756dba061e74d0188c38e7f74  tests/test_hydraulics.py
49379bedd0b939e4b7ff73d938549533363a9d9f6c99abc14fd1007a9ec07adf  tests/test_isolation_and_causality.py
b9e2c93425b4774e9fef5b3ff469af4e4f0dd02dfa36bedfef5d4687dc646725  tests/test_sensors_and_simulation.py
9693dd57bf8d1c504bf9e88cf43dd8d8ba4793a6484bff21957d3abc6aa4c8fe  tests/test_streamlit_ui.py
009fb871372d9d3694b489ab2bc30ee27dd5cbd3738106e35b6611474133e541  tests/test_uncertainty_and_detection.py
```

</details>

---

## 3. Independent Reproduction Evidence (Audits 1–6)

### Audit 1 — Baseline Integrity (`PASS`)
Inspected `CausalPrePumpingBaselineTracker` ([aquatrace/features/rolling.py:158-235](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/features/rolling.py#L158-L235)) and its callers ([pipeline.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/features/pipeline.py), [expected_response.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/expected_response.py)):
1. **`S02` (`window=0.40 d`, pumping onset `t=0.25 d`):** `71 / 72` pre-pumping steps accumulated, frozen at `t=0.25 d` at **`45.001889 m`**, final baseline **`45.001889 m`**, final residual `R_head = +0.006545 m`, max `|R_head| = 0.016374 m`.
2. **Pumping beginning at `t=0.0 d`:** `100%` of steps reported `ExpectedResponseStatus.UNAVAILABLE_BASELINE`, `baseline_head_m = None`, and `DetectionState.INSUFFICIENT_EVIDENCE`.
3. **Missing & stale water-level samples:** At `stale_limit_days = 0.075 d`, `t=0.05 MISSING` was excluded, `t=0.15` post-gap (`gap=0.15 > 0.075`) was conservatively rejected and updated `_last_wl_t = 0.15`, and `t=0.20` (`45.20 m`) combined with `t=0.00` (`45.10 m`) locked at `45.15 m` upon pumping onset at `t=0.25 d`.
4. **Missing flow readings:** At `t=0.05`, `all_flows_confirmed_zero=False` prevented a head drop (`41.0 m`) from entering the quiescent baseline; resuming confirmed zero flow at `t=0.10` (`45.2 m`) yielded `45.1 m`.
5. **Multi-well `S04` (`well_a` onset `0.10 d`, `well_b` onset `0.50 d`):** Locked strictly at `well_a` startup (`44.999103 m`) and remained bit-identical (`44.999103 m`) through `t=0.50 d` and simulation end.
6. **Future-data corruption:** Overwriting all `measured_head_m = 10.0` and `registered_pumping_rate_m3_per_day = 999.0` for `t > 0.25 d` produced exact `0.0` difference in all baselines and residuals at `t <= 0.25 d`.

### Audit 2 — Recovery UI Robustness (`PASS`)
Executed live Streamlit `AppTest` against [app.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/app.py) (`panels.py:322-339`):
- `forecast_available=True`, `recovery_percentage=None`, `time_to_* = None` -> `0` exceptions; rendered `['Recovery %: Unavailable (cessation reference absent/negligible) | t50=N/A, t80=N/A, t90=N/A']`.
- `forecast_available=True`, `recovery_percentage=42.3`, `t50=0.15, t80=0.45, t90=None` -> `0` exceptions; rendered `['Recovery %: 42.3% | t50=0.150 d, t80=0.450 d, t90=N/A']`.
- `forecast_available=False`, `recovery_percentage=None`, `RecoveryPhase.UNAVAILABLE` -> `0` exceptions; rendered `['Recovery Phase: UNAVAILABLE | Recovery %: Not computable | Forecast unavailable']`.
- `forecast_available=False`, `recovery_percentage=12.5`, `RecoveryPhase.NOT_RECOVERING` -> `0` exceptions; rendered `['Recovery Phase: NOT_RECOVERING | Recovery %: 12.5% | Forecast unavailable']`.

### Audit 3 — Coarse Timestep & ML Readiness (`FAIL — Medium Defect Found`)
1. `S02` at `dt=0.05 d` (`41` steps): `ml_status = READY (iforest-c0584390)`, `end_state = NORMAL`.
2. Short duration `0.10 d` (`dt=0.05 d`, `3` steps): `ml_status = DEFERRED_INSUFFICIENT_SAMPLES (0 < 20)`, `anomaly_models = None`, Physics/Stat operated cleanly (`phys_z_last = -0.1886`).
3. Reset & scenario switching (`S02 -> reset -> S02 -> S06`): replay bit-identical (`True`), switching to `S06` triggered `READY (iforest-abb6ac57)`.
4. **Confirmed Medium Defect ([aquatrace/ui/state.py:67-85](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/state.py#L67-L85)):** `_context_signature()` hashes `(T, S, initial_head_m, baseline_mode, monitored_wells, piezometers)` but **omits `duration_days` and `timestep_days`**. Because `ensure_ml_and_fingerprints()` early-returns whenever `self._ml_trained_for_signature == sig and self.ml_status != "UNINITIALIZED"`, switching on the same controller from a deferred short run (`duration_days=0.10, dt=0.05`) to full `S02` (`duration_days=3.0, dt=0.003472`) leaves **`ml_status = DEFERRED_INSUFFICIENT_SAMPLES (0 < 20)` and `anomaly_models = None` permanently**. Additionally, ML trains offline on generated synthetic episodes at controller initialization rather than online accumulation of live frames.

### Audit 4 — ML Generalization, Leakage & Preprocessing (`PASS ON FPR / LIMITATION ON STRESS & SEED STABILITY`)
1. **Leakage & Reproducibility:** `split_episodes_train_val_test` produced `0` episode overlaps and `0` group overlaps (`train=9, val=3, test=3`). Verified `StandardScaler.mean_` matches `train`-only mean to `0.0`, `iforest_threshold` matches `val` 99th quantile to `0.0`, and identical seeds yield identical metadata.
2. **Independent Multi-Seed FPR Reproduction (Seeds `11, 22, 33, 44`, `S02` base):**

| Condition | Before (`v1` ML / Hybrid Mean) | After Mean (Phys / Stat / ML / Hybrid) | After Worst Seed (ML / Hybrid) |
| :--- | :--- | :--- | :--- |
| Matched `Broad_T95_S1.5e-4` | `0.640` / `0.756` | `0.0000 / 0.0000 / 0.0000 / 0.0000` | `0.0000 / 0.0000` |
| Matched `Broad_T150_S2.7e-4` | `0.237` / `0.000` | `0.0000 / 0.0000 / 0.0000 / 0.0000` | `0.0000 / 0.0000` |
| **Unmatched** `T95_S1.5e-4` (prior `120/2e-4`) | — | `0.002 / — / 0.001 / 0.000` | `0.002 / 0.000` |
| **Unmatched** `T150_S2.7e-4` (prior `120/2e-4`) | — | `0.000 / — / 0.000 / 0.000` | `0.000 / 0.000` |
| `Noise_0.025m` | `0.202` / `0.000` | `0.0000 / 0.0000 / 0.0009 / 0.0000` | `0.0035 / 0.0000` |
| `Noise_0.050m` | `0.698` / `0.000` | `0.0004 / 0.0004 / 0.0026 / 0.0000` | `0.0069 / 0.0000` |
| `Mild_drift_-0.04m/d` | — | `0.0000 / 0.0000 / 0.0000 / 0.0000` | `0.0000 / 0.0000` |
| `Mild_drift_-0.05m/d` | `0.042` / `0.000` | `0.0000 / 0.0000 / 0.0000 / 0.0000` | `0.0000 / 0.0000` |
| `Strong_drift_-0.20m/d` | `0.336` / `0.246` | `0.4159 / 0.4883 / 0.6153 / 0.4133` | `0.6274 / 0.4281` |
| `Bg_trend_-0.20m/d` | `0.438` / `0.424` | `0.4159 / 0.4883 / 0.6153 / 0.4133` | `0.6274 / 0.4281` |

Note: Under `-0.20 m/d` strong linear drift vs `-0.20 m/d` linear background trend, a single piezometer observes bit-for-bit identical head decline (`0.4159 / 0.4883 / 0.6153 / 0.4133`); [hybrid_detector.py:188-210](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/hybrid_detector.py#L188-L210) discloses this ambiguity explicitly.

### Audit 5 — `S06` Detection Sensitivity & `0.9851` vs `0.919` Reconciliation (`HIGH ML DEFECT FOUND`)
1. **Reconciliation of `0.9851` vs `0.919`:**
   - [S06_unregistered_extraction.json](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/scenarios/presets/S06_unregistered_extraction.json) activates hidden `well_b` at **`t = 0.60 d`** (`gt_onset = 0.6007 d`, `404` active steps), not `0.50 d`.
   - Against true ground truth (`gt.hidden_extraction_active_any`), Hybrid detection still achieves **Precision = `1.0000`**, **Recall = `0.9851` (`398 / 404`)**, **FPR = `0.0000`**, **Latency = `0.0208 d`** (exact 6-step persistence delay).
   - The `0.919` (`398 / 433 = 0.9192`) reported in [remediation_report.md](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/reports/remediation_report.md) was caused solely by an off-onset benchmark window (`t >= 0.50 d`) counting `29` zero-extraction pre-onset steps (`0.50 <= t < 0.60`), **not** a detector regression.
2. **`S06` Sensitivity Breakdown (Seeds `106, 11, 22, 33`, `t_on = 0.60 d`):**

| S06 Variant | Method | Precision | Recall (Min Seed) | FPR (Max Seed) | Mean Latency (d) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Default `(30,15) Q=240` | Physics | `1.0000` | `0.9975` (`0.9975`) | `0.0000` (`0.0000`) | `0.0035` |
| Default `(30,15) Q=240` | Robust Stat | `1.0000` | `0.9975` (`0.9975`) | `0.0000` (`0.0000`) | `0.0035` |
| Default `(30,15) Q=240` | **IForest** | `1.0000` | **`0.3608` (`0.3218`)** | `0.0000` (`0.0000`) | `0.0304` |
| Default `(30,15) Q=240` | Hybrid | `1.0000` | `0.9851` (`0.9851`) | `0.0000` (`0.0000`) | `0.0208` |
| Weak `(80,80) Q=40` | All 4 | `N/A` (`0/0`) | `0.0000` (`0.0000`) | `0.0000` (`0.0000`) | `N/A` |
| Moderate `(60,50) Q=80` | Physics | `1.0000` | `0.8236` (`0.8069`) | `0.0000` (`0.0000`) | `0.2205` |
| Moderate `(60,50) Q=80` | Robust Stat | `1.0000` | `0.7426` (`0.7327`) | `0.0000` (`0.0000`) | `0.3229` |
| Moderate `(60,50) Q=80` | **IForest** | `N/A` (`0/0`) | **`0.0000` (`0.0000`)** | `0.0000` (`0.0000`) | `N/A` |
| Moderate `(60,50) Q=80` | Hybrid | `1.0000` | `0.8162` (`0.7946`) | `0.0000` (`0.0000`) | `0.2578` |

3. **Confirmed High Defect — Standalone `IsolationForest` Recall Collapse Across Training Seeds:**
   Testing `Default S06` initialized directly per training seed revealed huge variance in `np.quantile(val_scores, 0.99)` (computed on just `3` validation episodes = `1` validation group):
   - `train_seed=11`: `thresh = -0.05545` -> `IF_rec = 404/404 (1.0000)`
   - `train_seed=22`: `thresh = +0.07207` -> `IF_rec = 400/404 (0.9901)`
   - `train_seed=106`: `thresh = +0.05904` -> `IF_rec = 139/404 (0.3441)`
   - `train_seed=42`: `thresh = +0.04440` -> `IF_rec = 76/404 (0.1881)`
   - `train_seed=33`: `thresh = +0.05460` -> `IF_rec = 65/404 (0.1609)`
   (`remediation_report.md` missed this because its shared controller reused `iforest-1a717103` cached from `S08` across `S06` runs.)

### Audit 6 — Architecture & Full Regression (`PASS`)
- **Theis vs `scipy.integrate.quad`:** `u=5.208333e-04`, `ref=1.111440332289 m`, `imp=1.111440332289 m`, error `6.661e-16`.
- **Multi-well Superposition & Recovery vs `scipy.special.exp1`:** `ref=0.650249620261 m`, `imp=0.650249620261 m`, error `0.000e+00`.
- **Darcy Flux vs Pore Velocity:** `K=4.80 m/d`, `max|qx - (-K * dh/dx)| = 0.000e+00`, `max|vx - qx/n_e| = 0.000e+00`.
- **5-Layer Isolation & Operational vs Truth 3D:** `CausalFeaturePipeline`, `ExpectedHydraulicResponseEngine`, and `HybridAnomalyDetector` reject `SimulationConfig` / `GroundTruthSnapshot` with `TypeError`. Operational 3D excludes `well_b`; truth 3D includes `well_b`, with max potentiometric difference `2.903699 m`.
- **Config Form Submit & Exports:** AppTest form submission updated `T = 135.0 m^2/day` (`0` exceptions); CSV parsed `15` rows with `0` hidden columns; JSON export parsed cleanly with synthetic/legal disclaimer keys.
- **Full Pytest Suite:** `.\.venv\Scripts\python.exe -m pytest -v` -> **`37 passed in 214.53s (0:03:34)`** (`0` failed, `0` skipped).

---

## 4. Failed, Skipped & Unverified Checks

- **Failed Independent Checks (2 defects):**
  1. **Medium (`aquatrace/ui/state.py:67-85`):** Switching from a deferred short run (`duration_days=0.10`) to `duration_days=3.0` on the same controller leaves `ml_status` stuck at `DEFERRED_INSUFFICIENT_SAMPLES (0 < 20)` because `_context_signature()` omits `(duration_days, timestep_days)`.
  2. **High (`aquatrace/detection/ml_models.py`):** Standalone `IsolationForest` recall on Default `S06` swings between `0.1609` and `1.0000` depending on `training_seed` (`3`-episode validation quantile variance) and hits `0.0000` on Moderate `S06` (`Q=80`).
- **Skipped Pytest Cases:** `0` (`37/37` passed).
- **Unverified Checks:** Headless Chromium/Playwright browser-level WebGL rendering of Plotly 3D surfaces was not executed (Streamlit Python view layer and Plotly trace generation verified via `AppTest` and `build_aquifer_3d_figure`).

---

## 5. Mandatory Acceptance Matrix

| Criterion ([acceptance_criteria.md](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/docs/acceptance_criteria.md)) | Independent Verification Status | Quantitative / Observed Evidence |
| :--- | :--- | :--- |
| Physics: Analytical Theis, Superposition, Recovery, Darcy/Pore | **PASS** | `quad` err `6.661e-16`; `exp1` sum err `0.000e+00`; Darcy/pore diff `0.000e+00` |
| Simulation, Schedules, Channels & Reproducibility | **PASS** | `reset_identical=True`; `test_sensors_and_simulation.py` 4/4 passed |
| 5-Layer Isolation, Operational 3D & Future Causality | **PASS** | `TypeError` guards active; future-corruption diff `0.0`; `well_b` absent in Op 3D |
| Measured Pre-Pumping Baseline Integrity (Fix 1) | **PASS** | `S02` locks `45.001889 m` pre-onset; `t=0` onset yields `UNAVAILABLE_BASELINE` |
| Recovery UI `None` Safety & Form Submit (Fix 2) | **PASS** | `0` AppTest exceptions across 4 incomplete recovery cases & `T=135.0` submit |
| Coarse Timestep & ML Readiness Lifecycle (Fix 3) | **FAIL (Medium)** | `dt=0.05d` (`READY`) & `dur=0.10d` (`DEFERRED`) work, but switching `0.10 -> 3.0d` locks deferral |
| ML Generalization & Leak-Free Split (Fix 4 FPR) | **PASS** | `0` group overlap; noise `0.05m` ML FPR `0.0026`; T/S & mild drift FPR `0.0000` |
| `S06` Unregistered Extraction Detection & Side-by-Side ML | **PASS WITH LIMITATION (High)** | Hybrid `Prec=1.0, Rec=0.9851, FPR=0.0`; standalone IForest seed-unstable (`0.1609–1.0000`) |
| Weak `S06` `(80,80) Q=40` / Moderate `(60,50) Q=80` | **PASS (Hybrid) / LIMITATION (ML)** | Weak below uncertainty floor (`0.0000`); Moderate Hybrid `0.8162`, IForest `0.0000` |
| Full Automated Test Suite (`pytest`) | **PASS** | `37 passed in 214.53s` |
| Headless Browser Plotly 3D WebGL Render | **UNVERIFIED** | Verified trace objects in Python; Playwright browser test not executed |

---

## 6. Final Verdict & Readiness Recommendation

- **Final Verdict:** **PASS WITH LIMITATIONS**
- **Readiness for Stage 3 Acceptance Run:** **Hold / Conditional** — Physics, Isolation, Baseline Integrity, Recovery UI, Hybrid Detection (`0.9851` recall, `0.0000` FPR on `S06`), and broad noise/aquifer FPR suppression (`<= 0.0069`) are verified solid. Before starting a fresh Stage 3 acceptance run, patch the two remaining code defects:
  1. Include `duration_days` and `timestep_days` in `DigitalTwinController._context_signature()` so leaving a deferred short configuration restores `READY` ML.
  2. Stabilize `IsolationForest` training/validation calibration (larger validation sample / stabilized `iforest` thresholding or anomaly scoring) so standalone ML recall on `S06` (`Q=240` and `Q=80`) does not swing from `100%` to `16%` across random seeds.
