"""运行全模拟和 0920 实测标定两组示例，比较 LP 补偿前后的曝光图。"""
import sys
from pathlib import Path
import argparse
import csv

import numpy as np
from PIL import Image
from scipy.io import loadmat, savemat

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from restore_gt import GT, LP, restore
from review import EXAMPLES, MEASURED, ROOT, reviewed_design
from audit_0920 import audit
from calibrate import fit_pair
from calibration import (
    auto_line, calibrate_gt, calibrate_lp, depth_trace, gt_map, lp_trace, profile, read_measurement,
)
from converter import GTModel, convert_file

SIM = EXAMPLES / "simulated"
REF = MEASURED / "results"


def calibrate(out, measured):
    gt_file, lp_file = out / "GT.mat", out / "LP.mat"
    if measured:
        g, p = restore()
        gt, lp = fit_pair(reviewed_design(), GT, LP, g, p)
        for name, result, keys in [("GT", gt, ("dose", "dep_list", "pixel_um")),
                                   ("LP", lp, ("f0", "mod", "all_fit_r2", "band_index", "pixel_um"))]:
            ref = loadmat(REF / f"{name}_0920.mat", squeeze_me=True)
            for key in keys:
                np.testing.assert_allclose(result[key], ref[key], rtol=1e-7, atol=1e-9,
                                           err_msg=f"请复核 {name} 的 {key}")
        savemat(gt_file, gt)
    else:
        data, spacing = read_measurement(SIM / "measurements/gt.txt")
        z = gt_map(data, True)
        line, steps = auto_line(z), [spacing["X"], spacing["Y"]]
        x, h = profile(z, line, *steps)
        gt, _ = calibrate_gt(x, depth_trace(x, h))
        gt.update(line_pixels=line, spacing_um=steps)
        savemat(gt_file, gt)
        x, h = lp_trace(read_measurement(SIM / "measurements/lp.csv")[0])
        lp, _ = calibrate_lp(x, depth_trace(x, h), GTModel(gt_file), [2,3,4,5,6,8,10,16,60])
    savemat(lp_file, lp)
    print(f"GT 最大深度 {gt['dep_list'][-1]:.4f} μm，LP 有效波段 {len(lp['mod'])} 个。")
    return gt_file, lp_file


def write_lp_curve(path, lp_file, cap):
    lp = loadmat(lp_file, squeeze_me=True)
    mtf = lp["mod"]/max(lp["mod"])
    gain = 1/mtf
    values = np.column_stack([lp["band_index"], lp["periods_um"], lp["f0"], lp["mod"],
                              mtf, gain, np.minimum(gain, cap), lp["fit_r2"], lp["bands_um"]])
    header = (f"段号,周期_um,频率_per_um,未归一化调制度,归一化MTF,理论增益,上限{cap:g}倍时增益,"
              "拟合R2,窗口起点_um,窗口终点_um")
    np.savetxt(path, values, fmt="%.9g", delimiter=",", header=header,
               comments="", encoding="utf-8-sig")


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
    if measured:
        write_lp_curve(out / "LP_curve.csv", lp, report["max_gain"])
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
