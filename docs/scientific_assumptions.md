# AQUATRACE Digital Twin — Scientific Assumptions & Mathematical Model

This document specifies every mathematical equation, physical assumption, unit convention, and modeling limitation underlying AquaTrace Digital Twin.

---

## 1. Hydrogeological Physics Model

### 1.1 Idealized Aquifer Assumptions (Theis 1935)
The initial physics engine models transient radial groundwater flow in a confined aquifer under the following explicit assumptions:
1. The aquifer is **confined** between impermeable upper and lower confining units.
2. The aquifer is **homogeneous** (uniform $T$ and $S$ everywhere), **isotropic** ($K_x = K_y$), and **of uniform thickness** $b$.
3. The aquifer has **infinite lateral extent** (no no-flow boundaries, rivers, faults, or constant-head recharge boundaries).
4. Flow is purely **horizontal and radial** toward fully penetrating pumping wells of infinitesimal storage (neglecting wellbore storage, skin damage, partial penetration, and turbulent non-Darcy well losses).
5. Prior to pumping ($t = 0$), hydraulic head is spatially uniform at $H_0$ (`initial_head_m`) plus any optional prescribed background trend.

### 1.2 Theis Transient Drawdown Solution
For a single pumping step change $\Delta Q$ ($\text{m}^3/\text{d}$) starting at time $\tau$ ($\text{d}$), the drawdown contribution $s$ ($\text{m}$, positive downward) at effective radial distance $r_{\text{eff}}$ ($\text{m}$) and time $t > \tau$ is:

$$
s(r_{\text{eff}}, t - \tau;\, \Delta Q) = \frac{\Delta Q}{4 \pi T} E_1(u), \qquad
u = \frac{r_{\text{eff}}^2\, S}{4\, T\, (t - \tau)}
$$

where $E_1(u) = \int_u^\infty \frac{e^{-\xi}}{\xi}\,d\xi$ is the exponential integral (`scipy.special.exp1`), and:

$$
r_{\text{eff}} = \max\!\left(\sqrt{(x - x_w)^2 + (y - y_w)^2},\; r_w\right)
$$

**Boundary & Numerical Guards:**
- If $t \le \tau$ or $\Delta Q = 0$, drawdown contribution is identically $0.0\text{ m}$.
- If $r_{\text{eff}} \le 0$ (prevented by $r_w > 0$), $T \le 0$, or $S \notin (0, 1)$, evaluation raises a validation error.
- For tiny $u$, clamp $u \ge \epsilon_{\min}$ (`np.finfo(np.float64).tiny`) before `exp1(u)` and validate all outputs are finite.

### 1.3 Temporal & Spatial Superposition (Multiple Wells & Recovery)
Because the confined transient diffusion equation is linear in head/drawdown, multiple wells $j \in \{1,\dots,M\}$ and time-varying piecewise-constant pumping schedules $\{( \tau_{j,k}, Q_{j,k} )\}$ combine linearly by superposition:

$$
\Delta Q_{j,k} = Q_{j,k} - Q_{j,k-1} \quad (Q_{j,0} = 0)
$$

$$
s_{\text{pumping}}(x, y, t) = \sum_{j=1}^{M} \sum_{k:\, \tau_{j,k} < t} \frac{\Delta Q_{j,k}}{4 \pi T} E_1\!\left(\frac{r_{\text{eff},j}(x,y)^2\, S}{4\, T\, (t - \tau_{j,k})}\right)
$$

**Post-Pumping Recovery:** When well $j$ stops pumping ($Q_{j,k} = 0$), $\Delta Q_{j,k} = -Q_{j,k-1} < 0$. The positive pumping step continues while the negative cessation step adds upward recovery drawdown asymptotically approaching zero as $t \to \infty$. Groundwater head never jumps back instantaneously.

### 1.4 Prescribed Background Head Trend (Non-Recharge Model)
To demonstrate non-pumping regional water-level variation without falsely claiming to solve physical infiltration or distributed recharge, an optional prescribed scalar offset $\Delta h_{\text{bg}}(t)$ (`m`) may be configured:
- `none`: $\Delta h_{\text{bg}}(t) = 0$
- `linear`: $\Delta h_{\text{bg}}(t) = m_{\text{bg}}\, t$
- `sinusoidal`: $\Delta h_{\text{bg}}(t) = A_{\text{bg}} \sin\!\left(\frac{2\pi t}{P_{\text{bg}}}\right)$

