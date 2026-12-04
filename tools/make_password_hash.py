"""Create a password hash for .streamlit/secrets.toml.

    python tools/make_password_hash.py
"""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.security import hash_password  # noqa: E402

pw = getpass.getpass("New password: ")
if len(pw) < 8 or pw != getpass.getpass("Repeat password: "):
    sys.exit("Passwords must match and be at least 8 characters.")
print("\nPaste this under [auth.users.<username>] in .streamlit/secrets.toml:\n")
print(f'password_hash = "{hash_password(pw)}"')
