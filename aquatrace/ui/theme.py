"""Centralized AquaTrace UI design tokens, theme CSS, and Plotly styling."""

from __future__ import annotations

import streamlit as st

THEME_TOKENS: dict[str, object] = {
    "colors": {
        "bg": "#0B1220",
        "panel": "#142033",
        "panel_alt": "#1A2942",
        "border": "#26364B",
        "accent": "#22D3EE",
        "text": "#E2E8F0",
        "muted": "#94A3B8",
        "normal": "#22C55E",
        "warning": "#F59E0B",
        "critical": "#EF4444",
    },
    "typography": {
        "app_title": "24px",
        "page_heading": "20px",
        "section_heading": "15px",
        "component_heading": "14px",
        "body": "13px",
        "label": "11px",
        "metadata": "11px",
        "kpi_primary": "22px",
        "kpi_secondary": "16px",
    },
    "spacing": {
        "xs": "3px",
        "sm": "6px",
        "md": "10px",
        "lg": "12px",
        "xl": "16px",
    },
}


def inject_global_theme_css() -> None:
    """Inject scoped AquaTrace design tokens and component styles (avoids fragile generated selectors)."""
    c = THEME_TOKENS["colors"]
    t = THEME_TOKENS["typography"]
    s = THEME_TOKENS["spacing"]
    css = f"""
<style>
:root {{
    --aq-bg: {c["bg"]};
    --aq-panel: {c["panel"]};
    --aq-panel-alt: {c["panel_alt"]};
    --aq-border: {c["border"]};
    --aq-accent: {c["accent"]};
    --aq-text: {c["text"]};
    --aq-muted: {c["muted"]};
    --aq-normal: {c["normal"]};
    --aq-warning: {c["warning"]};
    --aq-critical: {c["critical"]};
}}

[data-testid="stAppViewContainer"] {{
    background: radial-gradient(1200px 600px at 60% -10%, #10285a 0%, #081226 62%) fixed !important;
}}

.block-container {{
    padding-top: 0.45rem;
    padding-bottom: 1.0rem;
    padding-left: 1.25rem;
    padding-right: 1.25rem;
    max-width: 1480px;
}}

/* Elevated sapphire card treatment matching reference aesthetic */
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlockBorderWrapper"] {{
    background: linear-gradient(180deg, rgba(15, 31, 64, 0.94), rgba(11, 23, 49, 0.96));
    border-color: #1b2d52 !important;
    border-radius: 14px !important;
}}

/* Prevent stale element opacity dimming pulses during smooth fragment playback */
[data-testid="stMainBlockContainer"] [data-stale="true"] {{
    opacity: 1 !important;
    transition: none !important;
}}

/* Slim top shell bar and sidebar/canvas harmony */
[data-testid="stHeader"] {{
    background: transparent !important;
    height: 2.25rem;
}}

[data-testid="stSidebar"] {{
    background-color: #0a1630 !important;
    border-right: 1px solid #1b2d52;
    min-width: 246px !important;
    max-width: 260px !important;
}}

[data-testid="stSidebar"] > div:first-child {{
    padding-top: 0.4rem;
}}

[data-testid="stSidebarHeader"] {{
    height: 1.65rem;
    margin-bottom: 0;
    padding-bottom: 0;
}}

.aq-topbar-brand {{
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 2px 4px 8px 4px;
    margin-bottom: 6px;
    border-bottom: 1px solid {c["border"]};
}}

.aq-brand-title {{
    font-size: 16px;
    font-weight: 700;
    letter-spacing: 0.06em;
    color: {c["text"]};
    text-transform: uppercase;
    line-height: 1;
}}

.aq-topbar-status {{
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: 10px;
    padding: 0 136px 4px 0;
    margin-bottom: 2px;
}}

.aq-hdr-pill {{
    border: 1px solid #1b2d52;
    border-radius: 999px;
    padding: 4px 12px;
    font-size: 12px;
    background: #0b1730;
    color: #cfe0ff;
    white-space: nowrap;
}}

.aq-hdr-pill.live {{
    background: #0f3a2c;
    border-color: #1b6a4c;
    color: #d7ffe9;
    font-weight: 600;
}}

.aq-hdr-pill.paused {{
    background: rgba(245, 184, 61, 0.14);
    border-color: rgba(245, 184, 61, 0.45);
    color: #fde68a;
    font-weight: 600;
}}

.aq-hdr-pill.ready {{
    background: rgba(47, 168, 255, 0.12);
    border-color: rgba(47, 168, 255, 0.40);
    color: #bae6fd;
    font-weight: 600;
}}

.aq-topbar-meta {{
    font-size: 12px;
    color: {c["muted"]};
    letter-spacing: 0.01em;
}}

.aq-sim-badge {{
    display: inline-flex;
    align-items: center;
    gap: 7px;
    font-size: 12px;
    font-weight: 600;
    letter-spacing: 0.08em;
    color: {c["accent"]};
    text-transform: uppercase;
    white-space: nowrap;
}}

.aq-sim-dot {{
    width: 7px;
    height: 7px;
    border-radius: 999px;
    background: {c["accent"]};
    display: inline-block;
    box-shadow: 0 0 8px rgba(34, 211, 238, 0.55);
}}

.aq-workspace-label {{
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 0.09em;
    text-transform: uppercase;
    color: {c["muted"]};
    padding: 2px 6px 4px 6px;
}}

/* Sidebar WORKSPACE button styling (compact rail fitting comfortably with controls) */
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] {{
    gap: 0.25rem;
}}

[data-testid="stSidebar"] [data-testid="stVerticalBlock"] .stButton > button {{
    display: flex !important;
    align-items: center !important;
    justify-content: flex-start !important;
    text-align: left !important;
    white-space: nowrap !important;
    gap: 6px !important;
    padding: 0.24rem 0.55rem !important;
    min-height: 1.78rem !important;
    border-radius: 6px !important;
    font-size: 12.5px !important;
    font-weight: 500 !important;
    transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease;
}}

[data-testid="stSidebar"] [data-testid="stVerticalBlock"] .stButton > button > div {{
    display: flex !important;
    align-items: center !important;
    justify-content: flex-start !important;
    gap: 8px !important;
}}

[data-testid="stSidebar"] .stButton > button[kind="primary"] [data-testid="stIconMaterial"] {{
    color: #ffffff !important;
}}

[data-testid="stSidebar"] .stButton > button[kind="secondary"] {{
    background: transparent !important;
    border: 1px solid transparent !important;
    color: #c4d2ee !important;
}}

[data-testid="stSidebar"] .stButton > button[kind="secondary"]:hover {{
    background: rgba(26, 41, 66, 0.75) !important;
    color: {c["text"]} !important;
    border-color: #1b2d52 !important;
}}

[data-testid="stSidebar"] .stButton > button[kind="primary"] {{
    background: linear-gradient(180deg, #2f7df0, #2468d8) !important;
    border: 1px solid rgba(58, 160, 255, 0.55) !important;
    color: #ffffff !important;
    font-weight: 600 !important;
    border-radius: 10px !important;
}}

/* Keep Simulation Controls expander buttons standard compact controls */
[data-testid="stSidebar"] [data-testid="stExpander"] .stButton > button {{
    justify-content: center !important;
    text-align: center !important;
    font-size: 11.5px !important;
    padding: 0.30rem 0.25rem !important;
    background: {c["panel"]} !important;
    border: 1px solid {c["border"]} !important;
    color: {c["text"]} !important;
}}

[data-testid="stSidebar"] [data-testid="stExpander"] .stButton > button[kind="primary"] {{
    background: rgba(34, 211, 238, 0.18) !important;
    border-color: rgba(34, 211, 238, 0.5) !important;
}}

/* Overview KPI & Subsurface Digital Twin cards matching compact hierarchy */
.aq-overview-kpi-grid {{
    display: grid;
    grid-template-columns: repeat(3, minmax(135px, 1fr));
    gap: 10px;
    margin: 4px 0 6px 0;
}}

.aq-overview-kpi-card {{
    background: {c["panel"]};
    border: 1px solid {c["border"]};
    border-radius: 8px;
    padding: 6px 12px;
}}

.aq-overview-kpi-label {{
    font-size: 11px;
    color: {c["muted"]};
    font-weight: 500;
    margin-bottom: 2px;
}}

.aq-overview-kpi-value {{
    font-size: 20px;
    font-weight: 700;
    color: {c["text"]};
    line-height: 1.08;
}}

.aq-panel-section-title {{
    font-size: 13px;
    font-weight: 600;
    letter-spacing: 0.03em;
    color: {c["text"]};
    margin-bottom: 6px;
}}

.aq-inline-status-row {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 6px;
    margin: 4px 0 6px 0;
}}

.aq-inline-flow {{
    font-size: 12px;
    color: {c["text"]};
}}

.aq-live-metrics-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(105px, 1fr));
    gap: 6px;
    margin: 4px 0 6px 0;
}}

.aq-live-metric {{
    background: rgba(15, 25, 42, 0.72);
    border: 1px solid {c["border"]};
    border-radius: 6px;
    padding: 5px 8px;
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-width: 0;
    overflow: hidden;
}}

.aq-live-k {{
    font-size: 10px;
    color: {c["muted"]};
}}

.aq-live-v {{
    font-size: 13px;
    font-weight: 600;
    color: {c["text"]};
    line-height: 1.15;
}}

.aq-twin-frame-header {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 2px 2px 2px;
}}

.aq-twin-frame-title {{
    font-size: 15px;
    font-weight: 600;
    color: {c["text"]};
}}

.aq-twin-frame-meta {{
    font-size: 12px;
    color: {c["muted"]};
}}

.aq-flow-readout-box {{
    background: rgba(15, 25, 42, 0.78);
    border: 1px solid {c["border"]};
    border-radius: 8px;
    padding: 8px 12px;
    margin-top: 8px;
}}

.aq-flow-readout-val {{
    font-size: 20px;
    font-weight: 700;
    color: {c["accent"]};
    line-height: 1.15;
    margin-top: 2px;
}}

.aq-mon-hero-card,
.aq-mon-stat-card {{
    background: #0b1730;
    border: 1px solid #1b2d52;
    border-radius: 12px;
    padding: 9px 13px;
    min-height: 136px;
}}

.aq-mon-hero-val {{
    font-size: 30px;
    font-weight: 700;
    color: #ffffff;
    letter-spacing: -0.6px;
    line-height: 1.08;
    margin: 3px 0 3px 0;
}}

.aq-mon-stat-val {{
    font-size: 26px;
    font-weight: 700;
    color: {c["text"]};
    line-height: 1.1;
    margin-top: 4px;
}}

/* Pump Controls reference styling using Streamlit's deterministic st-key-* wrapper classes */
[class*="st-key-btn_select_pump_"] button[kind="primary"] {{
    background: rgba(47, 125, 240, 0.20) !important;
    border: 1px solid #2fa8ff !important;
    border-left: 4px solid #2fa8ff !important;
    color: #eaf1ff !important;
    font-weight: 600 !important;
    border-radius: 10px !important;
}}

[class*="st-key-btn_select_pump_"] button[kind="secondary"] {{
    background: rgba(16, 30, 62, 0.72) !important;
    border: 1px solid #1b2d52 !important;
    color: #c4d2ee !important;
    border-radius: 10px !important;
}}

[class*="st-key-btn_ov_pump_on_"] button {{
    background: linear-gradient(180deg, #1ec96f, #10964f) !important;
    border: 1px solid #2fe36f !important;
    color: #ffffff !important;
    font-weight: 700 !important;
    min-height: 44px !important;
    border-radius: 11px !important;
}}

[class*="st-key-btn_ov_pump_off_"] button {{
    background: linear-gradient(180deg, #e0545b, #b9323a) !important;
    border: 1px solid #ef6b72 !important;
    color: #ffffff !important;
    font-weight: 700 !important;
    min-height: 44px !important;
    border-radius: 11px !important;
}}

.aq-rec-row {{
    display: flex;
    align-items: center;
    gap: 12px;
    margin-top: 8px;
}}

.aq-rec-ring {{
    width: 50px;
    height: 50px;
    flex: none;
}}

.aq-rec-ring circle {{
    fill: none;
    stroke-width: 6.5;
}}

.aq-rec-ring .arc {{
    stroke: #1fc16b;
    stroke-linecap: round;
    stroke-dasharray: 92 36;
    transform-origin: center;
    animation: aqspin 3s linear infinite;
}}

.aq-rec-ring.drawdown .arc {{
    stroke: #f5b83d;
}}

.aq-rec-ring.idle .arc {{
    stroke: #2fa8ff;
    animation: none;
}}

@keyframes aqspin {{
    to {{ transform: rotate(360deg); }}
}}

@media (prefers-reduced-motion: reduce) {{
    .aq-rec-ring .arc {{ animation: none !important; }}
}}

.aq-pz-chip-row {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: 8px;
}}

.aq-pz-chip {{
    font-size: 11px;
    color: {c["text"]};
    background: {c["panel_alt"]};
    border: 1px solid {c["border"]};
    border-radius: 5px;
    padding: 2px 7px;
}}

@media (max-width: 1024px) {{
    div[data-testid="stHorizontalBlock"]:has(.aq-twin-frame-header),
    div[data-testid="stHorizontalBlock"]:has(.aq-mon-hero-card) {{
        flex-direction: column !important;
    }}
    div[data-testid="stHorizontalBlock"]:has(.aq-twin-frame-header) > div[data-testid="stColumn"],
    div[data-testid="stHorizontalBlock"]:has(.aq-mon-hero-card) > div[data-testid="stColumn"] {{
        width: 100% !important;
        min-width: 100% !important;
        flex: 1 1 100% !important;
    }}
}}

@media (max-width: 960px) {{
    .aq-topbar-status {{
        padding-left: 36px;
    }}
    .block-container {{
        padding-left: {s["md"]};
        padding-right: {s["md"]};
    }}
    .aq-overview-kpi-grid {{
        grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
    }}
}}

.aq-header-bar {{
    background: var(--aq-panel);
    border: 1px solid var(--aq-border);
    border-radius: 10px;
    padding: {s["md"]} {s["lg"]};
    margin-bottom: {s["md"]};
}}

.aq-app-title {{
    font-size: {t["app_title"]};
    font-weight: 700;
    color: var(--aq-text);
    line-height: 1.2;
    margin: 0 0 {s["xs"]} 0;
}}

.aq-page-heading {{
    font-size: {t["page_heading"]};
    font-weight: 600;
    color: var(--aq-text);
    line-height: 1.25;
    margin: 0 0 {s["xs"]} 0;
}}

.aq-section-heading {{
    font-size: {t["section_heading"]};
    font-weight: 600;
    color: var(--aq-text);
    line-height: 1.3;
    margin: {s["md"]} 0 {s["sm"]} 0;
    border-bottom: 1px solid var(--aq-border);
    padding-bottom: {s["xs"]};
}}

.aq-card-title {{
    font-size: {t["component_heading"]};
    font-weight: 600;
    color: var(--aq-text);
    line-height: 1.3;
    margin: 0;
    word-break: break-word;
}}

.aq-subtitle {{
    font-size: {t["body"]};
    color: var(--aq-muted);
    line-height: 1.45;
    margin: 0;
    word-break: break-word;
}}

.aq-meta {{
    font-size: {t["metadata"]};
    color: var(--aq-muted);
    line-height: 1.4;
    word-break: break-word;
}}

.aq-kpi-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
    gap: {s["md"]};
    margin: {s["sm"]} 0 {s["md"]} 0;
}}

.aq-kpi-card {{
    background: var(--aq-panel);
    border: 1px solid var(--aq-border);
    border-radius: 8px;
    padding: {s["md"]};
}}

.aq-kpi-label {{
    font-size: {t["label"]};
    color: var(--aq-muted);
    text-transform: uppercase;
    letter-spacing: 0.04em;
    margin-bottom: {s["xs"]};
    white-space: normal;
    word-break: break-word;
}}

.aq-kpi-value {{
    font-size: {t["kpi_primary"]};
    font-weight: 700;
    color: var(--aq-text);
    line-height: 1.15;
    word-break: break-word;
}}

.aq-kpi-value-secondary {{
    font-size: {t["kpi_secondary"]};
    font-weight: 600;
    color: var(--aq-text);
    line-height: 1.25;
    word-break: break-word;
}}

.aq-kpi-sub {{
    font-size: {t["metadata"]};
    color: var(--aq-muted);
    margin-top: {s["xs"]};
    word-break: break-word;
}}

.aq-pill {{
    display: inline-block;
    font-size: {t["label"]};
    font-weight: 600;
    padding: 2px 10px;
    border-radius: 999px;
    border: 1px solid var(--aq-border);
    white-space: nowrap;
}}

.aq-pill-normal {{ background: rgba(34, 197, 94, 0.14); color: #86EFAC; border-color: rgba(34, 197, 94, 0.45); }}
.aq-pill-warning {{ background: rgba(245, 158, 11, 0.14); color: #FDE68A; border-color: rgba(245, 158, 11, 0.45); }}
.aq-pill-critical {{ background: rgba(239, 68, 68, 0.15); color: #FCA5A5; border-color: rgba(239, 68, 68, 0.45); }}
.aq-pill-info {{ background: rgba(34, 211, 238, 0.14); color: #67E8F9; border-color: rgba(34, 211, 238, 0.45); }}
.aq-pill-neutral {{ background: rgba(148, 163, 184, 0.12); color: #CBD5E1; border-color: rgba(148, 163, 184, 0.35); }}

.aq-kv-grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
    gap: {s["sm"]} {s["lg"]};
    background: var(--aq-panel-alt);
    border: 1px solid var(--aq-border);
    border-radius: 8px;
    padding: {s["md"]};
    margin: {s["sm"]} 0;
}}

.aq-kv-label {{
    font-size: {t["metadata"]};
    color: var(--aq-muted);
    margin-bottom: 2px;
}}

.aq-kv-val {{
    font-size: {t["body"]};
    color: var(--aq-text);
    font-weight: 500;
    word-break: break-word;
}}
</style>
"""
    st.markdown(css, unsafe_allow_html=True)


def get_plotly_theme_layout() -> dict[str, object]:
    """Return consistent dark scientific Plotly layout defaults matching THEME_TOKENS."""
    c = THEME_TOKENS["colors"]
    return {
        "paper_bgcolor": c["bg"],
        "plot_bgcolor": c["panel"],
        "font": {"color": c["text"], "family": "sans-serif", "size": 12},
    }
