"""All metrics and aggregations. Pure pandas - no Streamlit imports, so it is easy to test."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as cfg

LABEL_COLS = ["DH", "division", "CUSTOMER", "SUPPLIER", "TYPE", "ARTICLE", "THICKNESS", "PUR/ JW"]
CRITICAL_COLS = ["PRPO/PO NO", "COLOURS", "Dated", "wip_age_days", "DH", "CUSTOMER", "SUPPLIER",
                 "TYPE", "ARTICLE", "Order Qty (DCM)", "data_quality", "attention_reason"]


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Give blank labels a visible name so they show up in charts instead of vanishing."""
    d = df.copy()
    for c in LABEL_COLS:
        if c in d.columns:
            d[c] = d[c].where(d[c] != "", "(BLANK)")
    return d


def _span(*series) -> pd.DatetimeIndex:
    vals = pd.concat([s.dropna() for s in series]) if series else pd.Series(dtype="datetime64[ns]")
    if vals.empty:
        return pd.DatetimeIndex([])
    return pd.date_range(vals.min(), vals.max(), freq="MS")


def monthly_counts(df: pd.DataFrame) -> pd.DataFrame:
    """Orders placed (by order month) vs orders delivered (by completion month)."""
    placed = df.groupby("order_month").size()
    delivered = df[df["status"] == "completed"].groupby("completion_month").size()
    idx = _span(df["order_month"], df.loc[df["status"] == "completed", "completion_month"])
    out = pd.DataFrame({"placed": placed.reindex(idx, fill_value=0),
                        "delivered": delivered.reindex(idx, fill_value=0)})
    out.index.name = "month"
    return out.reset_index()


def kpis(df: pd.DataFrame, threshold: int = cfg.WIP_ALERT_DAYS) -> dict:
    done = df["status"] == "completed"
    wip = df["status"] == "WIP"
    total = len(df)
    mc = monthly_counts(df)
    placed_m = df.groupby("order_month").size()
    placed_span = _span(df["order_month"])
    deliv_m = df[done].groupby("completion_month").size()
    deliv_span = _span(df.loc[done, "completion_month"])
    lead = df.loc[done, "lead_days"].dropna()
    return {
        "total": total,
        "delivered": int(done.sum()),
        "wip": int(wip.sum()),
        "delivery_pct": (done.sum() / total * 100) if total else np.nan,
        "critical": int((wip & (df["wip_age_days"] > threshold)).sum()),
        "avg_lead_completed": lead.mean() if len(lead) else np.nan,
        "median_lead_completed": lead.median() if len(lead) else np.nan,
        "avg_wip_age": df.loc[wip, "wip_age_days"].mean(),
        "oldest_wip": df.loc[wip, "wip_age_days"].max(),
        "avg_monthly_placed": placed_m.reindex(placed_span, fill_value=0).mean() if len(placed_span) else np.nan,
        "avg_monthly_delivered": deliv_m.reindex(deliv_span, fill_value=0).mean() if len(deliv_span) else np.nan,
        "within_sla_pct": (lead <= threshold).mean() * 100 if len(lead) else np.nan,
        "order_qty": df["Order Qty (DCM)"].sum(),
        "delivered_qty": df["delivered"].sum(),
        "attention_rows": int((df["data_quality"] != "OK").sum()),
        "this_month_placed": int(mc["placed"].iloc[-1]) if len(mc) else 0,
        "this_month_delivered": int(mc["delivered"].iloc[-1]) if len(mc) else 0,
    }


def summarise(df: pd.DataFrame, by, threshold: int = cfg.WIP_ALERT_DAYS) -> pd.DataFrame:
    """Placed / delivered / WIP / lead-day statistics per group."""
    d = df.assign(
        _done=(df["status"] == "completed").astype(int),
        _wip=(df["status"] == "WIP").astype(int),
        _crit=(df["wip_age_days"] > threshold).astype(int),
        _attn=(df["data_quality"] != "OK").astype(int),
    )
    g = d.groupby(by, observed=True).agg(
        placed=("_done", "size"), delivered=("_done", "sum"), wip=("_wip", "sum"),
        critical_wip=("_crit", "sum"), avg_lead_days=("lead_days", "mean"),
        median_lead_days=("lead_days", "median"), max_lead_days=("lead_days", "max"),
        avg_wip_age=("wip_age_days", "mean"), order_qty=("Order Qty (DCM)", "sum"),
        delivered_qty=("delivered", "sum"), need_attention=("_attn", "sum"),
    ).reset_index()
    g["delivery_pct"] = (g["delivered"] / g["placed"] * 100).round(1)
    for c in ("avg_lead_days", "median_lead_days", "avg_wip_age"):
        g[c] = g[c].round(1)
    return g.sort_values("placed", ascending=False).reset_index(drop=True)


def monthly_lead(df: pd.DataFrame, month_col: str = "completion_month", group: str | None = None):
    """Average lead days of completed orders per month (optionally per group)."""
    d = df[(df["status"] == "completed") & df["lead_days"].notna() & df[month_col].notna()]
    keys = [month_col] + ([group] if group else [])
    out = d.groupby(keys, observed=True).agg(avg_lead_days=("lead_days", "mean"),
                                             completed=("lead_days", "size")).reset_index()
    out = out.rename(columns={month_col: "month"})
    out["avg_lead_days"] = out["avg_lead_days"].round(1)
    return out.sort_values("month")


