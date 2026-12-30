"""Fixed-wavelength, plane-wave RGB replay using the original complex64 RSC path."""
import math
import numpy as np
import torch as t
from torch.nn import functional as F
from optics import method
from torch_process import DirectWrite
from losses import sample_phase
from pyramid import stages,resize,smooth,transition,regularize


def unit(x):
    return t.polar(t.ones_like(x),x)


def field(x,H,reverse=False):
    m=x.shape[-1]//2
    y=t.fft.fft2(F.pad(x,(m,m,m,m)))
    y.mul_(H.conj() if reverse else H)
    return t.fft.ifft2(y)[m:-m,m:-m]


def kernels(n,pitch,planes,device):
    # Match the batch's linspace endpoints, piston removal and cast order exactly.
    v=t.linspace(-n*pitch,n*pitch-pitch/(2*n),2*n,device=device,dtype=t.float64).square().roll(n)
    r2=v.view(-1,1)+v
    z=planes[0].mm*1000.
    r=(r2+z*z).sqrt()
    path=(r2/(r+z)).float()
    amp=(z/(2*math.pi)/(r*r)).float()
    inv=r.reciprocal().float()
    result=[]
    for p in planes:
        k=2*math.pi*1000/p.nm
        h=t.polar(amp,k*path)
        h.mul_(t.complex(inv,t.full_like(inv,-k)))
        H=t.fft.fft2(h)
        H.div_(H[0,0].abs())
        result.append(H)
    return result


def initialize(planes,targets,Hs,pitch,lut,check,passes=17):
    n=targets[0].shape[0]
    device=targets[0].device
    v=(t.arange(n,device=device,dtype=t.float32)-(n-1)*.5)*pitch
    x,y=v[None,:],v[:,None]
    phases=[]
    for j,(p,T,H) in enumerate(zip(planes,targets,Hs)):
        amp=T.sqrt()
        seed=(math.pi/(p.nm*.001*(p.mm*1000)))*((.35+j*.16)*x*x+(.73-j*.11)*y*y+.17*x*y)
        u=amp*unit(seed)
        for k in range(passes):
            check()
            q=field(u,H,True).angle()
            if k+1<passes:
                u=amp*unit(field(unit(q),H).angle())
        phases.append(unit(q))
    # Each candidate is mapped to nominal gray by the desktop GT inverse.
    best=t.full((n,n),-10.,device=device)
    gray=t.zeros_like(best)
    for i,a in enumerate(t.linspace(0,2*math.pi,81,device=device)):
        check()
        score=sum((u*unit(-a*p.scale/planes[0].scale)).real for u,p in zip(phases,planes))
        gray=t.where(score>best,float(lut[i]),gray)
        best=t.maximum(best,score)
    return gray


def solve_rgb(folder,job,planes,device,report,cancel):
    def check():
        if cancel and cancel():
            raise InterruptedError("cancelled")
    steps,pitch=job["steps"],job["pitch"]
    targets=[t.as_tensor(np.load(folder/f"t{i}.npy"),device=device,dtype=t.float32) for i in range(3)]
    shape=tuple(targets[0].shape)
    n=shape[0]
    if (device.type!="cuda" or shape!=(n,n) or n%2 or len(planes)!=3 or
            any(p.source_mm or p.fwhm or p.mm!=planes[0].mm or p.mm<=0 or
                method(shape,pitch,p)!="RSC" for p in planes)):
        raise ValueError("RGB replay requires CUDA and a square even RSC grid at one positive distance")
    Hs=kernels(n,pitch,planes,device)
    bounds=job["window"] or (0,255)
    if "rgb_lut" in job:
        initial=initialize(planes,targets,Hs,pitch,job["rgb_lut"],check,
                           job.get("criterion",{}).get("gs_passes",17))
    else:
        initial=t.as_tensor(np.load(folder/"start.npy"),device=device,dtype=t.float32)
    x=t.nn.Parameter(initial.clamp_(*bounds))
    model=DirectWrite.from_response(shape,pitch,job["gt"],np.load(folder/"response.npy")).to(device,dtype=t.float32)
    opt=t.optim.Adam([x],lr=1.,eps=1e-12)
    interval=job["preview_every"]
    from losses import Loss,batches
    cfg=Loss(**job.get("criterion",{}))
    plan=stages(shape,steps,cfg.multiscale)
    for i,ids in enumerate(batches(len(planes),cfg,steps)):
        if i in plan:
            size=plan[i]
            if tuple(x.shape)!=size:
                x=transition(x,size,opt)
            current=[smooth(a,size) for a in targets]
        check()
        opt.zero_grad(set_to_none=True)
        opt.param_groups[0]["lr"]=.055+1.445*(1+math.cos(math.pi*i/steps))/2
        with t.set_grad_enabled(i<steps):
            height=model(resize(x,shape))
            leaf=height.detach().requires_grad_(i<steps)
            scores=[]
            for j in ids:
                p,T,H=planes[j],current[j],Hs[j]
                out=field(unit(leaf*p.scale)*1.,H)
                intensity=out.real.square()+out.imag.square()
                loss=(intensity-T).square().mean()
                if i<steps:
                    (loss/len(ids)).backward()
                scores.append(loss.detach())
            if i<steps:
                height.backward(leaf.grad)
        value=sum(t.stack(scores).tolist())/len(ids)
        if cfg.smooth_weight:
            value+=regularize(x,shape,bounds,cfg.smooth_weight,i<steps).item()
        if not math.isfinite(value):
            raise ValueError("non-finite RGB loss")
        if report:
            capture=interval and (i%interval==0 or i==steps)
            report(i,value,sample_phase(height,planes[0].scale) if capture else None)
        if i<steps:
            opt.step()
            with t.no_grad():
                x.clamp_(*bounds)
    return x.detach().cpu().numpy().astype("<f4",copy=False)
