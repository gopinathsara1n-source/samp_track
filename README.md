# Sample Tracking System

Streamlit dashboard built on your cleaning baseline (`clean_sheet1` → `clean_orders`, `clean_sheet2` → `clean_dispatch`,
`merge_sheet` unchanged in purpose), made fault tolerant.

## Run
```bash
pip install -r requirements.txt
streamlit run app.py
```
It opens with **demo data** (`sample_data/`). Sign in on **Update Data** (demo login below) and upload your real `.xlsb`.
In Colab: `!pip install -r requirements.txt` then expose port 8501 with a tunnel (e.g. `cloudflared`/`localtunnel`).

**Demo login:** user `admin` / password `ChangeMe@123` — replace it before sharing:
`python tools/make_password_hash.py` → paste the hash into `.streamlit/secrets.toml` (see `secrets.toml.example`;
add more users the same way). Lockout after 5 wrong attempts, 30-minute session timeout.

## Pages
| Page | What it shows |
|---|---|
| Overview & Alerts | Key metrics (total, delivered, WIP, avg lead days of completed and of WIP, monthly avg placed / delivered), **WIP older than 12 days** with DH / customer / supplier filters, charts, CSV download, data-quality summary |
| DH Analysis | Division or DH level: placed / delivered / WIP, avg lead days, month-wise lead-day chart + heatmap, customer-wise and supplier-wise breakdowns, focus selector |
| Customer Analysis | Same layout; breakdowns by DH and supplier |
| Supplier Analysis | Same layout; breakdowns by DH and customer |
| Overall Trends | Auto-written key findings, placed vs delivered, open-WIP backlog, lead-time trend and distribution, aging, mix, heatmaps |
| Update Data | Login → upload → automatic validation report → publish (previous file archived, restorable, audit log) |

## How bad data is handled (`core/cleaning.py`)
* One bad cell never stops the report. Every problem row **stays** in the output with
  `data_quality = OK / NEED ATTENTION` and an `attention_reason` that includes the **Excel row number**.
* Nothing is silently "fixed": unparseable dates stay blank, non-numeric quantities stay blank, lead days are left blank
  (never replaced by today's date) when the dispatch date is missing or earlier than the order date.
* Flagged: missing PO / colour / customer / supplier / DH, unmapped DH, invalid or future dates, text in quantity columns,
  unknown TYPE, duplicate PO|COLOUR keys, delivered with no D.C date, dispatch found but delivery not updated,
  dispatch rows with no matching order, bad dispatch quantities.
* Robust reading: headers matched ignoring case/spaces/line breaks; text dates (`dd.mm.yy` and others), real dates and Excel
  serial numbers all parsed; if the sheet at the usual position lacks the columns, other sheets are scanned.
  Only a missing required column/sheet stops the load, with a message saying what is missing.
* Tick **Exclude rows that NEED ATTENTION** in a page sidebar to remove them from that page's numbers.

### Intentional differences from the baseline
* Status is *completed* if the order sheet shows a delivery **or** Details has a valid dispatch (mismatches are flagged).
* With several dispatch rows per order, the **earliest valid** D.C date is the completion date (baseline took the first row).
* `NaN` text is blank, not the string `"NAN"`; PO numbers like `12345.0` are normalised to `12345` so keys match.

## Settings (`core/config.py`)
WIP alert days (12), sample/excluded TYPEs, division map, sheet positions, accepted headers and date formats.

## Files
`app.py` · `views/` pages · `core/` (cleaning, analytics, charts, ui, auth, data_store) · `tools/` (sample-data generator,
password hasher) · `tests/` (`python tests/test_pipeline.py`, `python tests/smoke_ui_stub.py`).
`data/` holds the published file, archive and audit log (ignored by git).
