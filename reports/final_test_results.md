# AquaTrace Digital Twin — Final Test & Verification Results

**Stage:** Stage 4B Final Release Verification  
**Environment:** Windows 11, Python `3.13.7` (`.venv`), Pytest `9.2.0`  
**Verification Rule:** All metrics below were directly executed and observed after the final Stage 4A.1 baseline with zero source modifications.

---

## 1. Compilation & Complete Pytest Regression Run

Executed once per Stage 4B Section 6:

```powershell
.\.venv\Scripts\python.exe -m compileall -q aquatrace tests
.\.venv\Scripts\python.exe -m pytest -v --durations=15
```

| Metric | Observed Result |
|---|---|
| `compileall` Exit Code | `0` |
| Tests Collected | `117` |
| Tests Passed | `117` |
| Tests Failed | `0` |
| Tests Skipped | `0` |
| Pytest Reported Duration | `1484.00s` (`0:24:44`) |
| Command Exit Code | `0` |

### Slowest 15 Durations (from `pytest --durations=15`)

| Duration | Phase | Test Identifier |
|---:|---|---|
| `113.21s` | `call` | `tests/test_uncertainty_and_detection.py::test_iforest_validation_block_bootstrap_threshold_stability_and_s06_sensitivity` |
| `96.41s` | `call` | `tests/test_stage2_defect_regression.py::test_d02_legacy_s02_to_s10_exact_confirmed_transitions[S05-3-2-0.1]` |
| `91.74s` | `call` | `tests/test_stage2_defect_regression.py::test_d02_legacy_s02_to_s10_exact_confirmed_transitions[S03-1-1-0.1]` |
| `79.05s` | `call` | `tests/test_uncertainty_and_detection.py::test_digital_twin_controller_runs_s04_multiwell_and_s06_with_ml` |
| `50.22s` | `call` | `tests/test_stage2_defect_regression.py::test_d02_legacy_s02_to_s10_exact_confirmed_transitions[S04-2-0-0.1]` |
| `49.31s` | `call` | `tests/test_stage2_defect_regression.py::test_d02_legacy_s02_to_s10_exact_confirmed_transitions[S07-2-2-0.25]` |
| `48.47s` | `call` | `tests/test_stage3e_3f_monitoring_and_fingerprints.py::test_stage3e_charts_residual_sign_uncertainty_and_missing_gaps` |
| `44.64s` | `call` | `tests/test_uncertainty_and_detection.py::test_ml_episode_group_separation_and_core_scenarios_s01_s02_s04_s06` |
| `44.44s` | `call` | `tests/test_site_topology_and_stage1.py::test_1_valid_two_aquifer_site_configuration_and_decoupling` |
| `40.86s` | `call` | `tests/test_stage2_event_engine_and_controls.py::test_08_12_13_s14_persistent_hidden_drawdown_prevents_duplicates` |
| `40.44s` | `call` | `tests/test_stage3e_3f_monitoring_and_fingerprints.py::test_stage3e_3f_s13_baseline_and_s14_two_aquifer_behavior` |
| `40.07s` | `call` | `tests/test_uncertainty_and_detection.py::test_ml_three_way_group_split_and_broad_normal_generalization` |
| `39.43s` | `call` | `tests/test_stage3g_3h_events_recovery_and_reports.py::test_stage3g_3h_s13_and_s14_events_extrema_and_exports` |
| `35.41s` | `call` | `tests/test_stage2_defect_regression.py::test_d02_quiescent_gaussian_noise_zero_false_pumping_transitions[404]` |
| `35.38s` | `call` | `tests/test_stage2_defect_regression.py::test_d02_quiescent_gaussian_noise_zero_false_pumping_transitions[202]` |

---

## 2. Live Server Startup, UI AppTest & Browser Tooling Checks

| Check | Outcome | Details |
|---|---|---|
| Live Streamlit HTTP Server (`app.py`, port `8511`) | **PASSED** | Returned `HTTP 200 OK` (`7863` HTML shell bytes) under `--server.headless true` |
| End-to-End Streamlit `AppTest` Navigation Sweep | **PASSED** | `S14` loaded, `playback_speed=10`, `Play`, `Pause`, `Run All` (`577` steps, `t=2.0 d`, `9` events, `history_revision=578`), switched all 5 primary views + all 5 `Monitoring & Intelligence` sub-views with `0` exceptions |
| Browser Automation Check (`playwright` / `selenium` / `PATH`) | **UNAVAILABLE** | `playwright=False`, `selenium=False`, `chrome_path=None`, `msedge_path=None`; live WebGL rendering requires manual checklist |

---

## 3. Reproducible Demonstration Execution Results

