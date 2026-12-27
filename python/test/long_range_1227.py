"""2000² design on a 1 um grid, 2x2 identical half-micron exposure pixels."""
from pathlib import Path
import csv
import sys
import time

import numpy as np
from PIL import Image
from scipy import fft

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from optics import Process, kernel, propagate
from simulation_ui import planes_for

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT/"examples/1227"
GT, LP = [DATA/"calibration"/n for n in ("GT.mat","LP.mat")]
CASES = {"single": ("30", [1,2,3]), "dual": ("30 50", [1,4,2,5,3,6])}


def setup(name):
    distances, order = CASES[name]
    files = sorted((DATA/"targets").glob("*.png"))
    return planes_for("650 520 450", distances, None, product=True), [files[i-1] for i in order]


def projected_process(n):
    """Exact linear repeat -> 0.5 um LP -> block mean; GT follows on design grid."""
    p = Process(GT, LP, (n,n), .5)
    from converter import load_lp
    lp = load_lp(LP)
    if lp.f_max > .5:
        raise ValueError("Aliased LP response requires additional bands")
    _, response, band = lp._prepare(np.zeros(p.shape,np.float32),1.)
    response[~band] = 0
    # Each of the two replicas has weight cos²(pi*f/2) in the base band.
    # At a Nyquist bin the -0.5 and +0.5 contributions coincide.
    def weight(f):
        return np.where(abs(f)==.5,1.,np.cos(np.pi*f/2)**2)
    p.response = (response*weight(fft.fftfreq(n))[:,None]*weight(fft.rfftfreq(n))).astype(np.float32)
    p.pitch = 1.
    return p


def train(name,folder):
    folder.mkdir(parents=True,exist_ok=False)
    n = 2000
    proc = projected_process(n)
    planes, paths = setup(name)
    targets = []
    for path in paths:
        with Image.open(path) as im:
            t = np.array(im.convert("L").resize((n,n),Image.Resampling.LANCZOS),np.float32)
        targets.append(t*(.5/t.mean()))
    kernels = [kernel(proc.shape,1.,p) for p in planes]
    rng = np.random.default_rng(1227)
    dose = rng.normal(123,20,(n,n)).round().clip(0,255).astype(np.float32)
    m,v = np.zeros_like(dose),np.zeros_like(dose)
    a,k,h,d,b = proc.gt.forward_coeff.astype(np.float32)
    assert proc.gt.forward_kind=="logsoftplus" and tuple(proc.gt.dose_limits)==(0,255)
    steps = 1000
    start = time.monotonic()
    best_loss = np.inf
    order = []
    with (folder/"training.csv").open("w",newline="") as f:
        log = csv.writer(f, lineterminator="\n")
        log.writerow(["step","plane","plane_mse","all_plane_mse","learning_rate"])
        for step in range(steps+1):
            if not order:
                order = list(rng.permutation(len(planes)))
            i = order.pop()
            x = proc.filter(dose)
            t = k*(x.clip(0,255)-h)
            exp = np.exp(t)
            den = 1+b*np.log1p(exp)
            depth = (a*np.log(den)+d).clip(min=0)
            height = np.float32(proc.gt.max_depth_um)-depth
            grad = None
            scores = []
            check = step%50==0
            for j in (range(len(planes)) if check else [i]):
                scale = np.float32(planes[j].scale)
                phase = height*scale
                field = np.empty(proc.shape,np.complex64)
                np.cos(phase,out=field.real)
                np.sin(phase,out=field.imag)
                out = propagate(field,kernels[j])
                error = out.real**2 + out.imag**2 - targets[j]
                score = float(np.mean(error**2,dtype=np.float64))
                scores.append(score)
                if j==i:
                    sampled = score
                    if step<steps:
                        back = propagate(out*error,kernels[j],True)
                        slope = (a*k*b)*exp/((1+exp)*den)
                        slope[(x<0)|(x>255)|(depth<=0)] = 0
                        # Use sum rather than mean for the derivative to avoid tiny Adam eps.
                        grad = proc.filter((-4*scale)*(field.real*back.imag-field.imag*back.real)*slope)
            mean = float(np.mean(scores))
            if not np.isfinite(mean):
                raise ValueError("Non-finite loss")
            if check and mean<best_loss:
                best_loss,best_step,best = mean,step,dose.copy()
                np.save(folder/"best.npy",best)
            rate = float(.08+1.92*(1+np.cos(np.pi*step/steps))/2)
            log.writerow([step,i+1,sampled,mean if check else "",rate if step<steps else ""])
            if step%10==0:
                f.flush()
                print(name,step,round(time.monotonic()-start,2),mean if check else "-",best_step,best_loss,flush=True)
            if step==steps:
                break
            m *= .9
            m += .1*grad
            v *= .999
            v += .001*grad**2
            alpha = np.float32(rate*np.sqrt(1-.999**(step+1))/(1-.9**(step+1)))
            dose -= alpha*m/(np.sqrt(v)+1e-8)
            np.clip(dose,0,255,out=dose)
    pixels = best.round().astype(np.uint8)
    Image.fromarray(pixels).save(folder/"design_1um.bmp")
    Image.fromarray(pixels.repeat(2,0).repeat(2,1)).save(folder/"dose_0p5um.bmp")


if __name__=="__main__":
    train(sys.argv[1], Path(sys.argv[2]))
