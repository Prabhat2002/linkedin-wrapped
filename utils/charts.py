"""Chart builders: Plotly (dashboard) and Matplotlib (PDF)."""
from __future__ import annotations

import io

import matplotlib

matplotlib.use("Agg")  # headless
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
import plotly.graph_objects as go  # noqa: E402

from config.settings import (GOLD, GREEN, MUTED, NAVY, NAVY_PANEL, PALETTE, ROSE, SAP_BLUE,  # noqa: E402
                             SAP_BLUE_LIGHT, TEXT)


# ----------------------------------------------------------------------------- Plotly
def _layout(fig: go.Figure, height: int = 300, title: str | None = None) -> go.Figure:
    fig.update_layout(
        height=height, title=dict(text=title, font=dict(size=14, color=TEXT)) if title else None,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=TEXT, family="Inter, Segoe UI, sans-serif"),
        margin=dict(l=10, r=10, t=40 if title else 10, b=10),
        legend=dict(orientation="h", y=-0.2), hoverlabel=dict(bgcolor=NAVY_PANEL),
    )
    fig.update_xaxes(showgrid=False, color=MUTED, zeroline=False)
    fig.update_yaxes(gridcolor="rgba(143,163,191,0.15)", color=MUTED, zeroline=False)
    return fig


def bar_by_month(df: pd.DataFrame, y: str = "count", title: str | None = None, color: str = SAP_BLUE_LIGHT,
                 height: int = 280) -> go.Figure:
    fig = go.Figure(go.Bar(x=df["month"], y=df[y], marker_color=color, hovertemplate="%{x|%b %Y}: %{y}<extra></extra>"))
    fig.update_xaxes(tickformat="%b")
    return _layout(fig, height, title)


def line_area(df: pd.DataFrame, y: str, title: str | None = None, color: str = GOLD, height: int = 280) -> go.Figure:
    fig = go.Figure(go.Scatter(x=df["month"], y=df[y], mode="lines", fill="tozeroy", line=dict(color=color, width=3),
                               fillcolor="rgba(240,171,0,0.15)", hovertemplate="%{x|%b %Y}: %{y:,}<extra></extra>"))
    fig.update_xaxes(tickformat="%b %Y")
    return _layout(fig, height, title)


def donut(labels, values, title: str | None = None, height: int = 280) -> go.Figure:
    fig = go.Figure(go.Pie(labels=list(labels), values=list(values), hole=0.62, sort=False,
                           marker=dict(colors=PALETTE, line=dict(color=NAVY, width=2)), textinfo="percent"))
    return _layout(fig, height, title)


def hbar(df: pd.DataFrame, label: str, value: str, title: str | None = None, color: str = SAP_BLUE_LIGHT,
         height: int | None = None) -> go.Figure:
    d = df.iloc[::-1]
    fig = go.Figure(go.Bar(x=d[value], y=d[label], orientation="h", marker_color=color,
                           hovertemplate="%{y}: %{x}<extra></extra>"))
    return _layout(fig, height or max(220, 34 * len(d) + 60), title)


def funnel(df: pd.DataFrame, title: str | None = None) -> go.Figure:
    fig = go.Figure(go.Funnel(y=df["stage"], x=df["count"], marker=dict(color=[SAP_BLUE_LIGHT, SAP_BLUE, GOLD, GREEN, ROSE][: len(df)]),
                              textfont=dict(color=NAVY)))
    return _layout(fig, 300, title)


def heatmap(grid: pd.DataFrame, title: str | None = None) -> go.Figure:
    fig = go.Figure(go.Heatmap(z=grid.values, x=[f"{h:02d}" for h in grid.columns], y=[d[:3] for d in grid.index],
                               colorscale=[[0, NAVY_PANEL], [0.5, SAP_BLUE], [1, GOLD]], showscale=False,
                               hovertemplate="%{y} %{x}:00 - %{z} msgs<extra></extra>"))
    fig.update_yaxes(autorange="reversed")
    return _layout(fig, 280, title)


def gauge(value: float, title: str) -> go.Figure:
    fig = go.Figure(go.Indicator(mode="gauge+number", value=value, title=dict(text=title, font=dict(size=14)),
                                 gauge=dict(axis=dict(range=[0, 100]), bar=dict(color=GOLD), bgcolor=NAVY_PANEL)))
    return _layout(fig, 230)


