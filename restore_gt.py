"""Restore the 0920 instrument export with Python's standard library."""
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "0920"
SUFFIX = "_ml3_normal_0.6_0.9_160_f0_130s_0920.csv"
GT, LP = (DATA / (key + SUFFIX) for key in ("gt", "lp"))
PRESETS = json.loads((ROOT / "dlwl_gt_converter/review_0920.json").read_text(encoding="utf-8"))


def verify(path, preset):
    digest = hashlib.sha256()
    with path.open("rb") as src:
        for block in iter(lambda: src.read(1024 * 1024), b""):
            digest.update(block)
    if path.stat().st_size != preset["bytes"] or digest.hexdigest() != preset["sha256"]:
        raise ValueError(f"{path.name} 校验失败。请保留现有数据，在新目录解压完整发布包后重试。")


def restore():
    verify(LP, PRESETS["LP"])
    if not GT.exists():
        print("正在合并 5 个分卷并还原 0920 二维 GT，请稍候…", flush=True)
        with tempfile.TemporaryDirectory(dir=DATA) as directory:
            joined = Path(directory) / "gt.gz"
            raw = Path(directory) / "gt.csv"
            with joined.open("wb") as dest:
                for index in range(5):
                    part = DATA / "parts" / f"gt-0920.csv.gz.part{index:03d}"
                    with part.open("rb") as src:
                        shutil.copyfileobj(src, dest, 1024 * 1024)
            with gzip.open(joined, "rb") as src, raw.open("wb") as dest:
                shutil.copyfileobj(src, dest, 1024 * 1024)
            verify(raw, PRESETS["GT"])
            raw.rename(GT)
    else:
        verify(GT, PRESETS["GT"])
    print(f"GT、LP 原始 CSV 均已通过 SHA-256 校验。\n{GT}\n{LP}")


if __name__ == "__main__":
    try:
        restore()
    except (OSError, EOFError, ValueError) as exc:
        raise SystemExit(f"还原失败，请检查分卷和剩余磁盘空间。{exc}")
