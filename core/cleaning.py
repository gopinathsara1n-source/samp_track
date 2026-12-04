"""Fault-tolerant cleaning pipeline (built on the original baseline logic).

Principles
----------
* One bad cell never stops the report: every row-level problem is recorded, not raised.
* Problem rows stay in the output with ``data_quality = NEED ATTENTION`` and a plain-English
  ``attention_reason`` (with the Excel row number) so the user can correct the source file.
* Nothing wrong is silently turned into something valid-looking: unparseable dates stay NaT,
  non-numeric quantities stay NaN, and lead days are left blank instead of being guessed.
* Only genuine structural problems (a required column or sheet cannot be found) raise
  ``DataSchemaError`` - there is nothing sensible to compute in that case.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as cfg


class DataSchemaError(Exception):
    """The workbook structure is unusable (missing sheet / required columns)."""


_EXCEL_EPOCH = pd.Timestamp("1899-12-30")
_BLANKS = {"", "NAN", "NONE", "NAT", "NULL", "NA", "N/A", "-", "--"}

TEXT_COLS = ["PRPO/PO NO", "TYPE", "PUR/ JW", "THICKNESS", "DH", "CUSTOMER", "ARTICLE",
             "COLOURS", "SUPPLIER"]
QTY_COLS = ["Order Qty (DCM)", "BLR Net Del. (DCM)", "Delhi Net Del. (DCM)"]
AGING_BINS = [-np.inf, 7, 12, 20, 30, 60, np.inf]
AGING_LABELS = ["0-7", "8-12", "13-20", "21-30", "31-60", "60+"]

ORDER_COLUMNS = [
    "source_row", "data_quality", "attention_reason", "PRPO/PO NO", "COLOURS", "match_key",
    "Dated", "TYPE", "PUR/ JW", "THICKNESS", "DH", "division", "CUSTOMER", "ARTICLE",
    "SUPPLIER", "Order Qty (DCM)", "BLR Net Del. (DCM)", "Delhi Net Del. (DCM)", "delivered",
    "status", "completion_date", "dc_rows", "dispatch_pcs", "lead_days", "wip_age_days",
    "Lead Time", "critical_wip", "aging_bucket", "order_month", "completion_month",
]


# --------------------------------------------------------------------------- helpers
def _normkey(s) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(s).upper())


def _is_blank(v) -> bool:
    if isinstance(v, str):
        return v.strip().upper() in _BLANKS
    try:
        return bool(pd.isna(v))
    except (TypeError, ValueError):
        return False


def _to_text(v) -> str:
    if _is_blank(v):
        return ""
    if isinstance(v, (float, np.floating)) and float(v).is_integer():
        return str(int(v))               # 12345.0 -> "12345" so keys match across sheets
    return re.sub(r"\s+", " ", str(v)).strip().upper()


def _raw_text(v) -> str:
    return "" if _is_blank(v) else str(v).strip()


def _parse_date_one(v):
    """Return (Timestamp | NaT, 'ok' | 'blank' | 'invalid')."""
    if _is_blank(v):
        return pd.NaT, "blank"
    ts = None
    try:
        if isinstance(v, (pd.Timestamp, datetime, date, np.datetime64)):
            ts = pd.Timestamp(v)
        elif isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, bool):
            if 20000 <= float(v) <= 80000:                       # Excel serial date
                ts = _EXCEL_EPOCH + pd.Timedelta(days=float(v))
        elif isinstance(v, str):
            s = v.strip()
            try:
                f = float(s)
                if 20000 <= f <= 80000:
                    ts = _EXCEL_EPOCH + pd.Timedelta(days=f)
            except ValueError:
                for fmt in cfg.DATE_FORMATS:
                    try:
                        ts = pd.Timestamp(datetime.strptime(s, fmt))
                        break
                    except ValueError:
                        continue
    except (ValueError, OverflowError, TypeError):
        ts = None
    if ts is None or pd.isna(ts) or not (2000 <= ts.year <= 2100):
        return pd.NaT, "invalid"
    return ts.normalize(), "ok"


def parse_dates(series: pd.Series):
    res = [_parse_date_one(v) for v in series.tolist()]
    dates = pd.to_datetime(pd.Series([r[0] for r in res], index=series.index, dtype="object"))
    status = pd.Series([r[1] for r in res], index=series.index, dtype="object")
    return dates, status


def _parse_num_one(v):
    if _is_blank(v):
        return np.nan, "blank"
    if isinstance(v, bool):
        return np.nan, "invalid"
    if isinstance(v, (int, float, np.integer, np.floating)):
        f = float(v)
        return (f, "ok") if np.isfinite(f) else (np.nan, "invalid")
    if isinstance(v, str):
        try:
            f = float(v.strip().replace(",", ""))
            return (f, "ok") if np.isfinite(f) else (np.nan, "invalid")
        except ValueError:
            return np.nan, "invalid"
    return np.nan, "invalid"


def parse_numeric(series: pd.Series):
    res = [_parse_num_one(v) for v in series.tolist()]
    vals = pd.Series([r[0] for r in res], index=series.index, dtype="float64")
    status = pd.Series([r[1] for r in res], index=series.index, dtype="object")
    return vals, status


class IssueLog:
    """Collects per-row problems; turns them into data_quality / attention_reason."""

    def __init__(self, index):
        self._reasons = {i: [] for i in index}
        self.counts: Counter = Counter()

    def add(self, mask, category: str, detail=None):
        mask = pd.Series(mask).fillna(False).astype(bool)
        hit = mask[mask].index
        if len(hit):
            self.counts[category] += len(hit)
        for i in hit:
            d = detail.loc[i] if isinstance(detail, pd.Series) else detail
            if isinstance(d, str) and d:
                self._reasons[i].append(f"{category}: {d}")
            else:
                self._reasons[i].append(category)

    def frame(self, index) -> pd.DataFrame:
        reasons = pd.Series(["; ".join(self._reasons[i]) for i in index], index=index)
        quality = pd.Series(np.where(reasons == "", "OK", "NEED ATTENTION"), index=index)
        return pd.DataFrame({"data_quality": quality, "attention_reason": reasons})


# --------------------------------------------------------------------------- reading
def _standardize(df: pd.DataFrame, spec: dict):
    lookup = {}
    for canon, (aliases, _) in spec.items():
        for a in [canon] + list(aliases):
            lookup.setdefault(_normkey(a), canon)
    rename, seen = {}, set()
    for col in df.columns:
        canon = lookup.get(_normkey(col))
        if canon and canon not in seen:
            rename[col] = canon
            seen.add(canon)
    df = df.rename(columns=rename)
    missing_req = [c for c, (_, req) in spec.items() if req and c not in seen]
    missing_opt = [c for c, (_, req) in spec.items() if not req and c not in seen]
    return df, missing_req, missing_opt


def _engine(path: Path) -> str:
    return "pyxlsb" if path.suffix.lower() == ".xlsb" else "openpyxl"


def _locate(xl, spec, pref_idx, pref_header, label):
    """Find the sheet holding `spec`'s required columns: preferred position first, then scan."""
    names = xl.sheet_names
    attempts = []
    if 0 <= pref_idx < len(names):
        attempts.append((pref_idx, pref_header))
    attempts += [(i, h) for i in range(len(names)) for h in (0, 1, 2, 3) if (i, h) not in attempts]
    first_missing = None
    for i, h in attempts:
        try:
            df = xl.parse(sheet_name=i, header=h, dtype=object)
        except Exception:
            continue
        df, missing, missing_opt = _standardize(df, spec)
        if not missing:
            return df, names[i], h, missing_opt
        if first_missing is None:
            first_missing = (names[i], missing)
    detail = f" Closest sheet '{first_missing[0]}' lacks: {first_missing[1]}." if first_missing else ""
    raise DataSchemaError(
        f"Could not find the {label} sheet with the required columns "
        f"{[c for c, (_, r) in spec.items() if r]}.{detail} Sheets found: {names}")


