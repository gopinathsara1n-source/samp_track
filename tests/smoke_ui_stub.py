"""Runs every page's Python logic against REAL data with Streamlit/Plotly replaced by mocks.
It catches pandas/logic errors in the views without a browser. It does NOT render anything,
so also run `streamlit run app.py` once on your machine.   python tests/smoke_ui_stub.py"""
import runpy
import sys
import tempfile
import time
import tomllib
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

st = MagicMock(name="streamlit")
st.cache_data = lambda *a, **k: (a[0] if a and callable(a[0]) else (lambda f: f))
st.cache_data.clear = lambda: None
st.columns.side_effect = lambda spec, **k: [MagicMock() for _ in range(spec if isinstance(spec, int) else len(spec))]
st.tabs.side_effect = lambda labels: [MagicMock() for _ in labels]
st.sidebar.date_input.side_effect = lambda label, value, **k: value
st.sidebar.multiselect.return_value = []
st.sidebar.checkbox.return_value = False
st.multiselect.return_value = []
st.radio.side_effect = lambda label, options, **k: options[0]
st.checkbox.return_value = False
st.slider.side_effect = lambda label, lo, hi, val, **k: val
st.selectbox.side_effect = lambda label, options, **k: options[0]
st.file_uploader.return_value = None
st.stop.side_effect = SystemExit
st.rerun.side_effect = SystemExit
st.session_state = {"auth_user": "admin", "auth_last": time.time()}
st.secrets = tomllib.loads((ROOT / ".streamlit" / "secrets.toml").read_text())
sys.modules["streamlit"] = st
for m in ("plotly", "plotly.express", "plotly.graph_objects"):
    sys.modules[m] = MagicMock()

from core import config as cfg  # noqa: E402
tmp = Path(tempfile.mkdtemp())
cfg.DATA_DIR, cfg.CURRENT_DIR, cfg.ARCHIVE_DIR = tmp, tmp / "current", tmp / "archive"
cfg.AUDIT_LOG, cfg.META_FILE = tmp / "audit.csv", tmp / "current" / "meta.json"
from generate_sample_data import generate  # noqa: E402
cfg.SAMPLE_FILE = generate(tmp / "demo.xlsx", today=None)      # relative to real today

for page in ("home", "dh", "customer", "supplier", "overall", "update"):
    runpy.run_path(str(ROOT / "views" / f"{page}.py"))
    print("page ran:", page)

# filter + focus + breakdown paths
st.multiselect.return_value = ["S5 COATINGS"]
st.sidebar.multiselect.return_value = []
runpy.run_path(str(ROOT / "views" / "supplier.py"))
print("page ran with focus selection: supplier")

# upload + publish path
up = MagicMock()
up.name = "new file.xlsx"
up.getvalue.return_value = cfg.SAMPLE_FILE.read_bytes()
st.file_uploader.return_value = up
st.checkbox.return_value = True
st.form_submit_button.return_value = True
runpy.run_path(str(ROOT / "views" / "update.py"))
assert any(cfg.CURRENT_DIR.glob("current.*")), "publish did not create current file"
print("upload + publish ran; current file:", [p.name for p in cfg.CURRENT_DIR.glob('current.*')])
st.file_uploader.return_value = None
runpy.run_path(str(ROOT / "views" / "home.py"))
print("home ran on published file")
