"""Restore the 0920 instrument export with Python's standard library."""
import sys
from pathlib import Path
import gzip
import shutil
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from review import MEASURED, reviewed_windows

DATA = MEASURED / "measurements"
SUFFIX = "_ml3_normal_0.6_0.9_160_f0_130s_0920.csv"
GT, LP = (DATA / (key + SUFFIX) for key in ("gt", "lp"))


def verify(path, kind):
    preset = reviewed_windows(path, kind)
    if preset is None:
        raise ValueError(f"{path.name} 或复核配置校验失败。请保留现有数据，在新目录解压完整包后重试。")
    return preset


def restore():
    lp = verify(LP, "LP")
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
            gt = verify(raw, "GT")
            raw.rename(GT)
    else:
        gt = verify(GT, "GT")
    print(f"GT、LP 原始 CSV 均已通过 SHA-256 校验。\n{GT}\n{LP}", flush=True)
    return gt, lp


if __name__ == "__main__":
    try:
        restore()
    except (OSError, EOFError, ValueError) as exc:
        raise SystemExit(f"还原失败，请检查分卷和剩余磁盘空间。{exc}")
