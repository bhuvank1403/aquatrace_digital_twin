# AquaTrace — Stage 3D.1 UI Design System Specification

## 1. Design Tokens

Defined centrally in [.streamlit/config.toml](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/.streamlit/config.toml) and [theme.py](file:///c:/Users/Jithendra%20reddy/aquatrace_dgital_twin/aquatrace_digital_twin/aquatrace/ui/theme.py) (`THEME_TOKENS`).

### 1.1 Color System
- **Application Background (`--aq-bg`):** `#0B1220`
- **Panel / Card Background (`--aq-panel`):** `#142033`
- **Nested Metadata Surface (`--aq-panel-alt`):** `#1A2942`
- **Borders (`--aq-border`):** `#26364B`
- **Primary Accent (`--aq-accent`):** `#22D3EE`
- **Primary Text (`--aq-text`):** `#E2E8F0`
- **Secondary Text (`--aq-muted`):** `#94A3B8`
- **Semantic Status Colors (always paired with text + symbol):**
  - Normal / Confirmed Active: `#22C55E` (`●`)
  - Warning / Pending: `#F59E0B` (`⏳`)
  - Critical / Unavailable / Active Hidden Truth: `#EF4444` (`⚠` / `▲`)

### 1.2 Typography Hierarchy
- Application Title: `28px` (`font-weight: 700`)
- Page Heading: `24px` (`font-weight: 600`)
- Section Heading: `18px` (`font-weight: 600`, bottom border `#26364B`)
- Component Heading: `15px` (`font-weight: 600`)
- Body Text: `14px`
- Labels: `12px` (uppercase tracking `0.04em` for KPI labels)
- Secondary Metadata: `11px`
- Primary Numerical KPI: `26px`
- Secondary Numerical Metric: `18px`

**Rule:** `st.metric` must **never** be used for non-numerical strings (aquifer names, well identifiers, long status descriptions). Use `render_metadata_grid()` for wrapping string metadata and `render_kpi_row()` for numerical KPIs.

### 1.3 Spacing System
Consistent increments: `4px` (`xs`), `8px` (`sm`), `12px` (`md`), `16px` (`lg`), `24px` (`xl`).

## 2. Reusable Components (`aquatrace/ui/components.py`)

- `render_page_header(title, subtitle, badge_html)` — Consistent page title, subtitle, and right-aligned status pill.
- `render_section_heading(title, subtitle)` — Section divider heading with optional explanatory caption.
- `render_kpi_row(items)` — Responsive CSS grid (`repeat(auto-fit, minmax(175px, 1fr))`) for compact primary/secondary numerical KPIs.
- `render_metadata_grid(rows)` — Wrapping key-value grid (`word-break: break-word`) preventing truncation of long identifiers or descriptions.
- `status_pill_html(label, tone, symbol)` / `render_status_pill(...)` — Accessible status pills pairing symbol + text + semantic color.
- `render_well_card_header(...)` — Human-readable well title primary, internal `well_id` and aquifer name secondary, status pill right-aligned.
- `render_empty_state(title, message)` — Structured empty-state panel.

## 3. Navigation Architecture

Top-level navigation is consolidated from 9 crowded tabs into **5 primary sections**:
1. **Overview** — Site summary & collapsible Site/Hydraulic Configuration.
2. **Digital Twin** — Volumetric 3D Geological & Hydraulic Digital Twin (`get_plotly_theme_layout()` matched).
3. **Operations** — Compact Registered Pumping Controls (summary KPI row + 2-column well card grid + expandable schedules).
4. **Monitoring & Intelligence** — Secondary tabs for `Piezometer Monitoring`, `Hydraulic Fingerprints`, `Operational Events` *(Stage 3G)*, `Recovery Monitoring`, and `Evidence Reports` *(Stage 3H)*.
5. **Simulation Sandbox** — Isolated Layer A/E Hidden-Extraction Sandbox + Post-Hoc Evaluation.

## 4. Guidelines for Future Stage 3E–3H Panels

- Use `render_page_header`, `render_section_heading`, `render_kpi_row`, and `render_metadata_grid` instead of ad-hoc `st.metric` rows.
- Apply `get_plotly_theme_layout()` to all new Plotly time-series and fingerprint charts.
- Pair every status badge with a symbol and explicit text label.
- Keep `st.session_state` feedback banners + `st.rerun()` on interactive command buttons so UI tables/badges never lag behind controller mutations.
