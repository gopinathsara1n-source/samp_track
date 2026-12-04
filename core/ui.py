"""Streamlit helpers shared by every page: data loading, filters, KPI cards, tables."""
import numpy as np
import pandas as pd
import streamlit as st

from . import analytics, cleaning, config as cfg, data_store


# ---------------------------------------------------------------- compatibility wrappers
def show_chart(fig):
    try:
        st.plotly_chart(fig, width="stretch")
    except TypeError:
        st.plotly_chart(fig, use_container_width=True)


def show_df(df, **kwargs):
    try:
        st.dataframe(df, width="stretch", hide_index=True, **kwargs)
    except TypeError:
        st.dataframe(df, use_container_width=True, hide_index=True, **kwargs)


def csv_button(df: pd.DataFrame, label: str, file_name: str, key: str):
    st.download_button(label, df.to_csv(index=False).encode("utf-8-sig"), file_name, "text/csv", key=key)


def num(x, digits=1, suffix=""):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "–"
    return f"{x:,.{digits}f}{suffix}"


# ---------------------------------------------------------------- data loading
@st.cache_data(show_spinner="Reading and cleaning the workbook…")
def _load(path_str: str, mtime: float, day: str):
    return cleaning.build_dataset(path_str, today=pd.Timestamp(day))


def load_data():
    """Cleaned data (CleaningResult) + path. Draws a friendly message and stops on failure."""
    path = data_store.current_file()
    if path is None:
        st.warning("No data file found yet. Open **Update Data** and upload the workbook.")
        st.stop()
    err = None
    try:
        res = _load(str(path), path.stat().st_mtime, str(pd.Timestamp.today().date()))
    except cleaning.DataSchemaError as e:
        err, res = e, None
    except Exception as e:                                   # unexpected - show, don't crash
        err, res = e, None
    if err is not None:
        st.error("The data file could not be processed.")
        st.markdown(f"**Reason:** {err}")
        st.caption("Fix the workbook (or upload a corrected one on the **Update Data** page) and reload.")
        if not isinstance(err, cleaning.DataSchemaError):
            st.exception(err)
        st.stop()
    return res, path


def data_banner(res, path):
    meta = data_store.read_meta()
    if data_store.is_demo(path):
        st.info("Showing **demo data**. Sign in on the *Update Data* page to publish your real workbook.")
    else:
        who = f" by {meta['uploaded_by']}" if meta.get("uploaded_by") else ""
        when = f" on {meta['uploaded_at']}" if meta.get("uploaded_at") else ""
        st.caption(f"Source: **{meta.get('original_name', path.name)}**{who}{when} · "
                   f"orders sheet '{res.summary['orders_sheet']}' · as of {res.today:%d-%b-%Y}")
    for w in res.warnings:
        st.warning(w)


# ---------------------------------------------------------------- filters
def sidebar_filters(df: pd.DataFrame, key: str, cols=("DH", "CUSTOMER", "SUPPLIER", "TYPE")) -> pd.DataFrame:
    st.sidebar.header("Filters")
    d = df
    dated = d["Dated"].dropna()
    if not dated.empty:
        lo, hi = dated.min().date(), dated.max().date()
        rng = st.sidebar.date_input("Order date range", value=(lo, hi), min_value=lo, max_value=hi,
                                    key=f"{key}_date")
        if isinstance(rng, (tuple, list)) and len(rng) == 2 and (rng[0] != lo or rng[1] != hi):
            d = d[(d["Dated"] >= pd.Timestamp(rng[0])) & (d["Dated"] <= pd.Timestamp(rng[1]))]
    labels = {"DH": "DH", "CUSTOMER": "Customer", "SUPPLIER": "Supplier", "TYPE": "Sample type",
              "division": "Division"}
    for c in cols:
        options = sorted(d[c].astype(str).unique())
        picked = st.sidebar.multiselect(labels.get(c, c), options, key=f"{key}_{c}")
        if picked:
            d = d[d[c].isin(picked)]
    if st.sidebar.checkbox("Exclude rows that NEED ATTENTION", value=False, key=f"{key}_excl",
                           help="Hide rows with data problems from every number on this page."):
        d = d[d["data_quality"] == "OK"]
    return d


# ---------------------------------------------------------------- KPI cards
def kpi_block(df: pd.DataFrame, detailed: bool = True):
    k = analytics.kpis(df)
    thr = cfg.WIP_ALERT_DAYS
    c = st.columns(4)
    c[0].metric("Total samples", f"{k['total']:,}")
    c[1].metric("Delivered", f"{k['delivered']:,}", f"{num(k['delivery_pct'], 0)}% of total", delta_color="off")
    c[2].metric("In WIP", f"{k['wip']:,}")
    c[3].metric(f"WIP > {thr} days", f"{k['critical']:,}", help="Still in WIP more than the alert limit after order date.")
    c = st.columns(4)
    c[0].metric("Avg lead days (completed)", num(k["avg_lead_completed"]), help="Order date → first dispatch (D.C date).")
    c[1].metric("Avg age of WIP (days)", num(k["avg_wip_age"]), help="Today − order date, for open samples.")
    c[2].metric("Avg monthly orders placed", num(k["avg_monthly_placed"], 0))
    c[3].metric("Avg monthly delivered", num(k["avg_monthly_delivered"], 0))
    if detailed:
        c = st.columns(4)
        c[0].metric(f"Delivered within {thr} days", num(k["within_sla_pct"], 0, "%"))
        c[1].metric("Oldest WIP (days)", num(k["oldest_wip"], 0))
        c[2].metric("Order qty (DCM)", num(k["order_qty"], 0), f"delivered {num(k['delivered_qty'], 0)}", delta_color="off")
        c[3].metric("Rows needing attention", f"{k['attention_rows']:,}")


# ---------------------------------------------------------------- tables
def critical_table(df: pd.DataFrame, key: str, height: int = 420):
    crit = analytics.critical_wip(df)
    if crit.empty:
        st.success(f"No samples have been in WIP for more than {cfg.WIP_ALERT_DAYS} days in this selection. 🎉")
        return crit
    maxv = int(max(crit["wip_age_days"].max(), cfg.WIP_ALERT_DAYS + 1))
    show_df(crit, height=height, column_config={
        "PRPO/PO NO": "PO no", "COLOURS": "Colour",
        "Dated": st.column_config.DateColumn("Order date", format="DD-MMM-YYYY"),
        "wip_age_days": st.column_config.ProgressColumn("Days in WIP", min_value=0, max_value=maxv, format="%d"),
        "Order Qty (DCM)": st.column_config.NumberColumn("Order qty", format="%.0f"),
        "data_quality": "Data quality", "attention_reason": "Attention reason"})
    csv_button(crit, "⬇ Download this list (CSV)", f"critical_wip_{pd.Timestamp.today():%Y%m%d}.csv", f"{key}_dl")
    return crit
