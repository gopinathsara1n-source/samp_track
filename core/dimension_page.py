"""One reusable analysis page used for DH, Customer and Supplier views."""
import pandas as pd
import streamlit as st

from . import analytics, charts, config as cfg, ui

SUMMARY_CONFIG = {
    "placed": st.column_config.NumberColumn("Placed"), "delivered": st.column_config.NumberColumn("Delivered"),
    "wip": "WIP", "critical_wip": st.column_config.NumberColumn(f"WIP > {cfg.WIP_ALERT_DAYS}d"),
    "avg_lead_days": st.column_config.NumberColumn("Avg lead days", format="%.1f"),
    "median_lead_days": st.column_config.NumberColumn("Median lead", format="%.1f"),
    "max_lead_days": st.column_config.NumberColumn("Max lead", format="%.0f"),
    "avg_wip_age": st.column_config.NumberColumn("Avg WIP age", format="%.1f"),
    "order_qty": st.column_config.NumberColumn("Order qty", format="%.0f"),
    "delivered_qty": st.column_config.NumberColumn("Delivered qty", format="%.0f"),
    "delivery_pct": st.column_config.NumberColumn("Delivered %", format="%.1f"),
    "need_attention": "Need attention",
}


def _top(summ: pd.DataFrame, key: str, label: str) -> pd.DataFrame:
    if len(summ) <= 3:
        return summ
    n = st.slider(f"Show top N {label} by samples placed", 3, len(summ), min(12, len(summ)), key=key)
    return summ.head(n)


def render(df: pd.DataFrame, dim: str, label: str, breakdowns: list, key: str):
    fdf = ui.sidebar_filters(df, key)
    if fdf.empty:
        st.warning("No samples match the current filters.")
        return
    entities = sorted(fdf[dim].astype(str).unique())
    sel = st.multiselect(f"Focus on specific {label} (leave empty for all)", entities, key=f"{key}_focus")
    scope = fdf[fdf[dim].isin(sel)] if sel else fdf
    ui.kpi_block(scope)
    st.divider()

    summ = analytics.summarise(fdf, dim)
    t1, t2, t3, t4, t5 = st.tabs(["📊 Comparison", "📈 Month-wise lead days", "🔎 Breakdowns",
                                  f"🚨 WIP > {cfg.WIP_ALERT_DAYS} days", "🗂 Data"])
    with t1:
        top = _top(summ, f"{key}_n", label)
        a, b = st.columns(2)
        with a:
            ui.show_chart(charts.placed_vs_delivered(top, dim, f"Placed vs delivered – by {label}"))
        with b:
            ui.show_chart(charts.metric_bar(top, dim, "avg_lead_days", f"Avg lead days (completed) – by {label}"))
        a, b = st.columns(2)
        with a:
            ui.show_chart(charts.metric_bar(top, dim, "critical_wip", f"WIP > {cfg.WIP_ALERT_DAYS} days – by {label}", "#e45756"))
        with b:
            ui.show_chart(charts.metric_bar(top, dim, "delivery_pct", f"Delivered % – by {label}", "#54a24b"))
        ui.show_df(summ, column_config=SUMMARY_CONFIG)
        ui.csv_button(summ, "⬇ Download summary (CSV)", f"{key}_summary.csv", f"{key}_sumdl")

    with t2:
        by = st.radio("Group months by", ["Completion month", "Order month"], horizontal=True, key=f"{key}_by",
                      help="Completion month = when the sample was delivered. Order month = when it was placed.")
        col = "completion_month" if by.startswith("Completion") else "order_month"
        if sel:
            m = analytics.monthly_lead(scope, col, group=dim)
            group = dim
        else:
            split = st.checkbox(f"Split the line by {label} (top 6 by volume)", key=f"{key}_split")
            if split:
                m = analytics.monthly_lead(fdf[fdf[dim].isin(summ[dim].head(6))], col, group=dim)
                group = dim
            else:
                m, group = analytics.monthly_lead(fdf, col), None
        if m.empty:
            st.info("No completed samples with a valid lead time in this selection.")
        else:
            ui.show_chart(charts.monthly_lead_line(m, group, f"Average lead days by {by.lower()}"))
        piv = analytics.heatmap_matrix(fdf, dim, col)
        if not piv.empty:
            ui.show_chart(charts.heatmap(piv, f"Avg lead days – {label} × month (top 12 by volume)"))
        mc = analytics.monthly_counts(scope)
        if not mc.empty:
            ui.show_chart(charts.monthly_volume(mc))

    with t3:
        st.caption("Breakdowns respect the filters and the focus selection above.")
        for col, lab in breakdowns:
            st.subheader(f"{lab}-wise" + (f" for selected {label}" if sel else ""))
            s = analytics.summarise(scope, col)
            top = _top(s, f"{key}_{col}_n", lab)
            a, b = st.columns(2)
            with a:
                ui.show_chart(charts.placed_vs_delivered(top, col, f"Placed vs delivered – by {lab}"))
            with b:
                ui.show_chart(charts.metric_bar(top, col, "avg_lead_days", f"Avg lead days – by {lab}"))
            ui.show_df(s, column_config=SUMMARY_CONFIG)

    with t4:
        ui.critical_table(scope, f"{key}_crit")

    with t5:
        ui.show_df(scope.drop(columns=["order_month", "completion_month"]))
        ui.csv_button(scope, "⬇ Download rows (CSV)", f"{key}_rows.csv", f"{key}_rowsdl")