# ----------------------------------------------------------------------------- Matplotlib (PDF)
def _mpl_style(ax) -> None:
    ax.set_facecolor("white")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color("#B8C4D6")
    ax.spines["bottom"].set_color("#B8C4D6")
    ax.tick_params(colors="#44546A", labelsize=8)
    ax.yaxis.grid(True, color="#E6EBF2", linewidth=0.8)
    ax.set_axisbelow(True)


def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return buf.getvalue()


def mpl_monthly_bar(df: pd.DataFrame, title: str, color: str = SAP_BLUE) -> bytes:
    fig, ax = plt.subplots(figsize=(6.4, 1.9))
    _mpl_style(ax)
    ax.bar(df["month"].dt.strftime("%b"), df["count"], color=color, width=0.65)
    ax.set_title(title, loc="left", fontsize=10, color="#0B1F3A", fontweight="bold")
    return _png(fig)


def mpl_line(df: pd.DataFrame, y: str, title: str, color: str = GOLD) -> bytes:
    fig, ax = plt.subplots(figsize=(6.4, 1.9))
    _mpl_style(ax)
    ax.plot(df["month"].dt.strftime("%b %y"), df[y], color=color, linewidth=2.5)
    ax.fill_between(range(len(df)), df[y], color=color, alpha=0.15)
    ax.set_title(title, loc="left", fontsize=10, color="#0B1F3A", fontweight="bold")
    step = max(1, len(df) // 8)
    ax.set_xticks(range(0, len(df), step))
    ax.set_xticklabels(df["month"].dt.strftime("%b %y").iloc[::step])
    return _png(fig)


def mpl_hbar(df: pd.DataFrame, label: str, value: str, title: str, color: str = SAP_BLUE) -> bytes:
    d = df.iloc[::-1]
    fig, ax = plt.subplots(figsize=(6.4, max(1.8, 0.34 * len(d) + 0.8)))
    _mpl_style(ax)
    ax.yaxis.grid(False)
    ax.xaxis.grid(True, color="#E6EBF2", linewidth=0.8)
    ax.barh(d[label].astype(str).str.slice(0, 38), d[value], color=color, height=0.6)
    ax.set_title(title, loc="left", fontsize=10, color="#0B1F3A", fontweight="bold")
    return _png(fig)


def mpl_donut(labels, values, title: str) -> bytes:
    fig, ax = plt.subplots(figsize=(4.2, 2.2))
    wedges, *_ = ax.pie(values, colors=["#4DA3FF", "#F0AB00", "#3FB68B", "#E0607E", "#9B8CFF", "#5CD6D6"][: len(values)],
                        wedgeprops=dict(width=0.38, edgecolor="white"), startangle=90, counterclock=False)
    ax.legend(wedges, [f"{l} ({v})" for l, v in zip(labels, values)], loc="center left", bbox_to_anchor=(1, 0.5),
              fontsize=8, frameon=False)
    ax.set_title(title, loc="left", fontsize=10, color="#0B1F3A", fontweight="bold")
    return _png(fig)


def mpl_heatmap(grid: pd.DataFrame, title: str) -> bytes:
    fig, ax = plt.subplots(figsize=(6.4, 1.9))
    ax.imshow(grid.values, aspect="auto", cmap="Blues")
    ax.set_yticks(range(len(grid.index)))
    ax.set_yticklabels([d[:3] for d in grid.index], fontsize=8)
    ax.set_xticks(range(0, 24, 3))
    ax.set_xticklabels([f"{h:02d}" for h in range(0, 24, 3)], fontsize=8)
    ax.set_title(title, loc="left", fontsize=10, color="#0B1F3A", fontweight="bold")
    for s in ax.spines.values():
        s.set_visible(False)
    return _png(fig)


def mpl_funnel(df: pd.DataFrame, title: str) -> bytes:
    d = df.iloc[::-1]
    fig, ax = plt.subplots(figsize=(6.4, 1.9))
    _mpl_style(ax)
    ax.yaxis.grid(False)
    ax.barh(d["stage"], d["count"], color=["#E0607E", "#3FB68B", "#F0AB00", "#0A6ED1", "#4DA3FF"][: len(d)][::-1], height=0.6)
    for i, v in enumerate(d["count"]):
        ax.text(v, i, f" {v}", va="center", fontsize=8, color="#0B1F3A")
    ax.set_title(title, loc="left", fontsize=10, color="#0B1F3A", fontweight="bold")
    return _png(fig)

