"""Run the synthetic workflow and the 0920 workflow with a simulated phase."""
import argparse
import csv
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.io import loadmat, savemat

from restore_gt import GT, LP, ROOT, PRESETS, restore

sys.path.insert(0, str(ROOT / "dlwl_gt_converter"))
from calibration import (auto_line, calibrate_gt, calibrate_lp, depth_trace,
                         gt_map, lp_trace, profile, read_measurement)
from converter import GTModel, convert_file

SIM = ROOT / "examples/simulated"
REF = ROOT / "results"


def calibrate(out, measured):
    g, p = (PRESETS["GT"], PRESETS["LP"]) if measured else ({}, {})
    data, spacing = read_measurement(GT if measured else SIM / "gt.txt")
    z = gt_map(data, True)
    line = np.array(g["line_pixels"]) if measured else auto_line(z)
    steps = g["spacing_um"] if measured else [spacing["X"], spacing["Y"]]
    x, h = profile(z, line, *steps)
    gt, _ = calibrate_gt(x, depth_trace(x, h, g.get("refs_um")),
                         g.get("count", 35), g.get("width_um", 5))
    gt.update(line_pixels=line, spacing_um=steps)
    if measured:
        gt.update(refs_um=g["refs_um"])
    gt_file, lp_file = out / "GT.mat", out / "LP.mat"
    savemat(gt_file, gt)
    x, h = lp_trace(read_measurement(LP if measured else SIM / "lp.csv")[0])
    periods = np.array(p.get("periods_um", [2, 3, 4, 5, 6, 8, 10, 16, 60]))
    lp, _ = calibrate_lp(x, depth_trace(x, h, p.get("refs_um")), GTModel(gt_file),
                         periods, p.get("amp0", .25), p.get("bands_um"))
    if measured:
        lp.update(refs_um=p["refs_um"])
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
        if measured:
            restore()
            print("正在读取二维 GT 并按复核坐标重新标定…", flush=True)
        gt, lp = calibrate(out, measured)
    phase = (REF if measured else SIM) / "phase.npy"
    report, baseline = {}, {}
    plain = convert_file(gt, phase, out / "GT.bmp")
    convert_file(gt, phase, out / "GT_LP.bmp", lp_file=lp, pixel_um=.25,
                 max_gain=1, report=baseline)
    corrected = convert_file(gt, phase, out / "GT_LP.bmp", lp_file=lp, pixel_um=.25,
                             max_gain="auto", report=report)
    with (out / "scan.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["增益上限", "模拟剂量RMSE", "灰度超限比例"])
        for row in [baseline] + report["scan"]:
            writer.writerow([row["max_gain"], row["rmse"], row["clip_ratio"]])
    if measured:
        for name, image in [("GT", plain), ("GT_LP", corrected)]:
            with Image.open(REF / (name + ".bmp")) as ref:
                np.testing.assert_array_equal(image, np.asarray(ref))
        print("两张 BMP 与 0920 参考结果逐像素一致。")
    print(f"自动选择上限 {report['max_gain']:g} 倍，模拟剂量 RMSE "
          f"{baseline['rmse']:.5f} → {report['rmse']:.5f}，"
          f"灰度超限 {report['clip_ratio']:.2%}。\n输出目录 {out}\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", action="store_true", help="还原实测 CSV 并重新标定，核对 MAT 曲线和 BMP")
    args = parser.parse_args()
    run(False, False)
    run(True, args.raw)
