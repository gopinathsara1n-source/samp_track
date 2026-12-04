"""Sample Tracking System - entry point.   Run:  streamlit run app.py"""
import streamlit as st

st.set_page_config(page_title="Sample Tracking System", page_icon="🧵", layout="wide")

pages = [
    st.Page("views/home.py", title="Overview & Alerts", icon="🚨", default=True),
    st.Page("views/dh.py", title="DH Analysis", icon="🏷️"),
    st.Page("views/customer.py", title="Customer Analysis", icon="👥"),
    st.Page("views/supplier.py", title="Supplier Analysis", icon="🏭"),
    st.Page("views/overall.py", title="Overall Trends", icon="📈"),
    st.Page("views/update.py", title="Update Data", icon="🔐"),
]
st.navigation(pages).run()
