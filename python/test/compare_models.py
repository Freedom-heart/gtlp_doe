"""Recompute the same comparison as the interactive review of 0920."""
import csv
from pathlib import Path
import sys

import numpy as np
from scipy.io import loadmat

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from model_selection import compare as rank
from calibration import calibrate_lp
from converter import GTModel


def compare(folder):
    gt,lp = [loadmat(folder/"legacy"/(k+".mat"),squeeze_me=True,mat_dtype=True)
             for k in ("GT","LP")]
    lp,_ = calibrate_lp(lp["distance_um"],lp["depth_um"],GTModel(folder/"GT.mat"),
                        lp["all_periods_um"],lp["amp0"],lp["all_bands_um"],allow_weak=[1])
    with (folder/"comparison.csv").open("w",newline="",encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(("quantity","model","training_RMSE","training_R2","holdout_count",
                         "interior_RMSE","status","recommended"))
        for kind,data,mask in [("GT",gt,np.ones(len(gt["raw_depth"]),bool)),("LP",lp,lp["valid_mask"])]:
            rows,best,count = rank(kind,data,mask)
            for r in rows:
                writer.writerow(["forward_um" if kind=="GT" else "MTF",r.name,r.rmse,r.r2,count,
                                 r.validation if np.isfinite(r.validation) else "",r.status,int(r is best)])


if __name__=="__main__":
    compare(Path(__file__).with_name("result"))