def heatmap_matrix(df: pd.DataFrame, dim: str, month_col: str = "completion_month", top_n: int = 12):
    m = monthly_lead(df, month_col, group=dim)
    if m.empty:
        return pd.DataFrame()
    top = df[dim].value_counts().head(top_n).index
    m = m[m[dim].isin(top)]
    piv = m.pivot_table(index=dim, columns="month", values="avg_lead_days")
    piv.columns = [c.strftime("%b-%y") for c in piv.columns]
    return piv


def backlog_by_month(df: pd.DataFrame, today: pd.Timestamp) -> pd.DataFrame:
    """Open WIP at the end of each month. Orders marked delivered without a D.C date are skipped."""
    d = df[df["Dated"].notna()]
    d = d[~((d["status"] == "completed") & d["completion_date"].isna())]
    if d.empty:
        return pd.DataFrame(columns=["month", "open_wip"])
    rows = []
    for m in pd.date_range(d["Dated"].min().to_period("M").start_time, today, freq="MS"):
        end = min(m + pd.offsets.MonthEnd(0), today)
        opened = d["Dated"] <= end
        closed = d["completion_date"].notna() & (d["completion_date"] <= end)
        rows.append((m, int((opened & ~closed).sum())))
    return pd.DataFrame(rows, columns=["month", "open_wip"])


def aging_table(df: pd.DataFrame, by: str | None = None) -> pd.DataFrame:
    w = df[df["status"] == "WIP"]
    keys = ([by] if by else []) + ["aging_bucket"]
    return w.groupby(keys, observed=False).size().rename("samples").reset_index()


def critical_wip(df: pd.DataFrame, threshold: int = cfg.WIP_ALERT_DAYS) -> pd.DataFrame:
    c = df[(df["status"] == "WIP") & (df["wip_age_days"] > threshold)]
    cols = [x for x in CRITICAL_COLS if x in c.columns]
    return c.sort_values("wip_age_days", ascending=False)[cols].reset_index(drop=True)


def insights(df: pd.DataFrame, today: pd.Timestamp, threshold: int = cfg.WIP_ALERT_DAYS, min_n: int = 5):
    """Plain-English findings for the overall-analysis page."""
    out = []
    k = kpis(df, threshold)
    if k["total"] == 0:
        return ["No data in the current selection."]
    out.append(f"{k['delivered']:,} of {k['total']:,} samples are delivered ({k['delivery_pct']:.0f}%); "
               f"{k['wip']:,} are still in WIP, of which {k['critical']:,} are older than {threshold} days.")
    if not np.isnan(k["within_sla_pct"]):
        out.append(f"{k['within_sla_pct']:.0f}% of completed samples were delivered within {threshold} days "
                   f"(average {k['avg_lead_completed']:.1f} days, median {k['median_lead_completed']:.1f}).")
    done = df[df["status"] == "completed"]
    for dim, label in (("SUPPLIER", "supplier"), ("DH", "DH"), ("CUSTOMER", "customer")):
        s = summarise(df, dim, threshold)
        ok = s[(s["delivered"] >= min_n) & s["avg_lead_days"].notna() & (s[dim] != "(BLANK)")]
        if len(ok) >= 2:
            slow, fast = ok.sort_values("avg_lead_days").iloc[-1], ok.sort_values("avg_lead_days").iloc[0]
            out.append(f"Slowest {label}: {slow[dim]} ({slow['avg_lead_days']:.1f} days avg); "
                       f"fastest: {fast[dim]} ({fast['avg_lead_days']:.1f} days).")
        worst = s.sort_values("critical_wip", ascending=False).iloc[0]
        if worst["critical_wip"] > 0:
            out.append(f"Most critical WIP by {label}: {worst[dim]} with {int(worst['critical_wip'])} samples "
                       f"older than {threshold} days.")
    m = monthly_lead(df, "completion_month")
    if len(m) >= 4:
        recent, prior = m.tail(3), m.iloc[-6:-3] if len(m) >= 6 else m.head(len(m) - 3)
        if len(prior):
            r = np.average(recent["avg_lead_days"], weights=recent["completed"])
            p = np.average(prior["avg_lead_days"], weights=prior["completed"])
            trend = "improved" if r < p else "worsened"
            out.append(f"Average lead time {trend}: {r:.1f} days over the last 3 completion months vs "
                       f"{p:.1f} days in the 3 months before.")
    mc = monthly_counts(df)
    if len(mc):
        peak = mc.loc[mc["placed"].idxmax()]
        out.append(f"Peak order month: {peak['month']:%b %Y} with {int(peak['placed'])} samples placed.")
    if k["attention_rows"]:
        out.append(f"{k['attention_rows']:,} rows are marked NEED ATTENTION - their lead days may be blank "
                   f"until the source data is corrected.")
    return out
