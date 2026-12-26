"""Reproduce the fourth desktop tool with the reviewed 0920 calibration."""
from pathlib import Path
import sys
import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from simulation_ui import simulate
from optics import Plane

DATA = Path(__file__).resolve().with_name("result")


def main(folder):
    folder.mkdir(parents=True,exist_ok=False)
    source = DATA/"GT_LP.bmp", DATA/"GT.mat", DATA/"LP.mat"
    y,x = np.indices((256,256)) - 127.5
    target = np.exp(-.5*((np.hypot(x,y)-70)/21)**2)
    path = folder/"ring.png"
    Image.fromarray(np.rint(255*target).astype("uint8")).save(path)
    planes = [Plane(650,1)]
    print(simulate(*source,folder/"forward",planes,.5)[2])
    print(simulate(*source,folder/"optimized",planes,.5,targets=[path],steps=30)[2])


if __name__=="__main__":
    main(Path(sys.argv[1]) if len(sys.argv)>1 else DATA.parents[2]/"outputs/optics")
