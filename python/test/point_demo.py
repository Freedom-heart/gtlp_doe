"""Three wavelengths, two observation planes, shared phase. Run from any directory."""
from pathlib import Path
import sys

import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from simulation_ui import planes_for,simulate


def demo(folder):
    folder.mkdir(exist_ok=False,parents=True)
    n = 128
    y,x = np.indices((n,n)) - (n-1)/2
    shots = planes_for("650 520 450","1 2",None,"100",True)
    paths = []
    for i,p in enumerate(shots):
        r = np.hypot(x-(i//2-1)*22,y)
        target = np.exp(-.5*((r-(14 if p.mm==1 else 29))/8)**2)
        name = folder/f"{i+1:02d}_{p.nm:g}nm_{p.mm:g}mm.png"
        Image.fromarray(np.rint(target*255).astype("uint8")).save(name)
        paths.append(name)
    result = simulate(None,None,None,folder/"design",shots,pitch=1,targets=paths,
                      ideal_size=n,steps=100,rate=.02)
    print(result[2])


if __name__=="__main__":
    demo(Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[2]/"outputs/point")
