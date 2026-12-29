"""Reproduce two plane-wave DOE designs, then re-open each BMP and audit every plane."""
from pathlib import Path
import argparse
import csv
import json
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from optics import Process, kernel, propagate
from simulation_ui import planes_for, simulate

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT/"examples/1227"
GT, LP = [DATA/"calibration"/name for name in ("GT.mat", "LP.mat")]
CASES = [("single", "1.5", [1, 2, 3]), ("dual", "1.5 3", [1, 4, 2, 5, 3, 6])]


def gray(path):
    with Image.open(path) as im:
        if im.mode != "L" or im.size != (512, 512):
            raise ValueError(f"Unexpected raster {path}")
        return np.array(im)


def audit(folder, planes, paths):
    report = json.loads((folder/"simulation.json").read_text(encoding="utf-8"))
    process = Process(GT, LP, (512, 512), .5)
    initial = process.height(gray(DATA/"initial.bmp"))
    height = process.height(gray(folder/"optimized.bmp"))
    np.testing.assert_allclose(height, np.load(folder/"height_um.npy"), atol=1e-9)
    targets = [gray(p).astype(float) for p in paths]
    targets = [t*(.5/t.mean()) for t in targets]
    rows = []
    for i,(p,target) in enumerate(zip(planes,targets), 1):
        entry = report["planes"][i-1]
        if (entry["nm"],entry["mm"],entry["target"],entry["source_mm"]) != (p.nm,p.mm,paths[i-1].name,None):
            raise ValueError("Plane or target order mismatch")
        H = kernel(height.shape, .5, p)
        before, after = (abs(propagate(np.exp(1j*h*p.scale), H))**2 for h in (initial,height))
        np.testing.assert_allclose(after, np.load(folder/f"{i:02d}_intensity.npy"), atol=1e-8)
        np.testing.assert_allclose(height*p.scale, np.load(folder/f"{i:02d}_phase_rad.npy"), atol=1e-8)
        start = np.mean((before-target)**2)
        mse = np.mean((after-target)**2)
        np.testing.assert_allclose(mse, entry["mse"], atol=1e-9)
        corr = [np.corrcoef(after.ravel(), t.ravel())[0,1] for t in targets]
        rows.append([i,paths[i-1].name,p.nm,p.mm,start,mse,corr[i-1],
                     max(corr[:i-1]+corr[i:]),entry["energy"],entry["total"]])
    opt = report["optimization"]
    np.testing.assert_allclose(np.mean([r[4] for r in rows]),opt["loss_history"][0],rtol=1e-6)
    np.testing.assert_allclose(np.mean([r[5] for r in rows]),opt["verified_mse"],atol=1e-9)
    print(folder.name, "float", opt["final_loss"], "BMP", opt["verified_mse"])
    return rows


def run(output, check=False):
    files = sorted((DATA/"targets").glob("*.png"))
    for name, distances, ids in CASES:
        planes = planes_for("650 520 450", distances, None, product=True)
        paths = [files[i-1] for i in ids]
        folder = output/name
        if not check:
            simulate(DATA/"initial.bmp", GT, LP, folder, planes, pitch=.5,
                     targets=paths, steps=400, rate=4., interval=5)
        rows = audit(folder, planes, paths)
        if check:
            for row in rows:
                print(row[:8])
        else:
            save_metrics(folder, rows)


def save_metrics(folder, rows):
    with (folder/"metrics.csv").open("w",newline="",encoding="utf-8-sig") as fp:
        writer = csv.writer(fp)
        writer.writerow(["plane","target","nm","mm","initial_mse","bmp_mse","pearson",
                         "max_other_pearson","target_energy","window_energy"])
        writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--check", action="store_true", help="Verify existing BMPs without training")
    args = parser.parse_args()
    run(args.output or (DATA if args.check else ROOT/"outputs/surnames_1227"), args.check)
