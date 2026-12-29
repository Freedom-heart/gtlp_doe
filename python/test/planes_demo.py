"""Reproduce wavelength-only, distance-only, paired and crossed 0920 designs."""
import csv
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simulation_ui import planes_for, simulate

DATA = Path(__file__).with_name("result")
CASES = [
    ("waves", "650 520 450", "1", False, [1, 3, 5]),
    ("distances", "650", "1 2", False, [1, 2]),
    ("paired", "650 520", "1 2", False, [1, 4]),
    ("crossed", "650 520 450", "1 2", True, [1, 2, 3, 4, 5, 6]),
]


def run(output):
    output.mkdir(parents=True, exist_ok=False)
    files = sorted((DATA / "point").glob("*.png"))
    with (output / "planes.csv").open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.writer(fp, lineterminator="\n")
        writer.writerow(["case", "nm_mm", "step", "initial_mse", "float_mse", "bmp_mse", "delta"])
        for name, waves, distances, cross, ids in CASES:
            planes = planes_for(waves, distances, None, "100", cross)
            targets = [files[i-1] for i in ids]
            folder, _, summary = simulate(
                DATA/"GT_LP.bmp", DATA/"GT.mat", DATA/"LP.mat", output/name,
                planes, .5, targets=targets, steps=30, rate=1.)
            meta = json.loads((folder/"simulation.json").read_text(encoding="utf-8"))
            opt = meta["optimization"]
            labels = " ".join(f"{p.nm:g}/{p.mm:g}" for p in planes)
            writer.writerow([name, labels, opt["export_step"], opt["loss_history"][0],
                             opt["final_loss"], opt["verified_mse"], opt["quantization_delta"]])
            print(name, summary, flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]) if len(sys.argv)>1 else DATA.parents[2]/"outputs/planes")