# --------------------------------------------------------------------------- cleaning
def clean_orders(raw: pd.DataFrame, today: pd.Timestamp, header_row: int = 0):
    """Baseline `clean_sheet1`, made fault tolerant. Returns (df, IssueLog, info)."""
    df = raw.copy()
    df["source_row"] = np.arange(len(df)) + header_row + 2          # Excel row number
    for c in cfg.ORDER_SPEC:
        if c not in df.columns:                                      # optional column absent
            df[c] = np.nan
    df = df[list(cfg.ORDER_SPEC) + ["source_row"]].reset_index(drop=True)

    # raw copies for error messages
    df["_dated_raw"] = df["Dated"].map(_raw_text)
    qty_raw = {c: df[c].map(_raw_text) for c in QTY_COLS}

    # text normalising (baseline: strip + upper; NaN no longer becomes the text "NAN")
    for c in TEXT_COLS:
        df[c] = df[c].map(_to_text)
    df["Dated"], date_status = parse_dates(df["Dated"])
    qty_status = {}
    for c in QTY_COLS:
        df[c], qty_status[c] = parse_numeric(df[c])

    # drop genuinely empty rows (nothing in any field)
    empty = df[TEXT_COLS].eq("").all(axis=1) & (date_status == "blank")
    for c in QTY_COLS:
        empty &= qty_status[c] == "blank"
    dropped_empty = int(empty.sum())
    keep = ~empty
    df, date_status = df[keep], date_status[keep]
    qty_status = {c: s[keep] for c, s in qty_status.items()}
    qty_raw = {c: s[keep] for c, s in qty_raw.items()}
    df = df.reset_index(drop=True)
    for s in (date_status, *qty_status.values(), *qty_raw.values()):
        s.index = df.index

    # primary key (baseline: PO|COLOUR), blank when either part is missing
    df["match_key"] = np.where((df["PRPO/PO NO"] != "") & (df["COLOURS"] != ""),
                               df["PRPO/PO NO"] + "|" + df["COLOURS"], "")
    all_order_keys = set(df.loc[df["match_key"] != "", "match_key"])   # incl. production/import

    # scope: baseline kept only sample-type orders; blank/unknown types are kept + flagged
    excluded = df["TYPE"].isin(cfg.EXCLUDED_TYPES)
    excluded_counts = df.loc[excluded, "TYPE"].value_counts().to_dict()
    sel = ~excluded
    df, date_status = df[sel], date_status[sel]
    qty_status = {c: s[sel] for c, s in qty_status.items()}
    qty_raw = {c: s[sel] for c, s in qty_raw.items()}
    df = df.reset_index(drop=True)
    for s in (date_status, *qty_status.values(), *qty_raw.values()):
        s.index = df.index

    log = IssueLog(df.index)
    log.add(df["PRPO/PO NO"] == "", "PO number missing")
    log.add(df["COLOURS"] == "", "Colour missing")
    log.add(date_status == "blank", "Order date missing")
    log.add(date_status == "invalid", "Order date invalid", df["_dated_raw"])
    log.add(df["Dated"] > today, "Order date is in the future")
    log.add(df["TYPE"] == "", "TYPE missing")
    log.add((df["TYPE"] != "") & ~df["TYPE"].isin(cfg.SAMPLE_TYPES), "Unknown TYPE", df["TYPE"])
    log.add(df["CUSTOMER"] == "", "CUSTOMER missing")
    log.add(df["SUPPLIER"] == "", "SUPPLIER missing")

    # division (baseline map); unmapped/blank DH is flagged, not dropped to NaN
    df["division"] = df["DH"].map(cfg.DIVISION_MAP).fillna("UNMAPPED")
    log.add(df["DH"] == "", "DH missing")
    log.add((df["DH"] != "") & (df["division"] == "UNMAPPED"), "DH not in division map", df["DH"])

    # quantities
    oq = "Order Qty (DCM)"
    log.add(qty_status[oq] == "blank", "Order qty missing")
    log.add(qty_status[oq] == "invalid", "Order qty is not a number", qty_raw[oq])
    log.add(df[oq] <= 0, "Order qty is zero or negative")
    for c, label in (("BLR Net Del. (DCM)", "BLR delivery"), ("Delhi Net Del. (DCM)", "Delhi delivery")):
        log.add(qty_status[c] == "invalid", f"{label} is not a number", qty_raw[c])
        log.add(df[c] < 0, f"{label} is negative")
        df[c] = df[c].where(qty_status[c] != "blank", 0.0)        # blank = nothing delivered
    df["delivered"] = df["BLR Net Del. (DCM)"].fillna(0) + df["Delhi Net Del. (DCM)"].fillna(0)

    if cfg.FLAG_DUPLICATE_ORDER_KEYS:
        valid = df["match_key"] != ""
        size = df.groupby("match_key")["match_key"].transform("size")
        log.add(valid & (size > 1), "Duplicate order key (PO|COLOUR)",
                size.map(lambda n: f"appears {n} times"))

    info = {"all_order_keys": all_order_keys, "excluded_counts": excluded_counts,
            "dropped_empty": dropped_empty}
    return df.drop(columns=["_dated_raw"]), log, info


