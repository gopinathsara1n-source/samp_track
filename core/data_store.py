"""Where the active workbook lives: upload, archive (with history), restore, audit log."""
import csv
import json
import shutil
from datetime import datetime
from pathlib import Path

from . import config as cfg


def _ensure():
    for d in (cfg.CURRENT_DIR, cfg.ARCHIVE_DIR):
        d.mkdir(parents=True, exist_ok=True)


def current_file():
    """The published workbook, falling back to the bundled demo file."""
    _ensure()
    files = sorted(cfg.CURRENT_DIR.glob("current.*"))
    files = [f for f in files if f.suffix.lower() in cfg.ALLOWED_EXT]
    if files:
        return files[0]
    return cfg.SAMPLE_FILE if cfg.SAMPLE_FILE.exists() else None


def is_demo(path) -> bool:
    return path is not None and Path(path) == cfg.SAMPLE_FILE


def read_meta() -> dict:
    try:
        return json.loads(cfg.META_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _audit(user, action, filename, detail=""):
    _ensure()
    new = not cfg.AUDIT_LOG.exists()
    with cfg.AUDIT_LOG.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["timestamp", "user", "action", "file", "detail"])
        w.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), user, action, filename, detail])


def read_audit(limit=50):
    try:
        rows = list(csv.DictReader(cfg.AUDIT_LOG.open(encoding="utf-8")))
        return rows[::-1][:limit]
    except Exception:
        return []


def _publish(src: Path, original_name: str, user: str, note: str):
    for old in cfg.CURRENT_DIR.glob("current.*"):
        old.unlink()
    dest = cfg.CURRENT_DIR / f"current{src.suffix.lower()}"
    shutil.copy2(src, dest)
    cfg.META_FILE.write_text(json.dumps({
        "original_name": original_name, "uploaded_by": user,
        "uploaded_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "note": note}), encoding="utf-8")
    return dest


def _prune():
    files = sorted(cfg.ARCHIVE_DIR.glob("*.*"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in files[cfg.KEEP_ARCHIVES:]:
        old.unlink(missing_ok=True)


def save_upload(data: bytes, filename: str, user: str, note: str = "") -> Path:
    _ensure()
    ext = Path(filename).suffix.lower()
    if ext not in cfg.ALLOWED_EXT:
        raise ValueError(f"Unsupported file type '{ext}'. Allowed: {sorted(cfg.ALLOWED_EXT)}")
    if len(data) > cfg.MAX_UPLOAD_MB * 1024 * 1024:
        raise ValueError(f"File is larger than {cfg.MAX_UPLOAD_MB} MB.")
    safe = "".join(ch if ch.isalnum() or ch in "._-" else "_" for ch in Path(filename).name)
    archive = cfg.ARCHIVE_DIR / f"{datetime.now():%Y%m%d_%H%M%S}_{safe}"
    archive.write_bytes(data)
    dest = _publish(archive, filename, user, note)
    _prune()
    _audit(user, "upload", filename, note)
    return dest


def list_archive():
    _ensure()
    return sorted(cfg.ARCHIVE_DIR.glob("*.*"), key=lambda p: p.stat().st_mtime, reverse=True)


def restore(archive_name: str, user: str) -> Path:
    src = cfg.ARCHIVE_DIR / Path(archive_name).name          # no path traversal
    if not src.exists():
        raise FileNotFoundError(archive_name)
    dest = _publish(src, src.name, user, "restored from archive")
    _audit(user, "restore", src.name)
    return dest
