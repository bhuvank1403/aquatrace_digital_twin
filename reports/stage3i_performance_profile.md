# AquaTrace — Stage 3I Performance Profile

## 1. Measured Runtime Operation Timings (`S14`, 577 Steps)

| Operation | Measured Time (s) | Notes |
|---|---:|---|
| Scenario Load (`load_scenario('S14')`) | `0.0034` | JSON parse + Pydantic validation |
| Controller Init (`DigitalTwinController`) | `0.0172` | Context + segmenter + multi-PZ init |
| Single Simulation Step (`step_once`) | `0.0033` | ~3.3 ms/step |
| Multi-Step (`step_n(49)`) | `0.1669` | ~3.4 ms/step |
| Remaining 527 Steps (`run_complete`) | `6.3104` | ~12.0 ms/step (includes active anomaly segmentation & multi-PZ) |
| 3D Scene Build (2 aquifers, `build_aquifer_3d_figure`) | `0.0876` | Reuses `_STATIC_GEOMETRY_CACHE` |
| Monitoring Charts + Spatial Map | `0.0651` | Head, residual, and top-down map |
| Event Timeline (`build_operational_event_timeline_figure`) | `0.0062` | Chronological segment/milestone plot |
| Report + JSON/MD/CSV Export | `0.0149` | `build_operational_event_report` + 3 serializers |
| Reset (`ctrl.reset()`) | `0.1654` | Deterministic state cleanup |
| Scenario Switch (`load_new_config('S13')`) | `0.0050` | Clean re-initialization |

## 2. Architectural Bottlenecks & Stage 4A Recommendations

1. **Eager Tab Rendering (`st.tabs`):** Streamlit executes all 5 primary tabs and all 5 `Monitoring & Intelligence` sub-tabs on every UI rerun, including inactive 3D scenes, charts, report exports, and Layer E post-hoc evaluation.
   - **Stage 4A Recommendation:** Replace eager `st.tabs` with lazy `st.segmented_control` / `st.radio` section routing so only the active view renders per rerun.
2. **DataFrame Rebuilding:** `build_timeseries_dataframe` is invoked independently across multiple panels; caching per `(scenario_id, step_count, point_id)` in Stage 4A will further cut UI latency.
3. **Single-Aquifer ML Training in Tests:** `test_iforest_validation_block_bootstrap_threshold_stability_and_s06_sensitivity` (`49.78s`) and legacy `S02`–`S10` tests dominate pytest runtime; UI tests remain fast (`<12s`).