| Demo | Scenario / Control Flow | Verified Observed Metrics |
|---|---|---|
| **Demo A** | `S13` (`577` steps, `t=2.0 d`, `ml_status=DEFERRED_MULTI_AQUIFER`) | `aq_deep_confined`: `BASELINE` (`0.0000→0.1007 d`), `ACTIVE_PUMPING` (`0.1007→1.2014 d`, `max_z=2.0858`), `RECOVERY` (`1.2014→2.0000 d`, `TRUNCATED_AT_SIMULATION_END`, `UNRESOLVED_AT_SIMULATION_END`, `incomplete=True`); final MPZ both aquifers `CONSISTENT_WITH_REGISTERED` (`deep max_r=0.0026 m`, `shallow max_r=0.0022 m`); `REP-EVT-aq_deep_confined-0007` exports (`JSON 4447 B`, `MD 2627 B`, `CSV 108649 B`), `leak=False` |
| **Demo B** | `S14` (`577` steps, `t=2.0 d`, hidden `borewell_c` `220 m³/d` from `t=0.6 d`) | `aq_deep_confined`: `AMBIGUOUS_RESPONSE` (`0.6076→0.6562 d`) → single persistent `POSSIBLE_UNEXPLAINED_EXTRACTION` (`0.6562→2.0000 d`, `affected=['pz_1','pz_3']`, `max_r=1.2707 m`, `max_z=10.9174`), final MPZ `COHERENT_MULTI_PZ_EXCESS` (`max_r=1.2693 m`, `max_z=10.7282`); `aq_shallow_confined` stays `CONSISTENT_WITH_REGISTERED` (`max_r=0.0075 m`, `max_z=0.1115`); `REP-EVT-aq_deep_confined-0006` exports (`JSON 5080 B`, `MD 3254 B`, `CSV 187762 B`), `leak=False` |
| **Demo C** | `S13` + Sandbox `borewell_c` ON (`220 m³/d` at `t_eff=0.3819 d`) → OFF (`t_eff=0.8681 d`) → Registered Shutdown (`t=1.2014 d`) → `t=2.0 d` | Pre-sandbox baseline nominal (`t=0.3785 d`); discrepancy detected (`POSSIBLE_UNEXPLAINED_EXTRACTION` `0.4167→0.9549 d`, `max_r=1.1215 m`, `max_z=11.6954`, `COHERENT_MULTI_PZ_EXCESS`); observational closure (`RESOLVED_OBSERVATIONALLY` / `EVENT_COMPLETED` by `1.0451 d`) while registered pumps still running; post-shutdown `RECOVERY` reaches `82.0%` (`pz_3`, `rem_dd=0.223 m`, `exp_rem=0.170 m`) and `84.3%` (`pz_1`, `rem_dd=0.225 m`, `exp_rem=0.170 m`) ending in `UNRESOLVED_AT_SIMULATION_END` with `max_r=0.0546 m` |

---

## 4. Protected Module & Scenario Preset SHA-256 Verification

### Protected Scientific Core & Simulation Modules (8 / 8 Unchanged)

| File | SHA-256 Digest |
|---|---|
| `aquatrace/hydraulics/theis.py` | `cb406da524e455a8f867d88d6045b624e58cc38e0db96a0296ed2beff90125ce` |
| `aquatrace/hydraulics/superposition.py` | `3b7c3f21c3decbfaff535264573e1ac494af93103d87d083ddd955a2292d322a` |
| `aquatrace/hydraulics/field.py` | `e8ad8c6277bdc90d8d197253ddaaa6b8f302e50ae747a4f263add79c1b90c063` |
| `aquatrace/hydraulics/units.py` | `7b2d743cff54fd186723ace86d5cdf8cb7649feb74b380cc1b8b26aa1145da33` |
| `aquatrace/detection/uncertainty.py` | `63060edd75ebc169559db806bee917d36b8b13acd6d863698f257358a6d71184` |
| `aquatrace/sensors/base.py` | `31d67ecaddd2c3ad1476a4bf8babf76caa1fabae542610e85ba52e7313e84bbd` |
| `aquatrace/simulation/clock.py` | `56dbb60d46d1af9500c1d791040090b658451d4e52deb87496516decebc23675` |
| `aquatrace/simulation/integrator.py` | `ee6110eff8edd216945f0daca280a1d93ba5342654f75a48b6141755fd77a089` |

### Scenario Presets (`S01`–`S14`, 14 / 14 Unchanged)

| Preset | SHA-256 Digest |
|---|---|
| `S01_no_pumping_baseline.json` | `fb195bc1394d235d40ea43493ab6856bd128c4a2e75da3f03df242606ef371cf` |
| `S02_single_registered_pumping.json` | `4ecdbc7f45cc2f14c155965064553b58d3ffb77c96478d93dd3ededfa6fd1485` |
| `S03_shutdown_and_recovery.json` | `0421beabd5972ff0145c39bcbd7d76a3aa96bf04a7f78d06170f47bf80f2095c` |
| `S04_two_well_interference.json` | `508fab4242d03c39e3ec95a3df73a6c0b0e5f89bfec292f8e9513f1215d01367` |
| `S05_multiwell_superposition.json` | `343c597554e907694d57ad54a39c1180c8bd484c5e0b8b05ed255d163a892f98` |
| `S06_unregistered_extraction.json` | `5e18bb78e61ebe32a7bd3604a4c8d0e6617d24ea0cb5783c2be09809fdc08326` |
| `S07_high_demand_intermittent.json` | `d31421a9e0df7b003e5205ebb6a86e0b427e417a058aedc370d963d30163b524` |
| `S08_sensor_spikes_and_noise.json` | `e6146da8da81352a97232a3c2e94a122be6d7be9806c47c78c46fe6eefa650f3` |
| `S09_sensor_drift.json` | `526691b4c599fa455849994b90d6dc9eb9bbc38d5112ae6cd5bc698b750c149f` |
| `S10_frozen_sensor.json` | `e9311fdcc1efbfff22e0c29f4756dece919ddf55a868c480726e69caee22da85` |
| `S11_missing_telemetry.json` | `8dc1a89948bfbbcf94af612c0144b193b60ddb62e458a5725792eb428e0925dc` |
| `S12_background_trend.json` | `9e6f9614ffd99de7f0b691cc438c1911f08bc5f9326ebfb4bc544cf065147b9f` |
| `S13_site_two_aquifer_baseline.json` | `1c8179bc9ce22d7e9a7391c73e2a93b1158e8f828f6a4c2075033974e6fd8064` |
| `S14_site_hidden_extraction.json` | `a26dd408c2a21a3df11b3153de2488a877ee7602896630e6fe5624901453b218` |
