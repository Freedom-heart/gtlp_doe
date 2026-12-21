"""Calibrate one new pair of instrument exports against its actual GTLP layout."""
import argparse
from pathlib import Path
from io import BytesIO

import numpy as np
from scipy.io import savemat
from calibration import (read_measurement, gt_depth, instrument_spacing, gt_map, auto_line, profile,
                         lp_trace, lp_depth, calibrate_gt, calibrate_lp)
from curves import report
from converter import GTModel
from fitting import fit
import csv
from patterns import Pattern
from review import reviewed_windows, reviewed_design


def prepare_pair(design, gt_csv, lp_csv, output, *, reverse=False, dx=None, dy=None):
    output = Path(output)
    if any((output/name).exists() for name in ("GT.mat", "LP.mat", "GT_review.png", "LP_review.png", "GT_points.csv", "LP_points.csv")):
        raise FileExistsError("目录里已有标定表，请选择一个新目录。")
    g = reviewed_windows(gt_csv, "GT")
    p = reviewed_windows(lp_csv, "LP")
    if g or p:
        design = reviewed_design(design)
    if bool(g) != bool(p):
        raise ValueError("只有一份文件匹配 0920，请检查 GT 与 LP 是否来自同一批次。")
    if g and (reverse or dx is not None or dy is not None):
        raise ValueError("0920 已有复核坐标，请取消反向读取并留空 Δx 和 Δy。")
    return extract(design,gt_csv,lp_csv,g or {},p or {},reverse,dx,dy)


def extract(design, gt_csv, lp_csv, g, p, reverse=False, dx=None, dy=None):
    data, step = read_measurement(gt_csv)
    z = gt_map(data, True)
    step = instrument_spacing(data,step)
    line = np.asarray(g["line_pixels"]) if g else auto_line(z)
    spacing = g.get("spacing_um", [step.get("X") if dx is None else dx,
                                  step.get("Y") if dy is None else dy])
    if None in spacing:
        raise ValueError("GT 表头中缺少测量步长，请填写测量步长 Δx、Δy（μm）。")
    x, h = profile(z, line, *spacing)
    depth,refs = gt_depth(x,h,design,g.get("refs_um"))
    gt, _ = calibrate_gt(x, depth,
                         width=g.get("width_um",5.), design=design)
    gt.update(line_pixels=line, spacing_um=spacing)
    if refs is not None:
        gt.update(refs_um=refs)
    x, h = lp_trace(read_measurement(lp_csv)[0])
    if reverse:
        x, h = x[-1]-x[::-1], h[::-1]
    depth,refs = lp_depth(x,h,design,p.get("refs_um"))

    def measure_lp(model):
        lp,_ = calibrate_lp(x,depth,model,bands=p.get("bands_um"),design=design,
                            allow_weak=range(1,len(design.periods_um)+1))
        if refs is not None:
            lp.update(refs_um=refs)
        return lp
    return gt,measure_lp


def in_memory_gt(payload):
    buf = BytesIO()
    savemat(buf,payload)
    buf.seek(0)
    return GTModel(buf)


def fit_pair(design, gt_csv, lp_csv, g, p, reverse=False, dx=None, dy=None):
    """Legacy sample-only regression, never exports a model."""
    gt,measure = extract(design,gt_csv,lp_csv,g,p,reverse,dx,dy)
    return gt,measure(in_memory_gt(gt))


def approved(kind,data,choose):
    if choose is None:
        raise ValueError("请先检查并确认拟合模型。")
    selection = choose(kind,data)
    if selection is None:
        raise ValueError("未确认拟合，未保存。")
    mask,names = selection
    fields,curves,limits,errors,notes = fit(kind,data,mask,names)
    if errors:
        raise ValueError(" ".join(errors))
    data = dict(data,selected=mask,models=names)
    c = curves[0]
    grid = np.linspace(*limits[0],500)
    data["preview_xy"] = grid,c.fn(grid)
    if kind=="GT":
        data.update(dep_max=fields["gt_model"]["dep_max"])
    else:
        data.update(valid_mask=mask,mod=data["all_mod"][mask],f0=1/data["all_periods_um"][mask],
                    fit_r2=data["all_fit_r2"][mask],periods_um=data["all_periods_um"][mask],
                    bands_um=data["all_bands_um"][mask],band_index=np.flatnonzero(mask)+1)
    return fields,data


def export(path,kind,payload,data):
    path = Path(path)
    png = path.with_name(path.stem+"_review.png")
    points = path.with_name(path.stem+"_points.csv")
    report(kind,data).save(png)
    keys = ["raw_dose","raw_depth"] if kind=="GT" else ["all_periods_um","all_mod","all_fit_r2"]
    with points.open("w",encoding="utf-8-sig",newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow([*keys,"used","model"])
        for i,used in enumerate(data["selected"]):
            writer.writerow([*(data[k][i] for k in keys),int(used),"/".join(data["models"])])
    savemat(str(path),payload,appendmat=False)


def confirm_pair(prepared,output,choose):
    from tempfile import TemporaryDirectory
    gt,measure = prepared
    g,gt = approved("GT",gt,choose)
    p,lp = approved("LP",measure(in_memory_gt(g)),choose)
    # Delay even review files until both models have been approved.
    output = Path(output)
    output.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(dir=output) as tmp:
        for kind,payload,data in (("GT",g,gt),("LP",p,lp)):
            export(Path(tmp)/(kind+".mat"),kind,payload,data)
        files = list(Path(tmp).iterdir())
        if any((output/f.name).exists() for f in files):
            raise FileExistsError("目标文件已存在，请选择新目录。")
        for f in files:
            f.rename(output/f.name)
    return gt,lp


def calibrate_pair(design, gt_csv, lp_csv, output, *, choose=None, **options):
    prepared = prepare_pair(design,gt_csv,lp_csv,output,**options)
    return confirm_pair(prepared,output,choose)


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
    import tkinter as tk
    from fit_review import review
    from widgets import theme
    root = tk.Tk()
    root.title("标定模型复核")
    theme(root)
    root.update()
    try:
        gt, lp = calibrate_pair(Pattern.load(args.config), args.gt_csv, args.lp_csv,
                                args.output, choose=lambda k,d:review(root,k,d), reverse=args.reverse, dx=args.dx, dy=args.dy)
    except (ValueError, TypeError, OSError) as exc:
        parser.error(str(exc))
    finally:
        root.destroy()
    print(f"最大深度 {gt['dep_max']:.4f} μm，已保存 GT.mat 和 LP.mat。")
    for i,(t,r,valid) in enumerate(zip(lp["all_periods_um"], lp["all_fit_r2"], lp["valid_mask"]),1):
        status = "采用" if valid else "弱信号，未纳入补偿"
        print(f"第 {i} 段，周期 {t:g} μm，频率 {1/t:.6g} μm⁻¹，R² {r:.4f}，{status}")
