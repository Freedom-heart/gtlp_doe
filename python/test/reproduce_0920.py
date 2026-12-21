"""Rebuild the analytic 0920 fixtures from the original instrument exports."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from shutil import copyfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from calibrate import calibrate_pair
from compare_models import compare
from converter import convert_file
from restore_gt import GT, LP, restore
from review import MEASURED, reviewed_design

RESULT = Path(__file__).resolve().parent/"result"
REF = MEASURED/"results"


def fixture(kind,data):
    """Regression fixture only. The application always waits for user approval."""
    if kind=="GT":
        return np.ones(len(data["raw_dose"]),bool),("logsoftplus","inverse")
    return data["valid_mask"],("poly5",)


def rebuild(work):
    restore()
    gt,lp = calibrate_pair(reviewed_design(),GT,LP,work,choose=fixture)
    np.testing.assert_array_equal(lp["valid_mask"],[False]+[True]*8)
    np.testing.assert_allclose(gt["dep_max"],3.033785828,atol=1e-6)
    return gt,lp


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        gt,lp = rebuild(work)
        convert_file(work/"GT.mat", REF/"phase.npy", work/"GT_LP.bmp", lp_file=work/"LP.mat")
        for file in work.iterdir():
            copyfile(file, RESULT/file.name)
    compare(RESULT)
    print(f"GT {gt['dep_max']:.4f} μm，LP 采用 {len(lp['mod'])}/9 段，已更新解析模型、点表和复核图。")
