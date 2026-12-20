"""Only associate the nine reviewed windows with the exact 0920 CSV pair."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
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
    preset.update(pixel_um=data["pixel_um"], pattern_id="0920-reviewed")
    if kind == "LP":
        rows = [(i, band) for i,band in enumerate(preset["windows"], 1) if band["period_um"] is not None]
        preset.update(periods_um=[row["period_um"] for _,row in rows],
                      bands_um=[row["x_um"] for _,row in rows], band_index=[i for i,_ in rows])
    return preset


def reviewed_metadata(preset):
    return {k: preset[k] for k in ("pixel_um", "pattern_id", "band_index") if k in preset}
