# AquaTrace — Stage 4A.1 Performance Comparison

## 1. Server-Side `AppTest` Rerun Benchmark (`S14`, After `Run +50`, `Overview` View Active)

| Metric | Before (Eager `st.tabs`) | After (Lazy Routing + Caches) | Change |
|---|---:|---:|---|
| Passive Overview Rerun Duration | `0.3170 s` (`317.0 ms`) | `0.0193 s` (`19.3 ms`) | **-93.9% (16.4x faster)** |
| `build_aquifer_3d_figure` calls | `2` (Op + Truth 3D) | `0` | Eliminated on inactive views |
| `build_timeseries_dataframe` calls | `4` | `0` | Eliminated on inactive views |
| `export_operational_event_json` calls | `1` | `0` | Eliminated on inactive views |
| `compute_post_hoc_evaluation` calls | `1` | `0` | Eliminated outside Sandbox |
| `use_container_width` deprecation warnings | `>40` per run | `0` | Eliminated (`width="stretch"`) |

## 2. Active-View & Cache Spy Verification (`test_stage4a1_lazy_routing_and_cache.py`)

- **Overview active:** `3d=0`, `json=0`, `eval=0`.
- **Digital Twin active:** `3d=1` (operational only), `json=0`, `eval=0`.
- **Evidence Reports active (first render):** `3d=0`, `eval=0`, `json=1`; **passive rerun on Evidence Reports:** `json=0` (cache hit).
- **Simulation Sandbox active:** `3d=1` (truth), `eval=1`.
- **Observable DataFrame Cache:** `1` build on first request, `0` additional builds on repeat request, invalidated cleanly on `step_once()`, `reset()`, same-scenario reload, and scenario replacement.

## 3. Notes & Stage 4A.2 Recommendations

- Measurements reflect server-side Python/`AppTest` execution; browser WebGL/DOM paint latency is separate and could not be captured automatically without Chrome DevTools (`DevToolsActivePort`).
- With server-side Overview reruns now at `19.3 ms`, `st.rerun(scope="app")` during playback is lightweight; Stage 4A.2 can focus purely on visual layout polish and responsive desktop refinement.
