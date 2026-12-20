"""Calibrate one new pair of instrument exports against its actual GTLP layout."""
import argparse
from pathlib import Path
from io import BytesIO

from scipy.io import savemat
from calibration import (read_measurement, gt_map, auto_line, profile, depth_trace,
                         lp_trace, calibrate_gt, calibrate_lp)
from converter import GTModel
from patterns import Pattern
from review import reviewed_windows


def calibrate_pair(design, gt_csv, lp_csv, output, *, reverse=False, dx=None, dy=None):
    output = Path(output)
    gt_path, lp_path = output/"GT.mat", output/"LP.mat"
    if gt_path.exists() or lp_path.exists():
        raise FileExistsError("目录里已有标定表，请选择一个新目录。")
    if reviewed_windows(lp_csv, "LP") or reviewed_windows(gt_csv, "GT"):
        raise ValueError("0920 的实测周期与 1 μm 图不一致，请用 run_examples.py --raw 单独复核。")
    data, step = read_measurement(gt_csv)
    z = gt_map(data, True)
    line = auto_line(z)
    spacing = [step.get("X") if dx is None else dx, step.get("Y") if dy is None else dy]
    if None in spacing:
        raise ValueError("GT 表头中缺少测量步长，请用 --dx、--dy 指定行列间距（μm）。")
    x, h = profile(z, line, *spacing)
    gt, _ = calibrate_gt(x, depth_trace(x,h), design=design)
    gt.update(line_pixels=line, spacing_um=spacing)
    x, h = lp_trace(read_measurement(lp_csv)[0])
    if reverse:
        x, h = x[-1]-x[::-1], h[::-1]
    # Keep the output directory untouched on a failed LP fit.
    buf = BytesIO()
    savemat(buf, gt)
    buf.seek(0)
    lp, _ = calibrate_lp(x, depth_trace(x,h), GTModel(buf), design=design)
    output.mkdir(parents=True, exist_ok=True)
    savemat(gt_path, gt)
    savemat(lp_path, lp)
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
    for t,f,r in zip(lp["periods_um"], lp["f0"], lp["fit_r2"]):
        print(f"周期 {t:g} μm，频率 {f:.6g} μm⁻¹，R² {r:.4f}")
