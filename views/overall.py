import streamlit as st

from core import analytics, charts, config as cfg, ui

st.title("📈 Overall Analysis & Trends")
res, path = ui.load_data()
ui.data_banner(res, path)
df = analytics.prepare(res.orders)
fdf = ui.sidebar_filters(df, "overall")
if fdf.empty:
    st.warning("No samples match the current filters.")
    st.stop()

ui.kpi_block(fdf)
st.divider()
st.subheader("Key findings")
for line in analytics.insights(fdf, res.today):
    st.markdown(f"- {line}")
st.divider()

t1, t2, t3, t4, t5 = st.tabs(["📦 Volume & backlog", "⏱ Lead time", "⌛ WIP aging", "🧩 Mix", "🔥 Heatmaps"])
done = fdf[(fdf["status"] == "completed") & fdf["lead_days"].notna()]

with t1:
    mc = analytics.monthly_counts(fdf)
    if not mc.empty:
        ui.show_chart(charts.monthly_volume(mc))
    b = analytics.backlog_by_month(fdf, res.today)
    if not b.empty:
        ui.show_chart(charts.backlog_line(b))
    st.caption("Open WIP at month end excludes samples marked delivered but missing a D.C date (their timing is unknown).")

with t2:
    for col, title in (("completion_month", "Average lead days by completion month"),
                       ("order_month", "Average lead days by order month (cohort view)")):
        m = analytics.monthly_lead(fdf, col)
        if not m.empty:
            ui.show_chart(charts.monthly_lead_line(m, None, title))
    if not done.empty:
        ui.show_chart(charts.lead_hist(done, cfg.WIP_ALERT_DAYS))

with t3:
    a, b = st.columns(2)
    with a:
        ui.show_chart(charts.aging_bar(analytics.aging_table(fdf)))
    with b:
        ui.show_chart(charts.aging_bar(analytics.aging_table(fdf, "division"), "division", "WIP aging by division"))

with t4:
    a, b = st.columns(2)
    with a:
        ui.show_chart(charts.pie(fdf["TYPE"].value_counts().rename_axis("TYPE").reset_index(name="samples"),
                                 "TYPE", "samples", "Sample type mix"))
    with b:
        ui.show_chart(charts.pie(fdf["division"].value_counts().rename_axis("division").reset_index(name="samples"),
                                 "division", "samples", "Division mix"))
    s = analytics.summarise(fdf, "SUPPLIER")
    if s["avg_lead_days"].notna().any():
        ui.show_chart(charts.supplier_scatter(s, "SUPPLIER"))
    c = analytics.summarise(fdf, "CUSTOMER").head(10)
    ui.show_chart(charts.metric_bar(c, "CUSTOMER", "placed", "Top 10 customers by samples placed"))

with t5:
    by = st.radio("Group months by", ["Completion month", "Order month"], horizontal=True, key="ov_by")
    col = "completion_month" if by.startswith("Completion") else "order_month"
    shown = False
    for dim, lab in (("division", "Division"), ("SUPPLIER", "Supplier"), ("CUSTOMER", "Customer")):
        piv = analytics.heatmap_matrix(fdf, dim, col)
        if not piv.empty:
            shown = True
            ui.show_chart(charts.heatmap(piv, f"Avg lead days – {lab} × month"))
    if not shown:
        st.info("Not enough completed samples to draw heatmaps.")