def clean_dispatch(raw: pd.DataFrame, today: pd.Timestamp, header_row: int, all_order_keys: set):
    """Baseline `clean_sheet2`, made fault tolerant. Returns (kept rows with issue columns, info)."""
    df = raw.copy()
    df["source_row"] = np.arange(len(df)) + header_row + 2
    for c in cfg.DISPATCH_SPEC:
        if c not in df.columns:
            df[c] = np.nan
    df = df[list(cfg.DISPATCH_SPEC) + ["source_row"]].reset_index(drop=True)

    df["_dc_raw"] = df["D.C Date"].map(_raw_text)
    num_cols = ["BLR Pcs", "BLR Dcm", "Delhi Pcs", "Delhi Dcm"]
    num_raw = {c: df[c].map(_raw_text) for c in num_cols}
    for c in ("Order Numbers", "Colour"):
        df[c] = df[c].map(_to_text)
    df["D.C Date"], dc_status = parse_dates(df["D.C Date"])
    num_status = {}
    for c in num_cols:
        df[c], num_status[c] = parse_numeric(df[c])

    empty = (df["Order Numbers"] == "") & (df["Colour"] == "") & (dc_status == "blank")
    for c in num_cols:
        empty &= num_status[c] == "blank"
    rows_read = int((~empty).sum())

    df["match_key"] = np.where((df["Order Numbers"] != "") & (df["Colour"] != ""),
                               df["Order Numbers"] + "|" + df["Colour"], "")
    df["delivered_pcs"] = df["BLR Pcs"].fillna(0) + df["Delhi Pcs"].fillna(0)
    any_invalid = pd.concat([num_status[c] == "invalid" for c in num_cols], axis=1).any(axis=1)
    any_negative = pd.concat([df[c] < 0 for c in num_cols], axis=1).any(axis=1)

    # baseline: keep only dispatched rows. Rows we cannot judge (bad qty) are kept + flagged.
    keep = (~empty) & ((df["delivered_pcs"] > 0) | any_invalid | any_negative)
    not_dispatched = int(((~empty) & ~keep).sum())
    df, dc_status = df[keep], dc_status[keep]
    num_status = {c: s[keep] for c, s in num_status.items()}
    num_raw = {c: s[keep] for c, s in num_raw.items()}
    df = df.reset_index(drop=True)
    for s in (dc_status, *num_status.values(), *num_raw.values()):
        s.index = df.index

    log = IssueLog(df.index)
    log.add(df["match_key"] == "", "Order number or colour missing")
    log.add((dc_status == "blank") & (df["delivered_pcs"] > 0), "D.C date missing")
    log.add(dc_status == "invalid", "D.C date invalid", df["_dc_raw"])
    log.add(df["D.C Date"] > today, "D.C date is in the future")
    for c in num_cols:
        log.add(num_status[c] == "invalid", f"{c} is not a number", num_raw[c])
        log.add(df[c] < 0, f"{c} is negative")
    orphan = (df["match_key"] != "") & ~df["match_key"].isin(all_order_keys)
    log.add(orphan, "No matching order in the daily sheet")
    df["_orphan"] = orphan
    df = pd.concat([df.drop(columns=["_dc_raw"]), log.frame(df.index)], axis=1)
    return df, {"rows_read": rows_read, "not_dispatched": not_dispatched, "log": log}


