# AQUATRACE — Observable Multi-Piezometer Fingerprint Specification

**Scope:** Stage 0 Corrections 6 & 7 (Multi-Piezometer Reference Signatures per Known Pumping Event, Correction of Defect `P1`, and Non-Uniqueness / Non-Attribution Guarantees)

---

## 1. Critique of Current Implementation ([fingerprinting.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/detection/fingerprinting.py) & [charts.py](file:///c:/Users/Pallavi/OneDrive/Desktop/aquatrace_digital_twin/aquatrace/ui/charts.py))

Inspecting `aquatrace/detection/fingerprinting.py` (`L35–139`), `aquatrace/schemas/detection.py` (`L178–192`), and `aquatrace/ui/charts.py` (`L163–218`) exposed three issues requiring Stage 0 correction before multi-piezometer deployment:

1. **Single-Piezometer Restriction:** `FingerprintEngine.fit_from_episodes()` inspects only `context.piezometers[0]` (`L43–47`), discarding all other spatially distributed piezometers (`PZ-2`, `PZ-3`).
2. **Clamping & Field-Naming Mismatch (Defect `P1`):** `FingerprintEngine` stores the dimensionless normalized drawdown ratio `observed_drawdown_m / max(0.1, expected_drawdown_m)` in a field named `mean_drawdown_m` (misleading `_m` suffix), whereas `charts.py:205` plots unclamped `observed_drawdown_m / expected_drawdown_m` for `expected_drawdown_m > 0.05` and divides by run max time rather than episode progress.
3. **No Per-Pump Spatial Attenuation Profile:** Because multiple registered borewells (`Borewell A`, `Borewell B`, `Borewell D`) occupy distinct `(x, y)` coordinates, a single global ratio curve cannot show how **each registered well** normally affects different piezometers simultaneously.

---

## 2. Definition: Observable Multi-Piezometer Hydraulic Fingerprint

For a hydraulically connected aquifer $k$ containing registered wells $\mathcal{W}_k$ and observation piezometers $\mathcal{P}_k$, an observable **Multi-Piezometer Pumping Event Fingerprint** is built strictly from **normal registered episodes** (Layers B–D only; zero hidden wells) for each single-pump or multi-pump operating regime:

### 2.1 Component A — Per-Piezometer Normalized Temporal Envelope (Fixed `P1`)

At every connected piezometer $p \in \mathcal{P}_k$ during periods when registered drawdown expectation satisfies $s_{\text{exp}, p}(t) > s_{\min} = 0.05\text{ m}$:
- Define dimensionless temporal compliance ratio consistently in both `FingerprintEngine` and `charts.py`:
  $$R_{\text{fp}, p}(\tau) = \frac{s_{\text{obs}, p}(\tau)}{\max\!\left(0.10,\; s_{\text{exp}, p}(\tau)\right)}$$
  where $\tau \in [0, 1]$ is normalized elapsed time **since registered pumping event onset** (`(t - t_event_start) / event_horizon_days`), NOT whole-simulation clock progress.
- Store episode mean $\mu_{p}(\tau)$ and normal dispersion band $\sigma_{p}(\tau) = \max(0.05,\, \text{std}(\tau))$ inside renamed schema fields `mean_ratio_curve`, `std_ratio_curve` (preserving backward-compatible deprecated aliases if needed, or new `MultiPiezometerFingerprint` schema).
- **Deviation Score per Piezometer:**
  $$z_{\text{fp}, p}(t) = \frac{|R_{\text{fp}, p}(t) - \mu_p(\tau)|}{\sigma_p(\tau)}$$

### 2.2 Component B — Cross-Piezometer Relative Attenuation Vector (Observable Spatial Pattern)

Whenever two or more valid piezometers $p \in \mathcal{P}_k$ exist on the **same connected aquifer** and at least one shows meaningful observed drawdown ($s_{\text{obs}, p}(t) > 0.05\text{ m}$):
- **Known Registered Event Vector:** From the analytical Theis response of registered well $w \in \mathcal{W}_k$ at pumping duration $\Delta t_w = t - \tau_w$, construct the expected normalized spatial vector across valid piezometers in aquifer $k$:
  $$\hat{\mathbf{s}}^{(w)}(t) = \frac{\mathbf{s}_{\text{exp}}^{(w)}(\mathcal{P}_k, t)}{\|\mathbf{s}_{\text{exp}}^{(w)}(\mathcal{P}_k, t)\|_2}, \qquad \hat{\mathbf{s}}^{\text{obs}}(t) = \frac{\mathbf{s}_{\text{obs}}(\mathcal{P}_k, t)}{\|\mathbf{s}_{\text{obs}}(\mathcal{P}_k, t)\|_2}$$
