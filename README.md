# AquaTrace Digital Twin

Interactive, Python-only **confined-aquifer groundwater monitoring digital twin** built with Streamlit, Plotly, NumPy, SciPy, Pandas, Scikit-learn, Pydantic, and Pytest.

> **Scientific & Scope Disclaimer:** AquaTrace Digital Twin is an independent computational simulation and demonstration environment. It does **not** connect to physical hardware (ESP32/MQTT excluded), does **not** claim empirical calibration to real Telangana aquifers, and does **not** treat anomaly scores as proof of illegal extraction.

---

## Key Capabilities

- **Analytical Confined Hydraulics (`aquatrace/hydraulics/`):** Theis (1935) transient drawdown via `scipy.special.exp1`, multi-well temporal and spatial superposition, post-pumping recovery, analytical Cartesian gradients, Darcy specific discharge ($\mathbf{q} = -K\nabla H$), and optional effective-porosity pore velocity kept distinct from Darcy flux.
- **5-Layer Isolation Architecture:** Strict one-way segregation between privileged hidden simulation truth (**Layer A**), virtual noisy/faulted telemetry (**Layer B**), causal past-only features (**Layer C**), expected-response/uncertainty/ML/hybrid detection (**Layer D**), and post-hoc evaluation (**Layer E**).
- **Operational vs. Simulation Truth 3D Views:** Interactive Plotly 3D potentiometric surface with an **Operational Mode** (monitored registered wells only) completely isolated from **Simulation Ground Truth Mode** (Layer A hidden extraction wells and true cones).
- **Causal Uncertainty & Hybrid Detection:** First-order sensitivity propagation ($\sigma_T, \sigma_S, \sigma_Q$ per pumping segment, $\sigma_{H_0}$, structural, coverage, and causal detrended piezometer noise), plus side-by-side comparison of Physics Residual, Robust Statistical, Isolation Forest (trained strictly on episode-split normal data), and Borewell Fingerprinting.

---

## Local Setup & Execution

Using the project virtual environment (`.venv`, Python `3.11+` tested on `3.13.7`):

```powershell
# Activate virtual environment (optional if calling .venv directly)
.\.venv\Scripts\Activate.ps1

# Install editable package if not already installed
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# Launch the Streamlit Digital Twin Control Room
.\.venv\Scripts\streamlit.exe run app.py

# Run complete automated Pytest + Streamlit AppTest suite
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Documentation

- [docs/SRS.md](docs/SRS.md)
- [docs/system_architecture.md](docs/system_architecture.md)
- [docs/scientific_assumptions.md](docs/scientific_assumptions.md)
- [docs/scenario_specification.md](docs/scenario_specification.md)
- [docs/data_flow_and_isolation.md](docs/data_flow_and_isolation.md)
- [docs/acceptance_criteria.md](docs/acceptance_criteria.md)
