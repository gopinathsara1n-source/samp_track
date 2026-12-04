import pandas as pd
import streamlit as st

from core import analytics, charts, cleaning, config as cfg, ui

st.title("🧵 Sample Tracking System")
res, path = ui.load_data()
ui.data_banner(res, path)
df = analytics.prepare(res.orders)
fdf = ui.sidebar_filters(df, "home")

if fdf.empty:
    st.warning("No samples match the current filters.")
    st.stop()

st.subheader("Key metrics")
ui.kpi_block(fdf)
st.divider()

thr = cfg.WIP_ALERT_DAYS
crit = analytics.critical_wip(fdf)
st.subheader(f"🚨 Needs attention: samples still in WIP after {thr} days")
if crit.empty:
    st.success(f"Nothing has been in WIP for more than {thr} days in this selection.")
else:
    st.error(f"**{len(crit):,} samples** have been in WIP for more than {thr} days "
             f"(oldest: **{int(crit['wip_age_days'].max())} days**). Use the sidebar filters to narrow by DH, "
             f"customer or supplier.")
    tabs = st.tabs(["By DH", "By customer", "By supplier", "Aging"])
    for tab, (dim, lab) in zip(tabs[:3], [("DH", "DH"), ("CUSTOMER", "customer"), ("SUPPLIER", "supplier")]):
        with tab:
            s = analytics.summarise(fdf, dim)
            s = s[s["critical_wip"] > 0].sort_values("critical_wip", ascending=False).head(15)
            ui.show_chart(charts.metric_bar(s, dim, "critical_wip", f"Samples in WIP > {thr} days – by {lab}", "#e45756"))
    with tabs[3]:
        ui.show_chart(charts.aging_bar(analytics.aging_table(fdf)))
    ui.critical_table(fdf, "home_crit")

st.divider()
with st.expander(f"🧹 Data quality: {res.summary['order_rows_attention']:,} order rows and "
                 f"{res.summary['dispatch_rows_attention']:,} dispatch rows need attention"):
    s = res.summary
    st.write(f"{s['order_rows_ok']:,} of {s['order_rows_kept']:,} order rows are OK. Problem rows are kept in all "
             "tables (marked NEED ATTENTION) so nothing disappears silently; their blank values are never guessed.")
    if s["issue_counts"]:
        ui.show_df(pd.DataFrame(
            [{"Issue": k, "Rows": v} for k, v in s["issue_counts"].items()]))
        st.download_button("⬇ Download the list of rows to fix (Excel)", cleaning.attention_xlsx_bytes(res),
                           "rows_to_fix.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
