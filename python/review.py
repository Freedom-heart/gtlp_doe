"""Only associate the nine reviewed windows with the exact 0920 CSV pair."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
EXAMPLES = ROOT / "examples"
MEASURED = EXAMPLES / "0920"


def reviewed_windows(filename, kind):
    config = MEASURED / "review.json"
    if not config.exists():
        return None
    data = json.loads(config.read_text(encoding="utf-8"))
    preset = data[kind]
    if Path(filename).stat().st_size != preset["bytes"]:
        return None
    digest = hashlib.sha256()
    with open(filename, "rb") as source:
        for chunk in iter(lambda: source.read(1024*1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != preset["sha256"]:
        return None
    return preset


def reviewed_design(design=None):
    """Resolve the confirmed 0920 mask. Keep raw CSV restoration stdlib-only."""
    from patterns import Pattern
    expected = Pattern.load(EXAMPLES/"patterns/0.5um/pattern.json")
    if design is not None and design.identity != expected.identity:
        raise ValueError("0920 使用 0.5 μm 图案。请改选 0.5 μm 档或加载配套的 pattern.json。")
    return expected