def merge_sheet(orders: pd.DataFrame, disp: pd.DataFrame, log: IssueLog, today: pd.Timestamp):
    """Baseline `merge_sheet`: completion date + lead days, without hiding bad data."""
    good = disp[(disp["match_key"] != "") & (disp["delivered_pcs"] > 0)]
    good = good.sort_values("D.C Date", na_position="last", kind="stable")   # earliest dispatch first
    agg = good.groupby("match_key").agg(
        completion_date=("D.C Date", "first"),          # first non-null = earliest valid date
        dc_rows=("match_key", "size"),
        dispatch_pcs=("delivered_pcs", "sum"))
    allv = disp[disp["match_key"] != ""].copy()
    allv["_issue"] = np.where(allv["attention_reason"] != "",
                              "Details row " + allv["source_row"].astype(str) + ": "
                              + allv["attention_reason"], "")
    issues = allv.groupby("match_key")["_issue"].agg(lambda s: " | ".join(x for x in s if x))

    orders["completion_date"] = orders["match_key"].map(agg["completion_date"])
    orders["dc_rows"] = orders["match_key"].map(agg["dc_rows"])
    orders["dispatch_pcs"] = orders["match_key"].map(agg["dispatch_pcs"])
    dispatch_issue = orders["match_key"].map(issues).fillna("")
    log.add(dispatch_issue != "", "Dispatch record issue", dispatch_issue)

    has_dc = orders["completion_date"].notna()
    has_del = orders["delivered"] > 0
    orders["status"] = np.where(has_del | has_dc, "completed", "WIP")
    completed = orders["status"] == "completed"
    log.add(has_del & ~has_dc, "Delivered but no valid D.C date in Details sheet")
    log.add(has_dc & ~has_del, "Dispatch found in Details but delivery qty not updated in order sheet")

    raw_lead = (orders["completion_date"] - orders["Dated"]).dt.days
    log.add(completed & (raw_lead < 0), "D.C date is earlier than order date")
    orders["lead_days"] = raw_lead.where(completed & ~(raw_lead < 0))      # blank, never guessed
    age = (today - orders["Dated"]).dt.days
    orders["wip_age_days"] = age.where((orders["status"] == "WIP") & (age >= 0))
    log.add(orders["wip_age_days"] > cfg.STALE_WIP_DAYS,
            f"WIP for more than {cfg.STALE_WIP_DAYS} days - confirm if cancelled/closed")
    orders["Lead Time"] = orders["lead_days"].fillna(orders["wip_age_days"])    # baseline column
    orders["critical_wip"] = (orders["wip_age_days"] > cfg.WIP_ALERT_DAYS).fillna(False)
    orders["aging_bucket"] = pd.cut(orders["wip_age_days"], AGING_BINS, labels=AGING_LABELS)
    orders["order_month"] = orders["Dated"].dt.to_period("M").dt.start_time
    orders["completion_month"] = orders["completion_date"].dt.to_period("M").dt.start_time
    return orders