Total true hydraulic head at $(x, y, t)$ is:

$$
H_{\text{true}}(x, y, t) = H_0 + \Delta h_{\text{bg}}(t) - s_{\text{pumping}}(x, y, t)
$$

> **Potentiometric Surface Distinction:** Because the initial model represents a **confined aquifer**, the computed 3D surface $H(x,y,t)$ represents the **potentiometric head surface** (pressure elevation), **not** a physical desaturating water table inside the aquifer matrix.

### 1.5 Hydraulic Gradients & Optional Darcy Flux
Analytical Cartesian drawdown gradients follow directly from differentiating $E_1(u)$ ($\frac{dE_1}{du} = -\frac{e^{-u}}{u}$):

$$
\frac{\partial s_{j,k}}{\partial x} = -\frac{\Delta Q_{j,k}\,(x - x_j)}{2\pi T\, r_{\text{eff},j}^2}\, e^{-u}, \qquad
\frac{\partial s_{j,k}}{\partial y} = -\frac{\Delta Q_{j,k}\,(y - y_j)}{2\pi T\, r_{\text{eff},j}^2}\, e^{-u}
$$

(zero inside $r \le r_w$). Because $H = H_0 + \Delta h_{\text{bg}}(t) - s$, hydraulic head gradient is $\nabla H = -\nabla s$. If optional Darcy flux arrows are plotted, $\mathbf{q} = -K \nabla H$ using hydraulic conductivity $K = T / b$ (`m/d`)—explicitly distinguished from average linear pore-water seepage velocity $\mathbf{v} = \mathbf{q} / n_e$ (since effective porosity $n_e$ is not calibrated).

---

## 2. True vs. Observable Volume Integration

- **Layer A True Volume:** Exact integration of collapsed piecewise-constant schedule $Q_{\text{true}, j}(\tau)$ over $[0, t]$:
  $$V_{\text{true}, j}(t) = \int_0^t Q_{\text{true}, j}(\tau)\, d\tau$$
  Exact to analytical limits regardless of timestep $\Delta t$ or off-step schedule transitions.
- **Layer B Registered Volume:** Causal trapezoidal integration across consecutive `VALID` observable flow timestamps $(t_{m-1}, t_m)$ provided $\Delta t_m = t_m - t_{m-1} \le \Delta t_{\text{gap,max}}$. Missing intervals (`MISSING`) are never treated as zero and long gaps are omitted while updating coverage metadata (`complete`, `partial`, `unavailable`) and coverage ratio $\in [0, 1]$.

---

## 3. Virtual Sensor Mathematical Model

For true head $H_{\text{true}}$ or true rate $Q_{\text{true}}$ at timestamp $t$:
- **Sampling gate:** Observations occur only on configured sampling ticks (`NOT_SAMPLED` otherwise).
- **Additive imperfections (in order):**
  1. Bias $b$ and linear drift $\delta \cdot \max(0, t - t_{\text{drift}})$
  2. Deterministic-seed Gaussian noise $\varepsilon \sim \mathcal{N}(0, \sigma^2)$ (clamped $\ge 0$ for flow/electrical channels)
  3. Isolated spikes on configured/seeded indices
  4. Quantization/precision rounding (optional step)
  5. Fault overrides: `frozen` (holds last valid output value), `dropout` (returns `None` and sets `ChannelStatus.MISSING`)
- **Synthetic Electrical Telemetry:** Simulated motor current $I$, voltage $V$, and power $P$ use simple synthetic load-curve approximations strictly labeled `is_synthetic=True`; they do **not** represent physically validated induction-motor electro-hydraulics.

---

## 4. Expected Response, Canonical Residual & Uncertainty Propagation

Using strictly monitored wells' causally reconstructed registered schedules $\{Q_{\text{reg}, j}\}$ and configured prior $H_{\text{baseline}} = H_0$:

