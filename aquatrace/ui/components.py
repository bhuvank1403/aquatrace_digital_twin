"""Reusable AquaTrace UI presentation components."""

from __future__ import annotations

import html
import json
import pathlib
from typing import Literal

import plotly
import plotly.graph_objects as go
import streamlit as st

_PLOTLY_MIN_JS_PATH = pathlib.Path(plotly.__file__).parent / "package_data" / "plotly.min.js"
_PERSISTENT_PLOTLY_COMPONENT = None


def _get_persistent_plotly_component():
    """Register singleton st.components.v2 Plotly.react wrapper so WebGL canvas persists across ticks."""
    global _PERSISTENT_PLOTLY_COMPONENT
    if _PERSISTENT_PLOTLY_COMPONENT is None:
        plotly_src = _PLOTLY_MIN_JS_PATH.read_text(encoding="utf-8")
        js_code = (
            "if (!window.Plotly) {\n"
            "  (function() {\n"
            f"{plotly_src}\n"
            "  }).call(window);\n"
            "}\n"
            "export default function(component) {\n"
            "  const { data, parentElement } = component;\n"
            "  let div = parentElement.querySelector('.aq-persistent-plotly');\n"
            "  if (!div) {\n"
            "    div = document.createElement('div');\n"
            "    div.className = 'aq-persistent-plotly';\n"
            "    div.style.width = '100%';\n"
            "    parentElement.appendChild(div);\n"
            "  }\n"
            "  if (!div.__aqRo && typeof ResizeObserver !== 'undefined') {\n"
            "    div.__aqRo = new ResizeObserver(() => {\n"
            "      if (window.Plotly && div.data && div.isConnected) {\n"
            "        window.Plotly.Plots.resize(div);\n"
            "      }\n"
            "    });\n"
            "    div.__aqRo.observe(div);\n"
            "  }\n"
            "  const spec = data && data.spec ? data.spec : null;\n"
            "  if (spec && window.Plotly) {\n"
            "    const layout = Object.assign({}, spec.layout || {});\n"
            "    const h = data.height || layout.height || 520;\n"
            "    div.style.height = h + 'px';\n"
            "    window.Plotly.react(\n"
            "      div,\n"
            "      spec.data || [],\n"
            "      layout,\n"
            "      data.config || { responsive: true, displaylogo: false }\n"
            "    );\n"
            "  }\n"
            "}\n"
        )
        _PERSISTENT_PLOTLY_COMPONENT = st.components.v2.component(
            "aquatrace_persistent_plotly",
            js=js_code,
            isolate_styles=False,
        )
    return _PERSISTENT_PLOTLY_COMPONENT


def render_persistent_plotly_chart(
    fig: go.Figure,
    *,
    key: str,
    height: int | None = None,
) -> None:
    """Render Plotly figure with in-place Plotly.react updates (prevents WebGL canvas remount flicker)."""
    comp = _get_persistent_plotly_component()
    spec = json.loads(fig.to_json())
    eff_height = int(height or spec.get("layout", {}).get("height") or 520)
    comp(
        key=key,
        data={
            "spec": spec,
            "height": eff_height,
            "config": {"responsive": True, "displaylogo": False},
        },
    )


StatusTone = Literal["normal", "warning", "critical", "info", "neutral"]


def status_pill_html(label: str, tone: StatusTone = "neutral", symbol: str = "") -> str:
    """Return accessible status pill HTML (symbol + text + semantic color)."""
    safe_label = html.escape(str(label))
    safe_sym = f"{html.escape(symbol)} " if symbol else ""
    return f'<span class="aq-pill aq-pill-{tone}">{safe_sym}{safe_label}</span>'


def render_status_pill(label: str, tone: StatusTone = "neutral", symbol: str = "") -> None:
    st.markdown(status_pill_html(label, tone=tone, symbol=symbol), unsafe_allow_html=True)


def render_page_header(title: str, subtitle: str, badge_html: str = "") -> None:
    safe_title = html.escape(title)
    safe_sub = html.escape(subtitle)
    st.markdown(
        f'<div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap;margin-bottom:8px;">'
        f'<div><div class="aq-page-heading">{safe_title}</div><div class="aq-subtitle">{safe_sub}</div></div>'
        f'<div>{badge_html}</div></div>',
        unsafe_allow_html=True,
    )


def render_section_heading(title: str, subtitle: str | None = None) -> None:
    safe_title = html.escape(title)
    sub_html = f'<div class="aq-meta" style="margin-bottom:8px;">{html.escape(subtitle)}</div>' if subtitle else ""
    st.markdown(f'<div class="aq-section-heading">{safe_title}</div>{sub_html}', unsafe_allow_html=True)


def render_kpi_row(items: list[dict[str, object]]) -> None:
    """Render compact numerical KPI cards (never use for long non-numerical strings)."""
    cards: list[str] = []
    for item in items:
        label = html.escape(str(item.get("label", "")))
        value = html.escape(str(item.get("value", "—")))
        sub = item.get("sub")
        secondary = bool(item.get("secondary", False))
        val_cls = "aq-kpi-value-secondary" if secondary else "aq-kpi-value"
        sub_html = f'<div class="aq-kpi-sub">{html.escape(str(sub))}</div>' if sub else ""
        cards.append(
            f'<div class="aq-kpi-card">'
            f'<div class="aq-kpi-label">{label}</div>'
            f'<div class="{val_cls}">{value}</div>'
            f'{sub_html}</div>'
        )
    st.markdown(f'<div class="aq-kpi-grid">{"".join(cards)}</div>', unsafe_allow_html=True)


def render_metadata_grid(rows: list[tuple[str, str]]) -> None:
    """Render wrapping key-value metadata cells cleanly without truncation."""
    cells = [
        f'<div><div class="aq-kv-label">{html.escape(str(k))}</div>'
        f'<div class="aq-kv-val">{html.escape(str(v))}</div></div>'
        for k, v in rows
    ]
    st.markdown(f'<div class="aq-kv-grid">{"".join(cells)}</div>', unsafe_allow_html=True)


def render_empty_state(title: str, message: str) -> None:
    st.markdown(
        f'<div class="aq-kpi-card" style="text-align:left;padding:16px;">'
        f'<div class="aq-card-title" style="margin-bottom:4px;">{html.escape(title)}</div>'
        f'<div class="aq-subtitle">{html.escape(message)}</div></div>',
        unsafe_allow_html=True,
    )


def render_well_card_header(
    display_name: str,
    internal_id: str,
    aquifer_name: str,
    status_label: str,
    status_tone: StatusTone,
    status_symbol: str,
) -> None:
    pill = status_pill_html(status_label, tone=status_tone, symbol=status_symbol)
    st.markdown(
        f'<div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:8px;">'
        f'<div><div class="aq-card-title">{html.escape(display_name)}</div>'
        f'<div class="aq-meta">ID: {html.escape(internal_id)} &bull; Aquifer: {html.escape(aquifer_name)}</div></div>'
        f'<div>{pill}</div></div>',
        unsafe_allow_html=True,
    )
