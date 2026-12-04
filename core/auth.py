"""Login gate for the data-update page (users live in .streamlit/secrets.toml, passwords hashed)."""
import time

import streamlit as st

from .security import hash_password, verify_password

DEFAULT_DEMO_PASSWORD = "ChangeMe@123"
_DUMMY_HASH = None

SETUP_HELP = """[auth]
session_minutes = 30
max_attempts = 5
lockout_minutes = 10

[auth.users.admin]
password_hash = "<output of: python tools/make_password_hash.py>"
"""


def _settings():
    try:
        a = st.secrets.get("auth", {})
        users = {str(k): dict(v) for k, v in a.get("users", {}).items()}
        return (users, int(a.get("session_minutes", 30)), int(a.get("max_attempts", 5)),
                int(a.get("lockout_minutes", 10)))
    except Exception:
        return {}, 30, 5, 10


def _logout():
    for k in ("auth_user", "auth_last"):
        st.session_state.pop(k, None)


def uses_default_password(user: str) -> bool:
    users = _settings()[0]
    rec = users.get(user)
    return bool(rec) and verify_password(DEFAULT_DEMO_PASSWORD, rec.get("password_hash", ""))


def require_login() -> str:
    """Return the signed-in username, or draw the login form and stop the page."""
    global _DUMMY_HASH
    users, session_min, max_attempts, lock_min = _settings()
    ss, now = st.session_state, time.time()

    if not users:
        st.error("No users are configured, so updates are disabled.")
        st.markdown("Create `.streamlit/secrets.toml` with:")
        st.code(SETUP_HELP, language="toml")
        st.stop()

    user = ss.get("auth_user")
    if user and now - ss.get("auth_last", now) > session_min * 60:
        _logout()
        user = None
        st.warning("Your session expired. Please sign in again.")
    if user:
        ss["auth_last"] = now
        with st.sidebar:
            st.caption(f"Signed in as **{user}**")
            st.button("Sign out", on_click=_logout)
        return user

    if now < ss.get("auth_locked_until", 0):
        st.error(f"Too many failed attempts. Try again in {int((ss['auth_locked_until'] - now) // 60) + 1} minute(s).")
        st.stop()

    st.subheader("🔐 Sign in to update data")
    with st.form("login_form"):
        u = st.text_input("Username")
        p = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in")
    if submitted:
        rec = users.get(u.strip())
        if rec is None:                                   # equalise timing for unknown users
            _DUMMY_HASH = _DUMMY_HASH or hash_password("dummy")
            verify_password(p, _DUMMY_HASH)
        if rec is not None and verify_password(p, rec.get("password_hash", "")):
            ss["auth_user"], ss["auth_last"], ss["auth_fails"] = u.strip(), now, 0
            st.rerun()
        ss["auth_fails"] = ss.get("auth_fails", 0) + 1
        if ss["auth_fails"] >= max_attempts:
            ss["auth_locked_until"], ss["auth_fails"] = now + lock_min * 60, 0
            st.error(f"Too many failed attempts. Locked for {lock_min} minutes.")
        else:
            st.error("Invalid username or password.")
    st.stop()
