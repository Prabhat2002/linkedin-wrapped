"""Shared UI pieces: theme CSS, KPI cards, banners."""
from __future__ import annotations

from html import escape

import streamlit as st

from config.settings import GOLD, MUTED, NAVY, NAVY_LIGHT, NAVY_PANEL, SAP_BLUE, SAP_BLUE_LIGHT, TEXT
from utils.helpers import NOT_ACCESSIBLE

CSS = f"""
<style>
:root {{ --navy:{NAVY}; --panel:{NAVY_PANEL}; --line:{NAVY_LIGHT}; --blue:{SAP_BLUE}; --sky:{SAP_BLUE_LIGHT};
        --gold:{GOLD}; --text:{TEXT}; --muted:{MUTED}; }}
.stApp {{ background: radial-gradient(1200px 600px at 85% -10%, rgba(10,110,209,.28), transparent 60%),
                     radial-gradient(900px 500px at -10% 110%, rgba(240,171,0,.10), transparent 60%), var(--navy); }}
.block-container {{ padding-top: 2.2rem; max-width: 1180px; }}
h1, h2, h3 {{ letter-spacing: -0.01em; }}
.lw-hero {{ padding: 2.2rem 0 1rem 0; }}
.lw-eyebrow {{ color: var(--gold); font-weight: 700; letter-spacing: .28em; font-size: .8rem; }}
.lw-title {{ font-size: clamp(2.2rem, 6vw, 4.2rem); font-weight: 800; line-height: 1.05; margin: .3rem 0 .6rem 0;
            background: linear-gradient(90deg, #fff, var(--sky) 60%, var(--gold)); -webkit-background-clip: text;
            background-clip: text; color: transparent; }}
.lw-sub {{ color: var(--muted); font-size: 1.15rem; max-width: 46rem; }}
.lw-card {{ background: linear-gradient(180deg, rgba(27,58,102,.55), rgba(18,41,74,.9)); border: 1px solid var(--line);
           border-radius: 18px; padding: 1.1rem 1.2rem; height: 100%; }}
.lw-card h4 {{ margin: 0 0 .25rem 0; color: var(--text); }}
.lw-card p {{ margin: 0; color: var(--muted); font-size: .92rem; }}
.lw-kpi {{ background: linear-gradient(180deg, rgba(27,58,102,.6), rgba(18,41,74,.95)); border: 1px solid var(--line);
          border-top: 3px solid var(--gold); border-radius: 16px; padding: .9rem 1rem; min-height: 98px; }}
.lw-kpi .v {{ font-size: 2rem; font-weight: 800; color: #fff; line-height: 1.1; }}
.lw-kpi .l {{ color: var(--muted); font-size: .74rem; letter-spacing: .12em; text-transform: uppercase; margin-top: .2rem; }}
.lw-kpi .s {{ color: var(--sky); font-size: .8rem; margin-top: .15rem; }}
.lw-pill {{ display:inline-block; padding:.15rem .6rem; border-radius:999px; font-size:.75rem; font-weight:700;
           background: rgba(240,171,0,.16); color: var(--gold); border:1px solid rgba(240,171,0,.4); margin-right:.4rem; }}
.lw-pill.blue {{ background: rgba(77,163,255,.14); color: var(--sky); border-color: rgba(77,163,255,.4); }}
.lw-story {{ font-size: 1.12rem; line-height: 1.65; color: var(--text); border-left: 4px solid var(--gold);
            padding: .2rem 0 .2rem 1rem; }}
.lw-insight {{ background: rgba(18,41,74,.8); border:1px solid var(--line); border-radius: 14px; padding:.8rem 1rem; margin-bottom:.6rem; }}
.lw-insight b {{ color: #fff; }} .lw-insight span {{ color: var(--muted); }}
.lw-btn {{ display:inline-block; padding:.7rem 1.3rem; border-radius:12px; background: var(--blue); color:#fff !important;
          font-weight:700; text-decoration:none !important; border:1px solid var(--sky); }}
.lw-btn:hover {{ background:#0b82f0; }}
.lw-na {{ border:1px dashed var(--line); border-radius:14px; padding:1rem 1.2rem; color: var(--muted); background: rgba(18,41,74,.5); }}
div[data-testid="stTabs"] button {{ font-weight: 600; }}
.stButton > button[kind="primary"] {{ background: linear-gradient(90deg, var(--blue), #0b82f0); border: 0; font-weight: 700; }}
@media (max-width: 640px) {{ .block-container {{ padding: 1rem .8rem; }} .lw-kpi .v {{ font-size: 1.5rem; }} }}
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def kpi(label: str, value: str, sub: str = "") -> str:
    s = f'<div class="s">{escape(sub)}</div>' if sub else ""
    return f'<div class="lw-kpi"><div class="v">{escape(value)}</div><div class="l">{escape(label)}</div>{s}</div>'


def kpi_row(items: list[tuple[str, str, str]], per_row: int = 4) -> None:
    for i in range(0, len(items), per_row):
        cols = st.columns(per_row)
        for col, (label, value, sub) in zip(cols, items[i:i + per_row]):
            col.markdown(kpi(label, value, sub), unsafe_allow_html=True)
        st.write("")


def card(title: str, body: str) -> str:
    return f'<div class="lw-card"><h4>{escape(title)}</h4><p>{escape(body)}</p></div>'


def not_accessible(message: str | None = None) -> None:
    st.markdown(f'<div class="lw-na">{escape(message or NOT_ACCESSIBLE)}</div>', unsafe_allow_html=True)


def pill(text: str, blue: bool = False) -> str:
    return f'<span class="lw-pill{" blue" if blue else ""}">{escape(text)}</span>'


def demo_banner() -> None:
    st.warning("DEMO MODE - every number below comes from synthetic, fictional data. It says nothing about you.", icon="\u26a0\ufe0f")
