"""Only use the 0920 sampling coordinates for byte-identical exports."""
import hashlib
import json
from pathlib import Path


def reviewed_windows(filename, kind):
    """Optional, manually reviewed coordinates only for these exact measurement files."""
    config = Path(__file__).with_name("review_0920.json")
    if not config.exists():
        return None
    preset = json.loads(config.read_text(encoding="utf-8"))[kind]
    if Path(filename).stat().st_size != preset["bytes"]:
        return None
    digest = hashlib.sha256()
    with open(filename, "rb") as source:
        for chunk in iter(lambda: source.read(1024*1024), b""):
            digest.update(chunk)
    return preset if digest.hexdigest() == preset["sha256"] else None
