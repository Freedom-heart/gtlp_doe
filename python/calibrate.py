"""Calibrate one new pair of instrument exports against its actual GTLP layout."""
import argparse
from pathlib import Path
from io import BytesIO

import numpy as np
from scipy.io import savemat
from calibration import (read_measurement, gt_map, auto_line, profile, depth_trace,
                         lp_trace, calibrate_gt, calibrate_lp)
from curves import report
from converter import GTModel
from patterns import Pattern
from review import reviewed_windows, reviewed_design


def calibrate_pair(design, gt_csv, lp_csv, output, *, reverse=False, dx=None, dy=None):
    output = Path(output)
    gt_path, lp_path = output/"GT.mat", output/"LP.mat"
    if any((output/name).exists() for name in ("GT.mat", "LP.mat", "GT_review.png", "LP_review.png")):
        raise FileExistsError("目录里已有标定表，请选择一个新目录。")
    g = reviewed_windows(gt_csv, "GT")
    p = reviewed_windows(lp_csv, "LP")
    if g or p:
        design = reviewed_design(design)
    if bool(g) != bool(p):
        raise ValueError("只有一份文件匹配 0920，请检查 GT 与 LP 是否来自同一批次。")
    if g and (reverse or dx is not None or dy is not None):
        raise ValueError("0920 已有复核坐标，请取消反向读取并留空 Δx 和 Δy。")
    gt, lp = fit_pair(design, gt_csv, lp_csv, g or {}, p or {}, reverse, dx, dy)
    images = [report(kind, model) for kind, model in (("GT", gt), ("LP", lp))]
    output.mkdir(parents=True, exist_ok=True)
    for image,path,model in zip(images, (gt_path, lp_path), (gt, lp)):
        image.save(path.with_name(path.stem+"_review.png"))
        savemat(path, model)
    return gt, lp


def fit_pair(design, gt_csv, lp_csv, g, p, reverse=False, dx=None, dy=None):
    data, step = read_measurement(gt_csv)
    z = gt_map(data, True)
    line = np.asarray(g["line_pixels"]) if g else auto_line(z)
    spacing = g.get("spacing_um", [step.get("X") if dx is None else dx,
                                  step.get("Y") if dy is None else dy])
    if None in spacing:
        raise ValueError("GT 表头中缺少测量步长，请填写测量步长 Δx、Δy（μm）。")
    x, h = profile(z, line, *spacing)
    gt, _ = calibrate_gt(x, depth_trace(x,h,g.get("refs_um")),
                         width=g.get("width_um",5.), design=design)
    gt.update(line_pixels=line, spacing_um=spacing)
    if g:
        gt.update(refs_um=g["refs_um"])
    x, h = lp_trace(read_measurement(lp_csv)[0])
    if reverse:
        x, h = x[-1]-x[::-1], h[::-1]
    # Keep the output directory untouched on a failed LP fit.
    buf = BytesIO()
    savemat(buf, gt)
    buf.seek(0)
    lp, _ = calibrate_lp(x, depth_trace(x,h,p.get("refs_um")), GTModel(buf),
                         bands=p.get("bands_um"), design=design, allow_weak=p.get("allow_weak",()))
    if p:
        lp.update(refs_um=p["refs_um"])
    return gt, lp


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="按同一份 pattern.json 标定二维 GT 和一维 LP。")
    parser.add_argument("config")
    parser.add_argument("gt_csv")
    parser.add_argument("lp_csv")
    parser.add_argument("output")
    parser.add_argument("--dx", type=float, help="GT 转置后列间距，μm")
    parser.add_argument("--dy", type=float, help="GT 转置后行间距，μm")
    parser.add_argument("--reverse", action="store_true", help="LP 从长周期端开始扫描")
    args = parser.parse_args()
    try:
        gt, lp = calibrate_pair(Pattern.load(args.config), args.gt_csv, args.lp_csv,
                                args.output, reverse=args.reverse, dx=args.dx, dy=args.dy)
    except (ValueError, TypeError, OSError) as exc:
        parser.error(str(exc))
    print(f"最大深度 {gt['dep_list'][-1]:.4f} μm，已保存 GT.mat 和 LP.mat。")
    for i,(t,r,valid) in enumerate(zip(lp["all_periods_um"], lp["all_fit_r2"], lp["valid_mask"]),1):
        status = "采用" if valid else "弱信号，未纳入补偿"
        print(f"第 {i} 段，周期 {t:g} μm，频率 {1/t:.6g} μm⁻¹，R² {r:.4f}，{status}")
