"""Reusable AquaTrace UI presentation components."""

from __future__ import annotations

import html
from typing import Literal

import streamlit as st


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
