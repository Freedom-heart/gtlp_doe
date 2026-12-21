"""运行全模拟和 0920 实测标定两组示例，比较 LP 补偿前后的曝光图。"""
import sys
from pathlib import Path
import argparse
import csv

import numpy as np
from PIL import Image
from scipy.io import loadmat, savemat

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from reproduce_0920 import rebuild
from review import EXAMPLES, MEASURED, ROOT, reviewed_design
from audit_0920 import audit
from calibrate import approved
from tempfile import TemporaryDirectory
from shutil import copyfile
from calibration import (
    auto_line, calibrate_gt, calibrate_lp, depth_trace, gt_map, lp_trace, profile, read_measurement,
)
from converter import GTModel, convert_file

SIM = EXAMPLES / "simulated"
REF = MEASURED / "results"


def calibrate(out, measured):
    gt_file, lp_file = out / "GT.mat", out / "LP.mat"
    if measured:
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            gt,lp = rebuild(work)
            for name in ("GT","LP"):
                copyfile(work/(name+".mat"), out/(name+".mat"))
    else:
        data, spacing = read_measurement(SIM / "measurements/gt.txt")
        z = gt_map(data, True)
        line, steps = auto_line(z), [spacing["X"], spacing["Y"]]
        x, h = profile(z, line, *steps)
        gt, _ = calibrate_gt(x, depth_trace(x, h))
        gt.update(line_pixels=line, spacing_um=steps)
        fields,_ = approved("GT",gt,lambda k,d:(np.ones(len(d["raw_depth"]),bool),("bernstein5","inverse")))
        savemat(gt_file,fields)
        x, h = lp_trace(read_measurement(SIM / "measurements/lp.csv")[0])
        lp, _ = calibrate_lp(x, depth_trace(x, h), GTModel(gt_file), [2,3,4,5,6,8,10,16,60])
        fields,_ = approved("LP",lp,lambda k,d:(d["valid_mask"],("exp1",)))
        savemat(lp_file,fields)
    print(f"GT 最大深度 {gt['dep_list'][-1]:.4f} μm，LP 有效波段 {len(lp['mod'])} 个。")
    return gt_file, lp_file


def run(measured, raw):
    out = ROOT / "outputs" / ("0920" if measured else "simulated")
    out.mkdir(parents=True, exist_ok=True)
    print("0920 实测标定 + 模拟相位" if measured else "全模拟标定 + 模拟相位", flush=True)
    if measured and not raw:
        gt, lp = REF / "GT_0920.mat", REF / "LP_0920.mat"
    else:
        gt, lp = calibrate(out, measured)
    phase = (REF if measured else SIM) / "phase.npy"
    if measured:
        print("0920 采用 0.5 μm 图案。首段 1 μm 周期信号较弱，补偿使用第 2～9 段。")
        audit(out / "period_check.csv", gt)
    pixel = GTModel(gt).pixel_um if measured else .25
    report, baseline = {}, {}
    # Unit gain leaves GT unchanged while scoring it against the same LP response.
    plain = convert_file(gt, phase, out / "GT.bmp", lp_file=lp, pixel_um=pixel,
                         max_gain=1, report=baseline)
    corrected = convert_file(gt, phase, out / "GT_LP.bmp", lp_file=lp, pixel_um=pixel,
                             report=report, predict=True)
    with (out / "scan.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["增益上限", "模拟剂量RMSE", "灰度超限比例"])
        for row in [baseline] + report["scan"]:
            writer.writerow([row["max_gain"], row["rmse"], row["clip_ratio"]])
    expected = REF if measured else SIM / "results"
    for name, image in [("GT", plain), ("GT_LP", corrected)]:
        with Image.open(expected / (name + ".bmp")) as ref:
            np.testing.assert_array_equal(image, np.asarray(ref))
    print("两张 BMP 与参考结果逐像素一致。")
    print(f"自动选择上限 {report['max_gain']:g} 倍，模拟剂量 RMSE "
          f"{baseline['rmse']:.5f} → {report['rmse']:.5f}，"
          f"灰度超限 {report['clip_ratio']:.2%}。\n输出目录 {out}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true", help="还原实测 CSV 并重新标定，核对 MAT 曲线和 BMP")
    args = parser.parse_args()
    run(False, False)
    run(True, args.raw)
