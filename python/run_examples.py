"""运行全模拟和 0920 实测标定两组示例，比较 LP 补偿前后的曝光图。"""
import argparse
import csv

import numpy as np
from PIL import Image
from scipy.io import loadmat, savemat

from restore_gt import GT, LP, restore
from review import EXAMPLES, MEASURED, ROOT, reviewed_metadata
from audit_0920 import audit
from calibration import (
    auto_line, calibrate_gt, calibrate_lp, depth_trace, gt_map, lp_trace, profile, read_measurement,
)
from converter import GTModel, convert_file

SIM = EXAMPLES / "simulated"
REF = MEASURED / "results"


def calibrate(out, measured):
    g, p = restore() if measured else ({}, {})
    data, spacing = read_measurement(GT if measured else SIM / "measurements/gt.txt")
    z = gt_map(data, True)
    line = np.array(g["line_pixels"]) if measured else auto_line(z)
    steps = g["spacing_um"] if measured else [spacing["X"], spacing["Y"]]
    x, h = profile(z, line, *steps)
    gt, _ = calibrate_gt(x, depth_trace(x, h, g.get("refs_um")),
                         g.get("count", 35), g.get("width_um", 5))
    gt.update(line_pixels=line, spacing_um=steps)
    if measured:
        gt.update(refs_um=g["refs_um"], **reviewed_metadata(g))
    gt_file, lp_file = out / "GT.mat", out / "LP.mat"
    savemat(gt_file, gt)
    x, h = lp_trace(read_measurement(LP if measured else SIM / "measurements/lp.csv")[0])
    periods = np.array(p.get("periods_um", [2, 3, 4, 5, 6, 8, 10, 16, 60]))
    lp, _ = calibrate_lp(x, depth_trace(x, h, p.get("refs_um")), GTModel(gt_file),
                         periods, p.get("amp0", .25), p.get("bands_um"))
    if measured:
        lp.update(refs_um=p["refs_um"], **reviewed_metadata(p))
        for name, result, keys in [("GT", gt, ("dose", "dep_list")),
                                   ("LP", lp, ("f0", "mod", "fit_r2"))]:
            ref = loadmat(REF / f"{name}_0920.mat", squeeze_me=True)
            for key in keys:
                np.testing.assert_allclose(result[key], ref[key], rtol=1e-7, atol=1e-9,
                                           err_msg=f"请复核 {name} 的 {key}")
    savemat(lp_file, lp)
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
        print("注意：0920 的第 2～4 段与 1 μm 图案不符。按记录的 1 μm 像素演示，请先核实加工文件。")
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
