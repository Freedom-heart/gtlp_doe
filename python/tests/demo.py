"""Create a reproducible simulated instrument export. No measured data."""
import sys
from pathlib import Path
import argparse

import numpy as np


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from patterns import Pattern


def simulate(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    rng = np.random.default_rng(37)
    x = np.arange(0, 37*110, .5)
    levels = np.r_[255., np.floor(np.linspace(0, 255, 35))[::-1], 255.]
    depth = np.where(abs(x%110-55) <= 25, levels[(x//110).astype(int)]/127.5, 0)
    z = rng.normal(0, .002, (24, len(x))) + .0001*x
    z[3:21] -= depth
    header = ['X resolution (Xcv) = 0.5', 'Y resolution (Ycv) = 0.5'] + ['demo']*17
    np.savetxt(folder/'gt.txt', np.column_stack([x, z.T]), fmt='%.6f',
               header='\n'.join(header), comments='', delimiter='\t')
    x = np.arange(0, 1000, .1)
    depth = np.zeros_like(x)
    start = 40.
    for period, width in zip([2, 3, 4, 5, 6, 8, 10, 16, 60], [20, 30, 36, 40, 48, 56, 60, 64, 180]):
        t = x - start
        mask = (t >= 0) & (t <= width)
        depth[mask] = 1 - .25*np.exp(-2/period)*np.cos(2*np.pi*t[mask]/period)
        start += width + 40
    # generate_LP.m also scales the separators around 127.5.
    depth[(x > 40) & (x < start-40) & (depth == 0)] = .75
    z = .0003*x - depth + rng.normal(0, .001, len(x))
    np.savetxt(folder/'lp.csv', np.column_stack([x, z]), fmt='%.6f',
               delimiter=',', header='\n'.join(['demo']*24), comments='')
    y, x = np.indices((256, 256))
    height = 1+.11*np.cos(2*np.pi*x/8)+.11*np.cos(2*np.pi*y/64)
    np.save(folder/'phase.npy', height*2*np.pi*.62/.65)


def instrument_pair(folder, design):
    """Simulate GT heights and a 1-D interpolated trace from actual quantized pixels."""
    mask = design.raster()
    row = mask[len(mask)//2].astype(float)
    pixel = design.pixel_um
    gt = row[:design.lp_start]
    header = f"X resolution (Xcv) = {pixel}\nY resolution (Ycv) = {pixel}"
    heights = np.repeat((-gt/127.5)[:,None], 8, axis=1)
    np.savetxt(folder/"gt.csv", np.column_stack((np.arange(len(gt))*pixel, heights)),
               delimiter=",", header=header, comments="")
    lp = row[design.lp_start-design.px(15):]
    pos = np.arange(len(lp))*pixel
    x = np.arange(0,pos[-1],pixel/12)
    h = -np.interp(x,pos,lp)/127.5
    np.savetxt(folder/"lp.csv",np.c_[x,h],delimiter=",")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="生成 GT、LP 和弧度相位演示数据，目录须不存在。")
    parser.add_argument("folder", nargs="?", default="demo_data")
    parser.add_argument("--config", help="从 pattern.json 对应的灰度图产生一对模拟实测 CSV")
    args = parser.parse_args()
    if args.config:
        target = Path(args.folder)
        target.mkdir(parents=True, exist_ok=False)
        instrument_pair(target, Pattern.load(args.config))
    else:
        simulate(args.folder)
