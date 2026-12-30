"""Exact CUDA replay of the 630 nm, 30–60 mm rotating two-spot experiment."""
import math
import numpy as np
import torch as t
from pyramid import stages,resize,smooth,transition,regularize
from losses import Loss,batches,sample_phase
from rgb_solver import kernels,field,unit,DirectWrite


def solve_helix(folder,job,planes,device,report,cancel):
    criterion=Loss(**job["criterion"])
    steps=job["steps"]
    if device.type!="cuda" or len(planes)!=81:
        raise ValueError("DH replay needs CUDA and 81 point sources")
    p=planes[0]
    n=2000
    model=DirectWrite.from_response((n,n),1,job["gt"],np.load(folder/"response.npy")).to(device,dtype=t.float32)
    initial=(t.full((n,n),job["start_gray"],device=device,dtype=t.float32) if "start_gray" in job
             else t.as_tensor(np.load(folder/"start.npy"),device=device,dtype=t.float32))
    x=t.nn.Parameter(initial.clamp_(*job["window"]))
    opt=t.optim.Adam([x],lr=1.5,eps=1e-12)
    H=kernels(n,1,[p],device)[0]
    r=t.linspace(-1000,1000,n,device=device,dtype=t.float64)**2
    r=r[:,None]+r
    v=t.arange(-140,140,device=device)+.5
    Y,X=t.meshgrid(-v,v,indexing="ij")
    targets,sources=[],[]
    def check():
        if cancel and cancel():
            raise InterruptedError("cancelled")
    for u in np.linspace(0,1,81):
        check()
        a=math.radians(150*u-75)
        targets.append(sum(t.exp(-((X-s*75*math.cos(a))**2+(Y-s*75*math.sin(a))**2)/162) for s in (-1,1)))
        z=60000/(2-u)
        sources.append(unit((2*math.pi/.63*r/(t.sqrt(r+z*z)+z)).float()))
    interval=job["preview_every"]
    plan=stages((n,n),steps,criterion.multiscale)
    for i,ids in enumerate(batches(len(planes),criterion,steps)):
        if i in plan:
            size=plan[i]
            if tuple(x.shape)!=size:
                x=transition(x,size,opt)
            side=280*size[0]//n
            current=[smooth(a,(side,side)) for a in targets]
        check()
        opt.zero_grad(set_to_none=True)
        opt.param_groups[0]["lr"]=.055+1.445*(1+math.cos(math.pi*i/steps))/2
        with t.set_grad_enabled(i<steps):
            h=model(resize(x,(n,n)))
            leaf=h.detach().requires_grad_(i<steps)
            losses=[]
            for j in ids:
                check()
                f=field(unit(leaf*p.scale)*sources[j],H)
                I=f.real.square()+f.imag.square()
                T=current[j]
                q=(I[860:1140,860:1140]*T).sum()
                loss=1-q/((I.square().sum()*T.square().sum()).sqrt()+1e-6)-.15*t.log(q/4e6+1e-9)
                if i<steps:
                    (loss/len(ids)).backward()
                losses.append(loss.detach())
            if i<steps:
                h.backward(leaf.grad)
        value=t.stack(losses).mean().item()
        if criterion.smooth_weight:
            value+=regularize(x,(n,n),job["window"],criterion.smooth_weight,i<steps).item()
        if not math.isfinite(value):
            raise ValueError("non-finite PSF loss")
        if report:
            capture=interval and (i%interval==0 or i==steps)
            report(i,value,sample_phase(h,p.scale) if capture else None)
        if i<steps:
            opt.step()
            with t.no_grad():
                x.clamp_(*job["window"])
    return x.detach().cpu().numpy().astype("<f4",copy=False)
