"""Recheck saved exposure pixels on the full grid. Supply a fresh result directory."""
import sys
from pathlib import Path
import numpy as np
from long_range_1227 import DATA, GT, LP, CASES, setup
from simulation_ui import read_dose, simulate


def replay(case, out):
    src = DATA/"2mm"/case
    bmp = src/"dose_0p5um.bmp"
    design = read_dose(src/"design_1um.bmp")
    if design.shape != (2000,2000) or not np.array_equal(
            read_dose(bmp), design.repeat(2,0).repeat(2,1)):
        raise ValueError("曝光图与设计图的 2×2 复制不一致")
    planes, targets = setup(case)
    return simulate(bmp, GT, LP, out, planes, pitch=.5, length=2, targets=targets,
                    verify=True, arrays=False, progress=print)


if __name__ == "__main__":
    for case in CASES:
        print(replay(case, Path(sys.argv[1])/case)[2])
