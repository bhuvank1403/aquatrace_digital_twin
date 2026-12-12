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
        "app_title": "28px",
        "page_heading": "24px",
        "section_heading": "18px",
        "component_heading": "15px",
        "body": "14px",
        "label": "12px",
        "metadata": "11px",
        "kpi_primary": "26px",
        "kpi_secondary": "18px",
    },
    "spacing": {
        "xs": "4px",
        "sm": "8px",
        "md": "12px",
        "lg": "16px",
        "xl": "24px",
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

.block-container {{
    padding-top: {s["lg"]};
    padding-bottom: {s["xl"]};
    max-width: 1440px;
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
