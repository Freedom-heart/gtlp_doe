"""Reproducible interpolation check. Hold out one interior sample per fit.
Endpoints and the MTF normalization reference are kept fixed.
"""
import csv
from pathlib import Path
import sys

import numpy as np
from scipy.io import loadmat

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fitting import GT_TYPES, LP_TYPES, fit
from calibration import calibrate_lp
from converter import GTModel


def compare(folder):
    gt,lp = [loadmat(folder/"legacy"/(k+".mat"),squeeze_me=True,mat_dtype=True)
             for k in ("GT","LP")]
    lp,_ = calibrate_lp(lp["distance_um"],lp["depth_um"],GTModel(folder/"GT.mat"),
                        lp["all_periods_um"],lp["amp0"],lp["all_bands_um"],allow_weak=[1])
    rows = []
    for kind,data,models,base in [
        ("GT",gt,GT_TYPES,np.ones(len(gt["raw_depth"]),bool)),
        ("LP",lp,LP_TYPES,lp["valid_mask"]),
    ]:
        for name in models:
            for direction in range(2 if kind=="GT" else 1):
                names = [name] if kind=="LP" else ["pchip","pchip"]
                names[direction] = name
                _,curves,_,errors,_ = fit(kind,data,base,names)
                curve = curves[direction]
                residuals = []
                failed = 0
                for i in np.flatnonzero(base)[1:-1]:
                    mask = base.copy()
                    mask[i] = False
                    try:
                        _,c,bounds,bad,_ = fit(kind,data,mask,names)
                        if bad:
                            failed += 1
                        if kind=="LP":
                            x,y = 1/data["all_periods_um"][i],data["all_mod"][i]/data["mod"].max()
                        else:
                            x,y = data["raw_dose"][i],data["raw_depth"][i]
                            if direction:
                                x,y = y,x
                        v = c[direction].fn(np.clip(x,*bounds[direction]))
                        residuals.append(v-y)
                    except (ValueError, RuntimeError, FloatingPointError):
                        failed += 1
                key = "MTF" if kind=="LP" else ("inverse_gray" if direction else "forward_um")
                rmse = np.sqrt(np.mean(np.square(residuals))) if residuals else ""
                rows.append((key,name,curve.metrics(),not errors,len(residuals),failed,rmse))
    with (folder/"comparison.csv").open("w",newline="",encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(("quantity","model","training","valid_full","folds_scored",
                         "invalid_or_failed_folds","interior_RMSE_including_invalid"))
        writer.writerows(rows)


if __name__=="__main__":
    compare(Path(__file__).with_name("result"))
