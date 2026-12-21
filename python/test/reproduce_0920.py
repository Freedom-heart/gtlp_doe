"""Reproduce the measured 0.5 um calibration and verify its downstream BMP."""
import csv
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from shutil import copyfile

import numpy as np
from PIL import Image
from scipy.io import loadmat

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from calibrate import fit_pair, reviewed_windows, report, confirm_pair
from compare_models import compare
from calibration import calibrate_lp
from scipy.io import savemat
from converter import convert_file
from restore_gt import GT, LP, restore
from review import MEASURED, reviewed_design

RESULT = Path(__file__).resolve().parent/"result"
REF = MEASURED/"results"


def check_model(folder, name, model, fields):
    original = loadmat(REF/f"{name}_0920.mat", squeeze_me=True)
    exported = loadmat(folder/f"{name}.mat", squeeze_me=True)
    for key in fields:
        np.testing.assert_allclose(exported[key],original[key], rtol=1e-7, atol=1e-9)
    for key in ("distance_um","depth_um","windows_um"):
        np.testing.assert_array_equal(exported[key],model[key])


def samples(folder, gt, lp):
    centers = gt["centers_um"]
    if gt["descending"]:
        centers = centers[::-1]
    with (folder/"GT_points.csv").open("w",encoding="utf-8-sig",newline="") as dest:
        rows = csv.writer(dest)
        rows.writerow(["灰度","取样中心_um","实测相对深度_um"])
        rows.writerows(zip(gt["raw_dose"], centers, gt["raw_depth"]))
    with (folder/"LP_points.csv").open("w",encoding="utf-8-sig",newline="") as dest:
        rows = csv.writer(dest)
        rows.writerow(["段号","周期_um","空间频率_per_um","窗口起点_um","窗口终点_um",
                       "调制度","归一化MTF","R2","用于补偿"])
        for i,t in enumerate(lp["all_periods_um"]):
            m = lp["all_mod"][i]
            rows.writerow([i+1,t,1/t,*lp["windows_um"][i],m,m/max(lp["mod"]),
                           lp["all_fit_r2"][i],int(lp["valid_mask"][i])])


if __name__ == "__main__":
    restore()
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        # Frozen legacy sample fixtures, not production model exports.
        gt,lp = fit_pair(reviewed_design(), GT, LP, reviewed_windows(GT,"GT"), reviewed_windows(LP,"LP"))
        for kind,data in (("GT",gt),("LP",lp)):
            savemat(work/(kind+".mat"),data)
            report(kind,data).save(work/(kind+"_review.png"))
        check_model(work,"GT",gt,("dose","dep_list","raw_depth","pixel_um"))
        check_model(work,"LP",lp,("f0","mod","all_fit_r2","valid_mask","pixel_um"))
        samples(work,gt,lp)
        dose = convert_file(work/"GT.mat", REF/"phase.npy", work/"GT_LP.bmp", lp_file=work/"LP.mat")
        with Image.open(REF/"GT_LP.bmp") as expected:
            np.testing.assert_array_equal(dose, np.asarray(expected))
        (RESULT/"legacy").mkdir(exist_ok=True)
        for path in work.iterdir():
            copyfile(path, RESULT/"legacy"/path.name)
        print(f"GT {gt['dep_list'][-1]:.4f} μm，LP 采用 {len(lp['mod'])}/9 段。曝光 BMP 与参考图逐像素一致。")


    # Reference-only approval fixture. Interactive users must review their own fits.
    def fixture(kind,data):
        if kind=="GT":
            return np.ones(len(data["raw_dose"]),bool),("pchip","inverse")
        return data["valid_mask"],("lorentz2",)

    def measure(model):
        result,_ = calibrate_lp(lp["distance_um"],lp["depth_um"],model,
                                bands=lp["all_bands_um"],design=reviewed_design(),allow_weak=[1])
        result["refs_um"] = lp["refs_um"]
        return result

    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        confirm_pair((gt,measure),work,fixture)
        convert_file(work/"GT.mat", REF/"phase.npy", work/"GT_LP.bmp", lp_file=work/"LP.mat")
        for file in work.iterdir():
            copyfile(file, RESULT/file.name)
    compare(RESULT)
    print("另已更新同曲线反求 PCHIP / lorentz2 回归样例和模型对照表。")
