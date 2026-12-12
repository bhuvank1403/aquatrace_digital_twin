# AQUATRACE — Stage 1 Test & Numerical Verification Results

**Verification Command:**
```powershell
.\.venv\Scripts\python.exe -m compileall -q aquatrace tests
.\.venv\Scripts\python.exe -m pytest -v
```
**Results Summary:**
- `compileall` exit code: **`0`**
- `pytest` exit code: **`0`**
- **Total Tests Executed:** **`49 passed`** (`0 failed`, `0 skipped`, `14m 32s` total runtime)

---

## 1. Test Suite Breakdown

| Test File | Passed / Total | Coverage |
| :--- | :--- | :--- |
| [test_hydraulics.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/tests/test_hydraulics.py) | `6 / 6` | Analytical Theis vs `quad`, zero/boundary checks, multi-well superposition & recovery, gradients, Darcy vs pore velocity, unit conversions |
| [test_isolation_and_causality.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/tests/test_isolation_and_causality.py) | `3 / 3` | Runtime Layer A `TypeError` guards, `extra="forbid"`, operational vs truth 3D isolation, causal future-data invariance |
| [test_sensors_and_simulation.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/tests/test_sensors_and_simulation.py) | `4 / 4` | Exact schedule volume integration, registered flow gap integrator, channel independence, clock lifecycle & `S01`–`S14` loader |
| [test_site_topology_and_stage1.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/tests/test_site_topology_and_stage1.py) | `8 / 8` | All 9 required Stage 1 topology, screen, aquifer-routing, opt-out well WL, `S01`–`S12` compat, `S14` `borewell_c` isolation & analytical physics parity checks |
| [test_streamlit_ui.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/tests/test_streamlit_ui.py) | `4 / 4` | Headless `AppTest` rerun safety, stepping/reset/switching, incomplete recovery UI, coarse-timestep deferred ML render |
| [test_uncertainty_and_detection.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/tests/test_uncertainty_and_detection.py) | `24 / 24` | Detrended noise, baseline modes, `S01`–`S14` end-to-end safety (`14` parametrized runs), ML episode splits, controller signature retries, `S06` threshold calibration |

---

## 2. Observed Numerical Verification on `S13` and `S14` (`t_end = 2.0 d`)

### `S13` — Site Two-Aquifer Registered Baseline (`seed = 113`)
- **`pz_1` (`aq_deep_confined`, `borewell_a` + `borewell_b` active then stopped at `1.2 d`):**  
  `true_H = 41.8296 m`, `obs_H = 41.827 m`, `exp_H = 41.8296 m`, `R_head = +0.0026 m`, `sigma_R = 0.0282 m`, `state = NORMAL`, `alert_onset = None`
- **`pz_2` (`aq_shallow_confined`, `borewell_d` active at `90 m³/d` from `0.20 d`):**  
  `true_H = 45.8288 m`, `obs_H = 45.825 m`, `exp_H = 45.8272 m`, `R_head = +0.0022 m`, `sigma_R = 0.0671 m`, `state = NORMAL`, `alert_onset = None`
- **`pz_3` (`aq_deep_confined`, `borewell_a` + `borewell_b` active then stopped at `1.2 d`):**  
  `true_H = 41.8300 m`, `obs_H = 41.829 m`, `exp_H = 41.8300 m`, `R_head = +0.0010 m`, `sigma_R = 0.0281 m`, `state = NORMAL`, `alert_onset = None`

### `S14` — Site Two-Aquifer Registered + Hidden Extraction (`seed = 114`, `borewell_c` `220 m³/d` at `t = 0.60 d`)
- **`pz_3` (East Deep Confined, `r = 18.0 m` from `borewell_c`):**  
  `true_H = 39.4838 m`, `obs_H = 39.480 m`, `exp_H = 40.7493 m`, `R_head = +1.2693 m`, `sigma_R = 0.1183 m`, `state = POSSIBLE_UNEXPLAINED_DRAWDOWN`, `alert_onset = 0.621528 d`
- **`pz_1` (West Deep Confined, `r = 80.6 m` from `borewell_c`):**  
  `true_H = 39.5960 m`, `obs_H = 39.583 m`, `exp_H = 40.4250 m`, `R_head = +0.8420 m`, `sigma_R = 0.1510 m`, `state = POSSIBLE_UNEXPLAINED_DRAWDOWN`, `alert_onset = 0.673611 d`
- **`pz_2` (South-Central Shallow Confined, isolated from `borewell_c`):**  
  `true_H = 45.8288 m`, `obs_H = 45.821 m`, `exp_H = 45.8285 m`, `R_head = +0.0075 m`, `sigma_R = 0.0670 m`, `state = NORMAL`, `alert_onset = None`

### Backward Compatibility & Analytical Checks
- **`S06` (`pz_1`, `seed = 106`):** Preserves `POSSIBLE_UNEXPLAINED_DRAWDOWN` with `R_head = +1.2692 m` matching Stage 3 within `0.01 m`.
- **Two-Aquifer Analytical Parity (`test_9`):** True piezometer heads (`pz_1, pz_2, pz_3`) match direct calls to `evaluate_points_hydraulics()` and `theis_drawdown()` within `rel_tol = 1e-12`, and `get_hydraulic_field(..., aquifer_id=...)` tracks per-aquifer well contributions strictly without crosstalk.
- **Note on Quiescent Sensor Preset Tuning:** Initial validation of `measured_pre_pumping` baseline independence on `S13` uncovered a `+1.01 m³/d` zero-flow Gaussian draw exceeding legacy `zero_cutoff=1.0` (`2 * noise_std`); setting `zero_cutoff=2.0` (`4 * noise_std`) on new flow-sensor configs in `S13` and `S14` eliminated false quiescent pumping triggers without touching `sensors/base.py`.
