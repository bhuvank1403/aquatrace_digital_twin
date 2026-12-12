# AquaTrace — Stage 3I End-to-End Test Results

## 1. Full Regression Suite (`task-923`)

- **Command:** `.\.venv\Scripts\python.exe -m pytest -v --durations=15`
- **Collected:** `115`
- **Passed:** `115`
- **Failed:** `0`
- **Skipped:** `0`
- **Exit Code:** `0`
- **Total Duration:** `644.25s (0:10:44)`
- **Compilation (`compileall -q aquatrace tests`):** Exit code `0`.

## 2. Fifteen Slowest Tests (`--durations=15`)

1. `49.78s` — `tests/test_uncertainty_and_detection.py::test_iforest_validation_block_bootstrap_threshold_stability_and_s06_sensitivity`
2. `42.96s` — `tests/test_stage2_defect_regression.py::test_d02_legacy_s02_to_s10_exact_confirmed_transitions[S05-3-2-0.1]`
3. `41.28s` — `tests/test_stage2_defect_regression.py::test_d02_legacy_s02_to_s10_exact_confirmed_transitions[S03-1-1-0.1]`
4. `35.89s` — `tests/test_uncertainty_and_detection.py::test_digital_twin_controller_runs_s04_multiwell_and_s06_with_ml`
5. `22.11s` — `tests/test_stage3e_3f_monitoring_and_fingerprints.py::test_stage3e_charts_residual_sign_uncertainty_and_missing_gaps`
6. `21.79s` — `tests/test_stage2_defect_regression.py::test_d02_legacy_s02_to_s10_exact_confirmed_transitions[S07-2-2-0.25]`
7. `21.70s` — `tests/test_stage2_defect_regression.py::test_d02_legacy_s02_to_s10_exact_confirmed_transitions[S04-2-0-0.1]`
8. `21.01s` — `tests/test_uncertainty_and_detection.py::test_ml_episode_group_separation_and_core_scenarios_s01_s02_s04_s06`
9. `17.99s` — `tests/test_uncertainty_and_detection.py::test_ml_three_way_group_split_and_broad_normal_generalization`
10. `17.51s` — `tests/test_stage3e_3f_monitoring_and_fingerprints.py::test_stage3e_3f_s13_baseline_and_s14_two_aquifer_behavior`
11. `17.50s` — `tests/test_stage2_event_engine_and_controls.py::test_08_12_13_s14_persistent_hidden_drawdown_prevents_duplicates`
12. `17.29s` — `tests/test_stage3g_3h_events_recovery_and_reports.py::test_stage3g_3h_s13_and_s14_events_extrema_and_exports`
13. `15.74s` — `tests/test_stage2_defect_regression.py::test_d02_quiescent_gaussian_noise_zero_false_pumping_transitions[404]`
14. `15.51s` — `tests/test_stage2_defect_regression.py::test_d02_legacy_s02_to_s10_exact_confirmed_transitions[S02-1-0-0.25]`
15. `15.31s` — `tests/test_stage2_defect_regression.py::test_d02_quiescent_gaussian_noise_zero_false_pumping_transitions[202]`

## 3. Protected Module SHA-256 Verification

- `aquatrace/hydraulics/theis.py`: `973efdf3b689fd822ffb29fb60e3ee2d93fa4c961d077a2924e5412900789674`
- `aquatrace/hydraulics/superposition.py`: `d4a49a4648864fa4e2954a8ff813fe80b00241183c522cf655afd17e5ba45817`
- `aquatrace/hydraulics/field.py`: `b0138b05608af1b93ab8fa8022cf6ca0f5fff4280082afbc16901a92d9019ba3`
- `aquatrace/hydraulics/units.py`: `e75a2a44e04e488b678b67c0b548c299068fd9cb03afa5f2af2b52ed23f9cae6`
- `aquatrace/detection/uncertainty.py`: `46291a7cc7a29c7f0087fbf46f6f374cc0abe1535c19db89db47c56fe98a89c9`
- `aquatrace/sensors/base.py`: `4617b3d33558c185ccbc05cafcdf43bc5ff991dccf74ae39a1900f93956c6287`
- `aquatrace/simulation/clock.py`: `27ab77f9ca09d53126f93e242a4ca5f47b8c533bc573f89c290243e6f0ce6755`
- `aquatrace/simulation/integrator.py`: `670cc2078bb86406fd3900fa4d33cc4016bb125ecf796e610b2e89c9f184b7a4`
