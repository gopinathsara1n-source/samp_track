"""Run:  python -m pytest -q     (or)     python tests/test_pipeline.py"""
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from core import analytics, cleaning  # noqa: E402
from generate_sample_data import generate  # noqa: E402

TODAY = pd.Timestamp("2026-12-04")


def _res():
    p = Path(tempfile.mkdtemp()) / "t.xlsx"
    generate(p, today=TODAY)
    return cleaning.build_dataset(p, today=TODAY)


def _row(res, po):
    r = res.orders[res.orders["PRPO/PO NO"] == po]
    assert len(r) >= 1, f"{po} was dropped - problem rows must be kept"
    return r.iloc[0]


def test_bad_rows_are_kept_and_flagged():
    res = _res()
    expect = {
        "PO-BADDATE": "Order date invalid", "PO-NOCUST": "CUSTOMER missing",
        "PO-BADDH": "DH not in division map", "PO-BADQTY": "Order qty is not a number",
        "PO-BADDEL": "BLR delivery is not a number", "PO-NODC": "no valid D.C date",
        "PO-NOUPD": "delivery qty not updated", "PO-NEGLEAD": "earlier than order date",
        "PO-BADDC": "D.C date invalid", "PO-DUP": "Duplicate order key", "PO-ODDTYPE": "Unknown TYPE",
    }
    for po, text in expect.items():
        r = _row(res, po)
        assert r["data_quality"] == "NEED ATTENTION", po
        assert text in r["attention_reason"], (po, r["attention_reason"])


def test_nothing_is_silently_converted():
    res = _res()
    assert pd.isna(_row(res, "PO-BADDATE")["Dated"])            # not turned into a fake date
    assert pd.isna(_row(res, "PO-BADQTY")["Order Qty (DCM)"])   # not turned into 0
    assert pd.isna(_row(res, "PO-NEGLEAD")["lead_days"])        # negative lead not used
    assert pd.isna(_row(res, "PO-NODC")["lead_days"])           # completed, no date -> blank, not "today"


def test_clean_rows_and_scope():
    res = _res()
    o = res.orders
    assert (o["data_quality"] == "OK").mean() > 0.95
    assert not o["TYPE"].isin(["PRODUCTION", "IMPORT"]).any()
    assert res.summary["empty_rows_dropped"] == 2
    assert o["lead_days"].dropna().ge(0).all()
    assert o.loc[o["status"] == "WIP", "lead_days"].isna().all()


def test_wip_rule_and_metrics():
    res = _res()
    o = res.orders
    assert _row(res, "PO-OLDWIP")["critical_wip"]                       # 15 days > 12
    assert (o.loc[o["critical_wip"], "wip_age_days"] > 12).all()
    k = analytics.kpis(analytics.prepare(o))
    assert k["total"] == len(o) and k["delivered"] + k["wip"] == k["total"]
    assert k["avg_lead_completed"] > 0


def test_orphan_dispatch_reported():
    res = _res()
    assert res.dispatch_issues["attention_reason"].str.contains("No matching order").any()


def test_missing_required_column_gives_clear_error():
    p = Path(tempfile.mkdtemp()) / "bad.xlsx"
    with pd.ExcelWriter(p) as xw:
        for n in ("a", "b", "c"):
            pd.DataFrame({"x": [1]}).to_excel(xw, sheet_name=n, index=False)
    try:
        cleaning.build_dataset(p, today=TODAY)
    except cleaning.DataSchemaError as e:
        assert "required columns" in str(e)
    else:
        raise AssertionError("expected DataSchemaError")


def test_header_variants_and_serial_dates():
    # headers with different case/spaces and Excel serial dates must still load
    serial = (pd.Timestamp("2026-11-01") - pd.Timestamp("1899-12-30")).days
    orders = pd.DataFrame({"prpo/po no": ["A1"], " DATED ": [serial], "type": ["sample"], "dh": ["1s"],
                           "customer": ["c"], "colours": ["red"], "supplier": ["s"],
                           "order qty (dcm)": [10], "blr net del. (dcm)": [10], "delhi net del. (dcm)": [0]})
    det = pd.DataFrame({"order numbers": ["A1"], "colour": ["RED"], "d.c date": ["10.11.26"],
                        "dis to bangalore\npcs": [10], "dis to delhi \npcs": [0]})
    p = Path(tempfile.mkdtemp()) / "v.xlsx"
    with pd.ExcelWriter(p) as xw:
        pd.DataFrame({"n": [1]}).to_excel(xw, sheet_name="i", index=False)
        orders.to_excel(xw, sheet_name="o", index=False)
        det.to_excel(xw, sheet_name="Details", index=False, startrow=1)
    r = cleaning.build_dataset(p, today=TODAY).orders.iloc[0]
    assert r["data_quality"] == "OK" and r["lead_days"] == 9 and r["status"] == "completed"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("PASS", name)