$$
s_{\text{expected}}(x, y, t) = \sum_{j \in \text{monitored}} s_j(x, y, t;\, \{Q_{\text{reg}, j}\}), \qquad
H_{\text{expected}}(x, y, t) = H_0 - s_{\text{expected}}(x, y, t)
$$

**Canonical Head & Drawdown Residual (metres, `m`):**

$$
R_{\text{head}}(x, y, t) = H_{\text{expected}}(x, y, t) - H_{\text{observed}}(x, y, t) = s_{\text{observed}}(x, y, t) - s_{\text{expected}}(x, y, t)
$$

Positive $R_{\text{head}} > 0$ means observed head is **lower** than expected from registered pumping (excess drawdown). Residuals are reported in metres (`m`) and never inverted directly to an unauthorized flow rate (`m³/d`).

**First-Order Uncertainty Propagation ($\sigma_y^2 = \sum_i (\frac{\partial y}{\partial x_i}\sigma_{x_i})^2$):**

$$
\sigma_{H_{\text{expected}}}^2 = \sigma_T^2 + \sigma_S^2 + \sigma_Q^2 + \sigma_{H_0}^2 + \sigma_{\text{struct}}^2 + \sigma_{\text{cov}}^2
$$

$$
\sigma_{H_{\text{observed}}}^2 = \sigma_{\text{pz,floor}}^2 + \sigma_{\text{noise,detrended}}^2 + \mathbb{1}_{\text{stale}}\sigma_{\text{stale}}^2 + \mathbb{1}_{\text{frozen}}\sigma_{\text{frozen}}^2, \qquad
\sigma_{R_{\text{head}}} = \sqrt{\sigma_{H_{\text{expected}}}^2 + \sigma_{H_{\text{observed}}}^2}
$$

- $\sigma_T, \sigma_S, \sigma_Q$ are computed by perturbing the Phase 1 solver (`evaluate_points_hydraulics`), applying step-weighted or per-step flow uncertainty so step-down schedules do not amplify $\sigma_{Q,\text{abs}}$.
- $\sigma_{H_{\text{observed}}}$ must isolate high-frequency measurement noise (or configured floor) without conflating deterministic drawdown slope during active pumping.
- Default uncertainty parameters and threshold rules are **documented synthetic simulation priors**, not empirically calibrated field standards.

---

## 5. Recovery & ML Baseline Equations

- **Recovery Percentage:** Given valid cessation head $H_{\text{cess}}$ (within freshness limit) and observable pre-pumping head $H_{\text{pre}}$ with initial cessation drawdown $s_{\text{cess}} = H_{\text{pre}} - H_{\text{cess}} > s_{\min}$:
  $$\text{Recovery \%}(t) = 100 \cdot \frac{H_{\text{obs}}(t) - H_{\text{cess}}}{H_{\text{pre}} - H_{\text{cess}}}$$
  Marked unavailable when $s_{\text{cess}}$ is negligible, baseline uncertain, or head/flow missing.
- **ML Comparison:** Unsupervised `IsolationForest` novelty detector and robust statistical baseline (`|R_head| / sigma_R` with MAD/z-score fallback) are trained strictly on **complete normal episodes**, evaluated on **disjoint held-out test episodes**, and combined transparently with sensor-quality checks and alert persistence.

---

## 6. Key Verifiable References (Conceptual Background)

1. **Theis, C. V. (1935).** *The relation between the lowering of the piezometric surface and the rate and duration of discharge of a well using ground-water storage.* Transactions, American Geophysical Union, 16(2), 519–524. (Confined transient flow & superposition principles).
2. **Freeze, R. A., & Cherry, J. A. (1979).** *Groundwater.* Prentice-Hall. (Potentiometric surface, Darcy flux vs. seepage velocity, piezometers, confined storage).
3. **Kruseman, G. P., & de Ridder, N. A. (1994).** *Analysis and Evaluation of Pumping Test Data* (2nd ed., ILRI Publication 47). (Theis superposition and recovery analysis).
4. **Liu, F. T., Ting, K. M., & Zhou, Z.-H. (2008).** *Isolation Forest.* IEEE International Conference on Data Mining (ICDM). (Unsupervised anomaly detection architecture).
