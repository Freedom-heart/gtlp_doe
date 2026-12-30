"""Headless solver shipped to a temporary SSH session. No GUI or credentials."""
import json
import sys
import select
from pathlib import Path
import numpy as np
import torch
from pyramid import stages,resize,smooth,transition,regularize
from optics import Plane, Ideal, sampled_planes
from losses import Loss,sample_phase
from torch_process import DirectWrite, Observation


def solve(folder,device,report=None,cancel=None):
    job = json.loads((folder/"job.json").read_text(encoding="utf8"))
    planes = [Plane(**item) for item in job["planes"]]
    if job.get("criterion",{}).get("helix"):
        from helix import solve_helix
        return solve_helix(folder,job,planes,device,report,cancel)
    if "rgb_lut" in job or job.get("criterion",{}).get("rgb_profile"):
        from rgb_solver import solve_rgb
        return solve_rgb(folder,job,planes,device,report,cancel)
    criterion = Loss(**job.get("criterion",{}))
    window=job.get('window')
    interval = job.get("preview_every",0)
    scale = Plane(650,0,planes[0].index).scale
    pitch,steps = job["pitch"],job["steps"]
    gray = torch.nn.Parameter(torch.from_numpy(np.load(folder/"start.npy")).to(device,torch.float32))
    if window is not None:
        with torch.no_grad():
            gray.clamp_(*window)
    shape = tuple(gray.shape)
    ideal = "gt" not in job
    if ideal:
        process = Ideal(shape,pitch,planes[0].index)
        height_of = process.height
    else:
        process = DirectWrite.from_response(shape,pitch,job["gt"],np.load(folder/"response.npy"))
        height_of = process.to(device)
    # Cache kernels on host for long lists, keeping one optical graph at a time.
    cache = device
    if device.type=="cuda" and gray.numel()*len(planes)*44 > torch.cuda.mem_get_info(device)[0]*.45:
        cache = torch.device("cpu")
    jitter = any(p.fwhm for p in planes)
    rng = np.random.default_rng(1227)
    # A sampled job may have hundreds of distinct propagation kernels.
    # When offloading, create only selected views and read targets on demand.
    stream = cache.type=="cpu" and 0<criterion.batch<len(planes)
    views = []
    for i,p in enumerate(planes):
        if cancel and cancel():
            raise InterruptedError("cancelled")
        if stream:
            views.append((None,None,None))
            continue
        view = None if p.fwhm else Observation(process,p)
        if view is not None:
            view.source = view.source.to(dtype=torch.complex64,device=cache)
            view.H = view.H.to(dtype=torch.complex64,device=cache)
        target = torch.from_numpy(np.load(folder/f"t{i}.npy")).to(cache,torch.float32)
        mask = None
        if "energy" in criterion.names:
            mask = torch.from_numpy(np.load(folder/f"mask{i}.npy")).to(cache)
        views.append((view,target,mask))
    adam = torch.optim.Adam([gray],lr=job["rate"],eps=1e-8 if ideal else 1e-12)
    def evaluate(x,ids,backward,capture=False):
        with torch.set_grad_enabled(backward):
            height = height_of(resize(x,shape))
            leaf = height.detach().requires_grad_(backward)
            score = x.new_zeros(())
            active = sampled_planes(planes,rng) if jitter else planes
            for j in ids:
                p = active[j]
                view,target,mask = views[j]
                if cancel and cancel():
                    raise InterruptedError("cancelled")
                if stream:
                    target = torch.from_numpy(np.load(folder/f"t{j}.npy"))
                    if "energy" in criterion.names:
                        mask = torch.from_numpy(np.load(folder/f"mask{j}.npy"))
                if stream and level!=shape:
                    target=smooth(target,level)
                    mask=None
                if view is None:
                    view = Observation(process,p)
                    view.H = view.H.to(torch.complex64)
                    view.source = view.source.to(torch.complex64)
                view.to(device)
                loss = criterion.tensor(view(leaf),target.to(device),
                                        mask.to(device) if mask is not None else None)/len(ids)
                if backward:
                    loss.backward()
                score += loss.detach()
                if not stream:
                    view.to(cache)
            if backward:
                height.backward(leaf.grad)
            if criterion.smooth_weight:
                score+=regularize(x,shape,window,criterion.smooth_weight,backward)
        return score.item(),sample_phase(height,scale) if capture else None
    from losses import batches
    plan=stages(shape,steps,criterion.multiscale)
    original=views
    for i,ids in enumerate(batches(len(planes),criterion,steps)):
        if i in plan:
            level=plan[i]
            if level!=tuple(gray.shape):
                gray=transition(gray,level,adam)
            views=original if level==shape or stream else [
                (view,smooth(target,level),None) for view,target,_ in original]
        adam.zero_grad(set_to_none=True)
        capture = interval and (i%interval==0 or i==steps)
        score,frame = evaluate(gray,ids,i<steps,capture)
        if not np.isfinite(score):
            raise ValueError("non-finite loss")
        if report:
            report(i,score,frame)
        if i==steps:
            break
        adam.step()
        with torch.no_grad():
            if ideal:
                gray.remainder_(2*np.pi)
            else:
                gray.clamp_(*(window or (0,255)))
    return gray.detach().cpu().numpy().astype("<f4",copy=False)


if __name__=="__main__":
    def stopped():
        return bool(select.select([sys.stdin],[],[],0)[0])
    def progress(i,value,frame):
        shape = frame.shape if frame is not None else (0,0)
        print("STEP",i,value,*shape,flush=True)
        if frame is not None:
            sys.stdout.buffer.write(frame.tobytes())
            sys.stdout.buffer.flush()
    result = solve(Path.cwd(),torch.device(sys.argv[1]),progress,stopped)
    print("RESULT",result.nbytes,flush=True)
    sys.stdout.buffer.write(result.tobytes())
