"""Central settings. Edit this file to adapt the tracker without touching the logic."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
CURRENT_DIR = DATA_DIR / "current"
ARCHIVE_DIR = DATA_DIR / "archive"
AUDIT_LOG = DATA_DIR / "audit_log.csv"
META_FILE = CURRENT_DIR / "current_meta.json"
SAMPLE_FILE = BASE_DIR / "sample_data" / "sample_file_analysis.xlsx"   # demo data

ALLOWED_EXT = {".xlsb", ".xlsx", ".xlsm"}
MAX_UPLOAD_MB = 100
KEEP_ARCHIVES = 20

# ---- business rules -------------------------------------------------------
WIP_ALERT_DAYS = 12            # WIP older than this many days is "critical"
STALE_WIP_DAYS = 365           # WIP older than this is flagged for review (maybe cancelled)
FLAG_DUPLICATE_ORDER_KEYS = True

SAMPLE_TYPES = ["SAMPLE", "COLLECTION", "DEVELOPMENT", "PD", "TRIAL"]   # kept
EXCLUDED_TYPES = ["PRODUCTION", "IMPORT"]                                 # silently out of scope
# any other TYPE (or blank) is KEPT and flagged NEED ATTENTION

DIVISION_MAP = {
    "1S": "1S", "SALE": "OTHER", "3": "3", "5": "5", "4": "4", "1K": "1K", "2P": "2P",
    "LA": "OTHER", "DEV": "OTHER", "SO": "OTHER", "PD": "OTHER", "PCI": "OTHER", "6": "OTHER",
    "IMPORT": "OTHER", "SF": "OTHER", "SS-22": "OTHER", "SS28": "OTHER", "MD": "OTHER",
    "ACC": "OTHER",
}

# ---- workbook layout (baseline: sheet index 1 = daily orders, 2 = Details) --
# If the sheet at this index does not contain the needed columns, every sheet
# is scanned automatically, so inserting a new dated sheet will not break the load.
DAILY_SHEET_INDEX = 1
DAILY_HEADER_ROW = 0
DETAIL_SHEET_INDEX = 2
DETAIL_HEADER_ROW = 1

# Day-first formats tried (in order) for text dates. Excel serial numbers and real dates are
# handled automatically.
DATE_FORMATS = [
    "%d.%m.%y", "%d.%m.%Y", "%d-%m-%Y", "%d-%m-%y", "%d/%m/%Y", "%d/%m/%y",
    "%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d-%b-%Y", "%d-%b-%y", "%d %b %Y",
]

# canonical column -> (extra accepted header spellings, required?)
# Header matching ignores case, spaces, line breaks and punctuation.
ORDER_SPEC = {
    "PRPO/PO NO": (["PO NO", "PO NUMBER", "PRPO NO"], True),
    "Dated": (["DATE", "ORDER DATE"], True),
    "TYPE": ([], True),
    "PUR/ JW": (["PUR/JW", "PUR JW"], False),
    "THICKNESS": ([], False),
    "DH": ([], True),
    "CUSTOMER": ([], True),
    "ARTICLE": ([], False),
    "COLOURS": (["COLOUR", "COLORS", "COLOR"], True),
    "SUPPLIER": ([], True),
    "Order Qty (DCM)": (["ORDER QTY"], True),
    "BLR Net Del. (DCM)": (["BLR NET DEL"], True),
    "Delhi Net Del. (DCM)": (["DELHI NET DEL"], True),
}

DISPATCH_SPEC = {
    "Order Numbers": (["ORDER NUMBER", "ORDER NO", "PO NO"], True),
    "Colour": (["COLOURS", "COLOR"], True),
    "D.C Date": (["DC DATE", "DISPATCH DATE"], True),
    "BLR Pcs": (["Dis to Bangalore Pcs"], True),
    "BLR Dcm": (["Dis to Bangalore Dcm"], False),
    "Delhi Pcs": (["Dis to Delhi Pcs"], True),
    "Delhi Dcm": (["Dis to Delhi Dcm"], False),
}