- **Expected Composite Vector (When Multiple Registered Wells Run):** Use normalized sum $\hat{\mathbf{s}}^{\text{exp}}(t) = \mathbf{s}_{\text{exp}}(\mathcal{P}_k, t) / \|\mathbf{s}_{\text{exp}}(\mathcal{P}_k, t)\|_2$.
- **Spatial Cosine Similarity / Residual Spatial Vector:**
  - Compare $\hat{\mathbf{s}}^{\text{obs}}(t)$ against $\hat{\mathbf{s}}^{\text{exp}}(t)$ (consistency under registered flow) and compare excess drawdown vector $\mathbf{r}_{\text{pos}}(t) = [\max(0, R_{\text{head}, p}(t))]_{p \in \mathcal{P}_k}$ across piezometers (e.g., `[PZ-1: +0.21 m, PZ-3: +1.18 m]` → east-weighted excess response).

### 2.3 Component C — Per-Piezometer Post-Pumping Recovery Fraction Profile

Following confirmed registered cessation ($\forall w \in \mathcal{W}_k, Q_{\text{reg}, w} = 0$), record expected normalized recovery fraction $\hat{\eta}_p(\tau_{\text{rec}}) = 1 - s_{\text{exp}, p}(\tau_{\text{rec}}) / s_{\text{cess}, p}$ vs observed recovery fraction across each valid piezometer in aquifer $k$.

---

## 3. Why a Fingerprint Match CANNOT Prove Identity of an Unregistered Source

This Stage 0 specification enforces a **hard scientific prohibition** in both schemas and UI wording (Correction 7):

1. **Hydraulic Equifinality (Infinite Solution Manifold):** Given 2 or 3 observation piezometers $(x_p, y_p)$, infinitely many triplets $(x_u, y_u, Q_u(t))$ on the confined aquifer can reproduce the exact same drawdown ratio $s_u(p_1, t) / s_u(p_2, t)$ at a given snapshot time (geometric Apollonian loci scaled by variable $Q_u$ and time offset $\tau_u$). Matching a saved single-well ratio vector never uniquely isolates $(x_u, y_u)$.
2. **Closed-Set Assumption:** Normal fingerprint libraries can only characterize **registered borewells at known coordinates** (plus synthetic baseline perturbations). An unmonitored extraction point (`Borewell C` or an off-site regional well) is absent from Layer B/C/D inputs.
3. **Confounding Physical Processes (Non-Identifiability):**
   - A uniform shift across piezometers on an aquifer matches **prescribed regional head trend**, **uniform baseline error**, or **a distant large extraction** identically within measurement uncertainty.
   - Localized heterogeneous transmissivity $T(x, y)$ variations, partial screen clogging, or unflagged piezometer drift (`S09`) alter apparent inter-piezometer ratios identically to off-center pumping.
4. **Permitted vs. Forbidden Operational Statements:**
   - **Permitted:** *"Observed drawdown pattern diverges from the registered multi-piezometer fingerprint (cosine distance = ..., dominant excess residual at PZ-3 = +1.18 m > 3σ_R). Consistent with nearby unobserved stress, sensor drift, or local parameter mismatch."*
   - **Forbidden:** *"Fingerprint identifies hidden Borewell C"*, *"Confirmed illegal extraction at (+55, +15) m"*, or *"Hidden pump rate is 220 m³/day."*

---

## 4. Implementation Impact & Requirement Classification

| Requirement | Classification | Affected Modules & Target Changes |
| :--- | :--- | :--- |
| Rate-normalized episode ratio curves (`mean` / `std`) | **Already supported** (single PZ) | `detection/fingerprinting.py`, `schemas/detection.py` |
| Align `charts.py` & `FingerprintEngine` clamping & time basis (`P1`) | **Requires modification** | `detection/fingerprinting.py`, `ui/charts.py` |
| Multi-piezometer & per-event fingerprint dictionary (`dict[str, BorewellFingerprint]`) | **Requires modification** | `schemas/detection.py`, `detection/fingerprinting.py`, `ui/state.py` |
| Cross-piezometer spatial ratio / excess-distribution display (no source claim) | **Requires new implementation** | `detection/fingerprinting.py`, `ui/charts.py`, `ui/event_panels.py` |
| Automatic triangulation / inverse source identification of unknown wells | **Not scientifically supported** | Deferred / Permanently Excluded (SRS §1.3) |
