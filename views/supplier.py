import streamlit as st

from core import analytics, dimension_page, ui

st.title("🏭 Supplier-wise Analysis")
res, path = ui.load_data()
ui.data_banner(res, path)
df = analytics.prepare(res.orders)
dimension_page.render(df, "SUPPLIER", "supplier", [("DH", "DH"), ("CUSTOMER", "Customer")], key="supp")
