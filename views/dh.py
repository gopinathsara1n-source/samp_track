import streamlit as st

from core import analytics, dimension_page, ui

st.title("🏷️ DH-wise Analysis")
res, path = ui.load_data()
ui.data_banner(res, path)
df = analytics.prepare(res.orders)

level = st.radio("Group by", ["Division (1S, 3, 4, 5, 1K, 2P, OTHER)", "DH (every code)"], horizontal=True)
dim, label = ("division", "division") if level.startswith("Division") else ("DH", "DH")
dimension_page.render(df, dim, label, [("CUSTOMER", "Customer"), ("SUPPLIER", "Supplier")], key=f"dh_{dim}")
