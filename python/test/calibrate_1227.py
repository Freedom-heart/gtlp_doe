"""Replay the reviewed 1227 measurement windows and analytic model choices."""
import csv
import hashlib
import lzma
from pathlib import Path
import sys
import tempfile

import numpy as np
from scipy.optimize import minimize_scalar

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from calibrate import prepare_pair, approved, export, in_memory_gt
from calibration import calibrate_lp
from curves import plot
from model_selection import compare
from patterns import Pattern

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "examples/1227"
RAW = DATA / "measurements"
GT, LP = [RAW / (s + "_ml3_normal_0.6_0.9_160_f0_130s_1227.csv") for s in ("gt", "lp")]
GT_HASH = "d3383454cae568b5d8779a3fa6ea8734718dd480fc4c12778fed632f71def5e5"
LP_HASH = "56aca74f3794e64b7fa8985b3c22c3fe09f974d87d32a645fd206119d722d0e1"


def verify(path, expected):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for buf in iter(lambda: f.read(1048576), b""):
            digest.update(buf)
    if digest.hexdigest() != expected:
        raise ValueError(f"{path.name} 与 data2.0 不符，停止套用 1227 取样窗。")


def restore():
    verify(LP, LP_HASH)
    if GT.exists():
        verify(GT, GT_HASH)
        return
    with tempfile.TemporaryDirectory(dir=GT.parent) as tmp:
        path = Path(tmp) / GT.name
        decoder = lzma.LZMADecompressor()
        with path.open("wb") as dst:
            for part in sorted((RAW/"parts").glob("gt-1227.csv.xz.part*")):
                with part.open("rb") as src:
                    for buf in iter(lambda: src.read(1048576), b""):
                        dst.write(decoder.decompress(buf))
        if not decoder.eof or decoder.unused_data:
            raise ValueError("GT 分卷缺失或损坏。也可从 data2.0 下载原 CSV。")
        verify(path, GT_HASH)
        path.rename(GT)


def period_check(data, band, nominal):
    """Local period check only. The actual MTF is evaluated at the design frequency."""
    x = data["distance_um"]
    keep = (x >= band[0]) & (x <= band[1])
    t = x[keep] - band[0]
    y = data["dose_trace"][keep]

    def error(period):
        arg = 2*np.pi*t/period
        basis = np.column_stack([np.sin(arg), np.cos(arg), t, np.ones_like(t)])
        return np.mean((basis @ np.linalg.lstsq(basis, y, rcond=None)[0] - y)**2)

    return minimize_scalar(error, bounds=(.85*nominal, 1.15*nominal), method="bounded").x


def run(out):
    restore()
    design = Pattern.load(DATA/"pattern.json")
    if design.identity != "fadca89df2eb2f3f4ae399c64015717ec33c3254caa8d138c45bd474e309d7fa":
        raise ValueError("请使用 1227 配套图案。")
    gt, measure = prepare_pair(design, GT, LP, out)
    scores = []

    def select(kind, data):
        mask = np.ones(35, bool) if kind == "GT" else data["valid_mask"]
        table, _, count = compare(kind, data, mask)
        for row in table:
            scores.append([kind, row.name, row.rmse, row.r2, row.validation, count, row.status])
        return mask, ("logsoftplus", "inverse") if kind == "GT" else ("poly5",)

    fields, gt = approved("GT", gt, select)
    model = in_memory_gt(fields)
    auto = measure(model)
    # 6% automatic trim includes the first band's edge transition. Apply the
    # same physical exclusion to every segment of this exact measured trace.
    default = auto["all_bands_um"]
    mid = default.mean(axis=1, keepdims=True)
    bands = mid + (default-mid)/.88 + np.array([5., -5.])
    lp, _ = calibrate_lp(auto["distance_um"], auto["depth_um"], model,
                         bands=bands, design=design)
    lp["refs_um"] = auto["refs_um"]
    params, lp = approved("LP", lp, select)
    out.mkdir(parents=True, exist_ok=False)
    for kind, payload, data in [("GT", fields, gt), ("LP", params, lp)]:
        export(out/(kind+".mat"), kind, payload, data)
    plot("LP", lp, True, 900, 310, trace="dose_trace").save(out/"LP_trace.png")
    with (out/"models.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["kind","model","rmse","r2","loo_rmse","n_holdout","status"])
        writer.writerows(scores)
    with (out/"bands.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["period_um","frequency_per_um","start_um","end_um","period_check_um",
                         "auto_r2","reviewed_r2","relative_mtf"])
        for i, (period, band) in enumerate(zip(design.periods_um, bands)):
            writer.writerow([period, 1/period, *band, period_check(lp, band, period),
                             auto["all_fit_r2"][i], lp["fit_r2"][i], lp["mod"][i]/max(lp["mod"])])
    print(out, "GT max (um)", gt["dep_max"], "LP periods (um)", lp["periods_um"])


if __name__ == "__main__":
    run(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/"outputs/calibration_1227")