# --------------------------------------------------------------------------- orchestration
@dataclass
class CleaningResult:
    orders: pd.DataFrame
    dispatch_issues: pd.DataFrame
    summary: dict
    warnings: list = field(default_factory=list)
    today: pd.Timestamp = None


def build_dataset(path, today: pd.Timestamp | None = None) -> CleaningResult:
    path = Path(path)
    today = (today or pd.Timestamp.today()).normalize()
    try:
        xl = pd.ExcelFile(path, engine=_engine(path))
    except ImportError as e:
        raise DataSchemaError(f"A required reader is not installed: {e}. Run: pip install -r requirements.txt")
    except Exception as e:
        raise DataSchemaError(f"The file could not be opened as an Excel workbook: {e}")

    warnings = []
    with xl:
        raw_o, sheet_o, hdr_o, miss_o = _locate(xl, cfg.ORDER_SPEC, cfg.DAILY_SHEET_INDEX,
                                                cfg.DAILY_HEADER_ROW, "daily orders")
        raw_d, sheet_d, hdr_d, miss_d = _locate(xl, cfg.DISPATCH_SPEC, cfg.DETAIL_SHEET_INDEX,
                                                cfg.DETAIL_HEADER_ROW, "Details (dispatch)")
    for m in miss_o:
        warnings.append(f"Optional column '{m}' not found in '{sheet_o}' - left blank.")
    for m in miss_d:
        warnings.append(f"Optional column '{m}' not found in '{sheet_d}' - left blank.")

    orders, log, info = clean_orders(raw_o, today, hdr_o)
    disp, dinfo = clean_dispatch(raw_d, today, hdr_d, info["all_order_keys"])
    orders = merge_sheet(orders, disp, log, today)

    orders = pd.concat([orders, log.frame(orders.index)], axis=1)
    orders = orders[[c for c in ORDER_COLUMNS if c in orders.columns]]

    sample_keys = set(orders.loc[orders["match_key"] != "", "match_key"])
    in_scope = disp["match_key"].isin(sample_keys) | (disp["match_key"] == "") | disp["_orphan"]
    dispatch_issues = disp[(disp["data_quality"] != "OK") & in_scope].drop(columns=["_orphan"])

    issue_counts = Counter(log.counts)
    for k, v in dinfo["log"].counts.items():
        issue_counts[f"Details sheet - {k}"] += v
    summary = {
        "orders_sheet": sheet_o, "details_sheet": sheet_d,
        "order_rows_kept": len(orders),
        "order_rows_ok": int((orders["data_quality"] == "OK").sum()),
        "order_rows_attention": int((orders["data_quality"] != "OK").sum()),
        "empty_rows_dropped": info["dropped_empty"],
        "out_of_scope_types": info["excluded_counts"],
        "dispatch_rows_read": dinfo["rows_read"],
        "dispatch_rows_not_dispatched": dinfo["not_dispatched"],
        "dispatch_rows_attention": len(dispatch_issues),
        "issue_counts": dict(issue_counts.most_common()),
    }
    return CleaningResult(orders, dispatch_issues, summary, warnings, today)


def attention_tables(res: CleaningResult):
    """Two tables (orders / details) holding only the rows that need correcting in the source file."""
    o = res.orders[res.orders["data_quality"] != "OK"].copy()
    o.insert(0, "sheet", res.summary["orders_sheet"])
    d = res.dispatch_issues.copy()
    d.insert(0, "sheet", res.summary["details_sheet"])
    return o, d


def attention_xlsx_bytes(res: CleaningResult) -> bytes:
    """Excel workbook listing only the rows to correct (Orders + Details sheets)."""
    import io
    o, d = attention_tables(res)
    o = o.copy()
    for c in o.columns:                                   # Excel-friendly: no categoricals
        if str(o[c].dtype) == "category":
            o[c] = o[c].astype(str)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        o.to_excel(xw, sheet_name="Orders to fix", index=False)
        d.to_excel(xw, sheet_name="Details to fix", index=False)
    return buf.getvalue()
