import hashlib
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from core import auth, cleaning, config as cfg, data_store, ui

st.title("🔐 Update Data")
user = auth.require_login()
if auth.uses_default_password(user):
    st.warning("This account still uses the **default demo password**. Change it in `.streamlit/secrets.toml` "
               "(`python tools/make_password_hash.py`) before sharing the app.")

meta = data_store.read_meta()
path = data_store.current_file()
if data_store.is_demo(path):
    st.info("Currently showing the bundled **demo data**. Upload your workbook below to replace it.")
elif meta:
    st.success(f"Current file: **{meta.get('original_name')}** · uploaded by {meta.get('uploaded_by')} "
               f"on {meta.get('uploaded_at')}")

st.subheader("1. Upload and check")
up = st.file_uploader("Latest sample workbook", type=[e.lstrip(".") for e in sorted(cfg.ALLOWED_EXT)],
                      help="The same layout as before: daily orders sheet + 'Details' dispatch sheet.")
if up is not None:
    data = up.getvalue()
    digest = hashlib.md5(data).hexdigest()
    cache = st.session_state.get("upload_check")
    if not cache or cache["hash"] != digest:
        with st.spinner("Checking the workbook…"):
            tmp = Path(tempfile.mkdtemp()) / f"upload{Path(up.name).suffix.lower()}"
            tmp.write_bytes(data)
            try:
                result, error = cleaning.build_dataset(tmp), None
            except cleaning.DataSchemaError as e:
                result, error = None, str(e)
            except Exception as e:
                result, error = None, f"Unexpected problem while reading the file: {e}"
        cache = {"hash": digest, "res": result, "err": error}
        st.session_state["upload_check"] = cache

    if cache["err"]:
        st.error("This file cannot be used, so it was **not** published.")
        st.markdown(cache["err"])
    else:
        res, s = cache["res"], cache["res"].summary
        for w in res.warnings:
            st.warning(w)
        c = st.columns(5)
        c[0].metric("Order rows", f"{s['order_rows_kept']:,}")
        c[1].metric("OK", f"{s['order_rows_ok']:,}")
        c[2].metric("Need attention", f"{s['order_rows_attention']:,}")
        c[3].metric("Dispatch rows to fix", f"{s['dispatch_rows_attention']:,}")
        c[4].metric("Blank rows skipped", f"{s['empty_rows_dropped']:,}")
        st.caption(f"Orders sheet: '{s['orders_sheet']}' · dispatch sheet: '{s['details_sheet']}' · "
                   f"out-of-scope types skipped: {s['out_of_scope_types'] or 'none'}")
        if s["issue_counts"]:
            ui.show_df(pd.DataFrame([{"Issue": k, "Rows": v} for k, v in s["issue_counts"].items()]))
        o, d = cleaning.attention_tables(res)
        with st.expander(f"Order rows to fix ({len(o)})"):
            ui.show_df(o[["sheet", "source_row", "PRPO/PO NO", "COLOURS", "attention_reason"]])
        with st.expander(f"Details (dispatch) rows to fix ({len(d)})"):
            ui.show_df(d[["sheet", "source_row", "Order Numbers", "Colour", "attention_reason"]])
        st.download_button("⬇ Download rows to fix (Excel)", cleaning.attention_xlsx_bytes(res), "rows_to_fix.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

        st.subheader("2. Publish")
        st.caption("Rows that need attention are kept and clearly marked in every report, so you can publish now "
                   "and fix the source file later. The previous file is archived and can be restored.")
        with st.form("publish_form"):
            note = st.text_input("Note (optional)", placeholder="e.g. Daily update 04-Dec")
            ok = st.checkbox("I confirm this is the correct file to publish")
            go = st.form_submit_button("Publish as current data", type="primary")
        if go:
            if not ok:
                st.error("Tick the confirmation box first.")
            else:
                try:
                    data_store.save_upload(data, up.name, user, note)
                    st.cache_data.clear()
                    st.session_state.pop("upload_check", None)
                    st.success("Published. All pages now use the new file.")
                except Exception as e:
                    st.error(f"Could not publish: {e}")

st.divider()
st.subheader("Previous versions")
archive = data_store.list_archive()
if archive:
    pick = st.selectbox("Restore an earlier file", [a.name for a in archive])
    if st.button("Restore selected file"):
        try:
            data_store.restore(pick, user)
            st.cache_data.clear()
            st.success(f"Restored {pick}.")
        except Exception as e:
            st.error(f"Could not restore: {e}")
else:
    st.caption("No archived files yet.")

with st.expander("Update history"):
    log = data_store.read_audit()
    if log:
        ui.show_df(pd.DataFrame(log))
    else:
        st.caption("No updates recorded yet.")
