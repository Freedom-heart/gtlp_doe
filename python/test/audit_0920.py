"""Compare both real BMPs and all nine 0920 LP windows without relabelling weak bands."""
import sys
from pathlib import Path
import argparse
import csv

import numpy as np
from PIL import Image
from scipy.optimize import minimize_scalar

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from calibration import calibrate_lp, depth_trace, lp_trace, read_measurement
from converter import GTModel
from patterns import Pattern
from restore_gt import LP, verify
from review import EXAMPLES, MEASURED, ROOT, reviewed_design


def r2(x, y, f):
    t = x-x.mean()
    phase = 2*np.pi*f*t
    base = np.column_stack([t,np.ones_like(t)])
    full = np.column_stack([base,np.cos(phase),np.sin(phase)])
    def residual(matrix):
        return np.var(y-matrix @ np.linalg.lstsq(matrix,y,rcond=None)[0])
    return 1-residual(full)/max(1e-15,residual(base))


def estimate(x, y):
    # Search at least 1.5 cycles per window. Refine the strongest spectral line
    # continuously, without using either mask's nominal frequency as a seed.
    length = np.ptp(x)
    freq = np.fft.rfftfreq(8*len(x), np.median(np.diff(x)))
    valid = (freq >= 1.5/length) & (freq <= 1.25)
    clean = y-np.polyval(np.polyfit(x,y,1),x)
    spectrum = np.abs(np.fft.rfft(clean,8*len(x)))
    peak = freq[valid][np.argmax(spectrum[valid])]
    delta = .4/length
    fit = minimize_scalar(lambda f:-r2(x,y,f),bounds=(max(1.5/length,peak-delta), peak+delta),
                          method="bounded",options={"xatol":1e-9})
    return 1/fit.x, -fit.fun


def audit(output, gt_path=MEASURED/"results/GT_0920.mat"):
    plans = []
    for label in ("1um", "0.5um"):
        directory = EXAMPLES/"patterns"/label
        design = Pattern.load(directory/"pattern.json")
        with Image.open(next(directory.glob("26*.bmp"))) as source:
            pixels = np.asarray(source)
        regenerated = design.raster()
        if pixels.shape != regenerated.shape or np.max(np.abs(pixels.astype(int)-regenerated)) > 1:
            raise ValueError("图案与参考 BMP 不匹配")
        print(label, "像素差异数", np.count_nonzero(pixels != regenerated))
        plans.append(design)
    review = verify(LP,"LP")
    x,h = lp_trace(read_measurement(LP)[0])
    gt = GTModel(gt_path)
    depth = depth_trace(x,h,review["refs_um"])
    dose = gt.depth_to_dose(depth)
    result, windows = calibrate_lp(x, depth, gt, bands=review["bands_um"],
                                   design=reviewed_design(), allow_weak=review["allow_weak"])
    rows = []
    for i,(a,b) in enumerate(windows):
        sel = (x>=a)&(x<=b)
        t,y = x[sel],dose[sel]
        period, score = estimate(t,y)
        row = [i+1,a,b]
        for plan in plans:
            nominal = plan.periods_um[i]
            row.extend([nominal, round(r2(t,y,1/nominal),6)])
        chosen = result["all_periods_um"][i] if result["valid_mask"][i] else None
        row.extend([round(period,5) if chosen else "", round(score,5) if chosen else "",
                    chosen or "", 1/chosen if chosen else "", "复核采用" if chosen else "设计周期 1 μm，信号弱，排除"])
        rows.append(row)
    output = Path(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open("w",encoding="utf-8-sig",newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["段号","起点_um","终点_um","原cal_lp周期_um","原cal_lp_R2","实际0.5um图周期_um",
                         "实际0.5um图_R2","自由拟合周期_um","自由拟合_R2","采用周期_um","采用频率_per_um","状态"])
        writer.writerows(rows)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=ROOT/"outputs/0920/period_check.csv")
    args = parser.parse_args()
    audit(args.output)
    print(args.output)
