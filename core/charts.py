"""Plotly figure builders (no Streamlit imports)."""
import pandas as pd
import plotly.express as px

COLORS = {"placed": "#4c78a8", "delivered": "#54a24b", "wip": "#e45756"}


def _tidy(fig, height=380):
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=50, b=10), legend_title_text="")
    return fig


def placed_vs_delivered(summ: pd.DataFrame, dim: str, title="Placed vs delivered vs WIP"):
    m = summ.melt(id_vars=dim, value_vars=["placed", "delivered", "wip"], var_name="measure",
                  value_name="samples")
    fig = px.bar(m, x=dim, y="samples", color="measure", barmode="group", title=title,
                 color_discrete_map=COLORS, category_orders={dim: list(summ[dim])})
    fig.update_xaxes(type="category", title=None)
    return _tidy(fig)


def metric_bar(summ: pd.DataFrame, dim: str, col: str, title: str, color="#4c78a8"):
    d = summ.dropna(subset=[col]).sort_values(col)
    fig = px.bar(d, x=col, y=dim, orientation="h", text=col, title=title)
    fig.update_traces(marker_color=color, textposition="outside")
    fig.update_yaxes(type="category", title=None)
    fig.update_xaxes(title=None)
    return _tidy(fig, height=max(300, 28 * len(d) + 110))


def monthly_lead_line(m: pd.DataFrame, group: str | None = None, title="Average lead days by month"):
    fig = px.line(m, x="month", y="avg_lead_days", color=group, markers=True, title=title,
                  hover_data=["completed"])
    fig.update_xaxes(title=None, dtick="M1", tickformat="%b-%y")
    fig.update_yaxes(title="avg lead days", rangemode="tozero")
    return _tidy(fig)


def monthly_volume(mc: pd.DataFrame, title="Samples placed vs delivered per month"):
    m = mc.melt(id_vars="month", value_vars=["placed", "delivered"], var_name="measure", value_name="samples")
    fig = px.bar(m, x="month", y="samples", color="measure", barmode="group", title=title,
                 color_discrete_map=COLORS)
    fig.update_xaxes(title=None, dtick="M1", tickformat="%b-%y")
    return _tidy(fig)


def backlog_line(b: pd.DataFrame, title="Open WIP at month end"):
    fig = px.area(b, x="month", y="open_wip", title=title)
    fig.update_traces(line_color="#e45756")
    fig.update_xaxes(title=None, dtick="M1", tickformat="%b-%y")
    return _tidy(fig)


def aging_bar(a: pd.DataFrame, by: str | None = None, title="WIP aging (days since order)"):
    fig = px.bar(a, x="aging_bucket", y="samples", color=by, title=title,
                 color_discrete_sequence=px.colors.qualitative.Set2 if by else ["#e45756"])
    fig.update_xaxes(title=None)
    return _tidy(fig)


def lead_hist(done: pd.DataFrame, threshold: int, title="Lead-day distribution (completed samples)"):
    fig = px.histogram(done, x="lead_days", nbins=30, title=title)
    fig.update_traces(marker_color="#4c78a8")
    fig.add_vline(x=threshold, line_dash="dash", line_color="#e45756",
                  annotation_text=f"{threshold}-day limit")
    fig.update_xaxes(title="lead days")
    return _tidy(fig)


def heatmap(piv: pd.DataFrame, title: str):
    fig = px.imshow(piv, text_auto=".0f", aspect="auto", color_continuous_scale="RdYlGn_r",
                    labels=dict(color="avg lead days"), title=title)
    fig.update_yaxes(type="category", title=None)
    return _tidy(fig, height=max(300, 34 * len(piv) + 120))


def pie(d: pd.DataFrame, names: str, values: str, title: str):
    return _tidy(px.pie(d, names=names, values=values, title=title, hole=0.45))


def supplier_scatter(s: pd.DataFrame, dim: str, title="Volume vs speed (bubble = critical WIP)"):
    d = s.dropna(subset=["avg_lead_days"]).copy()
    d["bubble"] = d["critical_wip"] + 1
    fig = px.scatter(d, x="placed", y="avg_lead_days", size="bubble", text=dim, title=title,
                     hover_data=["delivered", "wip", "critical_wip"])
    fig.update_traces(textposition="top center")
    fig.update_yaxes(title="avg lead days", rangemode="tozero")
    fig.update_xaxes(title="samples placed")
    return _tidy(fig, 420)
