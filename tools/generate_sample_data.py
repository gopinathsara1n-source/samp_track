"""Generate a realistic demo workbook (.xlsx) with deliberately dirty rows.

Run:  python tools/generate_sample_data.py
Layout mirrors the real file: sheet 0 = notes, sheet 1 = daily orders, sheet 2 = 'Details'
(banner row first, header on row 2).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

DHS = ["1S", "3", "5", "4", "1K", "2P", "SALE", "LA", "DEV", "PD"]
DH_P = [.20, .12, .12, .12, .12, .12, .06, .05, .05, .04]
CUSTOMERS = ["ALPHA RETAIL", "BETA BRANDS", "CITY STYLE", "DELTA FOOTWEAR", "ELITE LEATHERS",
             "FUTURA", "GLOBAL TREND", "HORIZON", "IRIS DESIGN", "JUPITER", "KITE & CO", "LUNA"]
SUPPLIERS = {"S1 TANNERY": 0.8, "S2 CHEMICALS": 1.0, "S3 FINISHERS": 1.2, "S4 DYEWORKS": 1.0,
             "S5 COATINGS": 1.5, "S6 TEXTURES": 0.9, "S7 PRINTERS": 1.3, "S8 EMBOSS": 1.1}
COLOURS = ["BLACK", "TAN", "NAVY", "WINE", "OLIVE", "GREY", "BEIGE", "RED", "BROWN", "WHITE"]
TYPES = ["SAMPLE", "COLLECTION", "DEVELOPMENT", "PD", "TRIAL"]
FMT = "%d.%m.%y"


def generate(path, n=700, seed=42, today=None):
    rng = np.random.default_rng(seed)
    today = pd.Timestamp(today or pd.Timestamp.today()).normalize()
    start = today - pd.Timedelta(days=220)
    orders, disp = [], []

    def order(po, colour, d, typ, dh, cust, sup, qty, blr, dl):
        return {"SL NO": len(orders) + 1, "PRPO/PO NO": po, "Dated": d, "TYPE": typ, "PUR/ JW": "PUR",
                "THICKNESS": rng.choice(["1.2", "1.4", "1.6"]), "DH": dh, "CUSTOMER": cust,
                "ARTICLE": f"ART-{rng.integers(100, 999)}", "COLOURS": colour, "SUPPLIER": sup,
                "Order Qty (DCM)": qty, "BLR Net Del. (DCM)": blr, "Delhi Net Del. (DCM)": dl,
                "REMARKS": ""}

    def dispatch(po, colour, d, bpcs, dpcs):
        dstr = d if isinstance(d, str) else d.strftime(FMT)
        disp.append({"DC NO": 5000 + len(disp), "Order Numbers": po, "Colour": colour, "D.C Date": dstr,
                     "Dis to Bangalore\nPcs": bpcs, "Dis to Bangalore\nDcm": bpcs * 3,
                     "Dis to Delhi \nPcs": dpcs, "Dis to Delhi \nDCM": dpcs * 3})

    for i in range(n):
        d = start + pd.Timedelta(days=int(rng.integers(0, 221)))
        po, colour = f"PO{26000 + i}", str(rng.choice(COLOURS))
        sup = str(rng.choice(list(SUPPLIERS)))
        dh = str(rng.choice(DHS, p=DH_P))
        typ = str(rng.choice(TYPES)) if rng.random() > 0.12 else str(rng.choice(["PRODUCTION", "IMPORT"]))
        lead = max(2, int(rng.gamma(4, 2.2) * SUPPLIERS[sup] * (1.25 if dh in ("5", "2P") else 1.0)))
        stuck = rng.random() < 0.06
        done = (not stuck) and (d + pd.Timedelta(days=lead) <= today)
        qty = int(rng.integers(5, 120))
        blr = dl = 0
        if done:
            blr = int(rng.integers(0, qty + 1)) if rng.random() < .6 else qty
            dl = qty - blr if blr < qty else 0
            if blr + dl == 0:
                blr = qty
            dispatch(po, colour, d + pd.Timedelta(days=lead), blr, dl)
            if rng.random() < .05 and d + pd.Timedelta(days=lead + 4) <= today:   # partial 2nd dispatch -> same key twice
                dispatch(po, colour, d + pd.Timedelta(days=lead + 4), 1, 0)
        orders.append(order(po, colour, d.to_pydatetime(), typ, dh, str(rng.choice(CUSTOMERS)), sup,
                            qty, blr, dl))

    # ---- deliberately dirty rows (the pipeline must flag them, never crash) ----------------
    d0 = today - pd.Timedelta(days=40)
    dirty = [
        order("PO-BADDATE", "RED", "31/13/2026", "SAMPLE", "1S", "ALPHA RETAIL", "S1 TANNERY", 10, 0, 0),
        order("PO-NOCUST", "RED", d0.to_pydatetime(), "SAMPLE", "3", "", "S2 CHEMICALS", 10, 0, 0),
        order("PO-BADDH", "RED", d0.to_pydatetime(), "SAMPLE", "XYZ", "BETA BRANDS", "S3 FINISHERS", 10, 0, 0),
        order("PO-BADQTY", "RED", d0.to_pydatetime(), "SAMPLE", "4", "CITY STYLE", "S4 DYEWORKS", "abc", 0, 0),
        order("PO-BADDEL", "RED", d0.to_pydatetime(), "SAMPLE", "5", "CITY STYLE", "S4 DYEWORKS", 10, "x", 0),
        order("PO-NODC", "RED", d0.to_pydatetime(), "SAMPLE", "1K", "FUTURA", "S5 COATINGS", 10, 10, 0),
        order("PO-NOUPD", "RED", d0.to_pydatetime(), "SAMPLE", "2P", "FUTURA", "S5 COATINGS", 10, 0, 0),
        order("PO-NEGLEAD", "RED", d0.to_pydatetime(), "SAMPLE", "1S", "HORIZON", "S6 TEXTURES", 10, 10, 0),
        order("PO-BADDC", "RED", d0.to_pydatetime(), "SAMPLE", "3", "HORIZON", "S6 TEXTURES", 10, 10, 0),
        order("PO-DUP", "RED", d0.to_pydatetime(), "SAMPLE", "4", "LUNA", "S7 PRINTERS", 10, 0, 0),
        order("PO-DUP", "RED", d0.to_pydatetime(), "SAMPLE", "4", "LUNA", "S7 PRINTERS", 12, 0, 0),
        order("PO-ODDTYPE", "RED", d0.to_pydatetime(), "BULK??", "5", "LUNA", "S7 PRINTERS", 10, 0, 0),
        order("PO-OLDWIP", "RED", (today - pd.Timedelta(days=15)).to_pydatetime(), "TRIAL", "1S",
              "JUPITER", "S8 EMBOSS", 20, 0, 0),
        {"SL NO": None}, {"SL NO": None},                      # blank spacer rows
        {"SL NO": None, "PRPO/PO NO": "TOTAL", "Order Qty (DCM)": 99999},   # footer row
    ]
    orders.extend(dirty)
    dispatch("PO-NOUPD", "RED", today - pd.Timedelta(days=30), 10, 0)
    dispatch("PO-NEGLEAD", "RED", d0 - pd.Timedelta(days=5), 10, 0)
    dispatch("PO-BADDC", "RED", "31.02.26", 10, 0)
    dispatch("PO-ORPHAN", "RED", today - pd.Timedelta(days=3), 5, 0)
    dispatch("PO-BADDISP", "RED", today - pd.Timedelta(days=3), "??", 0)

    odf, ddf = pd.DataFrame(orders), pd.DataFrame(disp)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        pd.DataFrame({"Notes": ["Demo workbook - sheet 1 = daily orders, sheet 2 = Details"]}).to_excel(
            xw, sheet_name="Index", index=False)
        odf.to_excel(xw, sheet_name="29-11-26(26-27)", index=False)
        ddf.to_excel(xw, sheet_name="Details", index=False, startrow=1)
        xw.sheets["Details"].cell(row=1, column=1, value="DISPATCH DETAILS 2026-27")
    return path


if __name__ == "__main__":
    out = generate(ROOT / "sample_data" / "sample_file_analysis.xlsx", today="2026-12-04")
    print("written", out)
