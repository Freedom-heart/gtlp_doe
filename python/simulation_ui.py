"""Exposure simulation and optional multi-plane inverse design."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import hashlib
import csv
import itertools
from dataclasses import asdict
import re
import threading
import tkinter as tk
from tkinter import filedialog,ttk,messagebox
import numpy as np
from PIL import Image,ImageTk,ImageOps
from optics import (Plane,Ideal,Process,method,optimize,spectrum,spectral_intensity,
                    sampled_planes,exposure_factor,height_window)
from ssh_ui import RemotePanel
from losses import Loss,PRESETS,PSF,batches
from dataclasses import replace

DH = "旋转双光斑 · 30–60 mm"
GEOMETRIES = {
    "PSF 多物距 · 固定 d₂": ("30 40 60","30",False),
    "PSF 多像距 · 固定 d₁": ("40","20 30 40",False),
    "PSF 物像距 · 逐项配对": ("30 40 60","20 30 40",False),
    "PSF 物像距 · 全部组合": ("30 40 60","20 30 40",True),
    "平面波 · 多工作距离": (None,"30 50 70",False),
}


def helix_distances():
    return [60/(2-u) for u in np.linspace(0,1,81)]


def helix_target(n,pitch,i):
    v=(np.arange(n)-(n-1)/2)*pitch
    x,y=v[None,:],-v[:,None]
    a=np.deg2rad(150*i/80-75)
    return sum(np.exp(-((x-s*75*np.cos(a))**2+(y-s*75*np.sin(a))**2)/162)
               for s in (-1,1))


def normalize_target(target,criterion):
    return target/target.max() if criterion.mode==PSF else target*(criterion.target_mean/target.mean())

from live_ui import Monitor
from widgets import BG,CARD,NAV,font,EDGE,Page,card,row,label,field,file_row,number,MUTED,TEAL


def planes_for(waves,distances,index,sources=None,product=False,fwhm=0.):
    def parse(s):
        return [float(v) for v in re.split(r"[,，;；\s]+",s.strip())]
    try:
        w,z = parse(waves),parse(distances)
        d = [None] if sources is None else parse(sources)
    except ValueError:
        raise ValueError("波长和距离请填数值，多个值用空格隔开。")
    if product:
        return [Plane(a,b,index,c,fwhm) for a,c,b in itertools.product(w,d,z)]
    count = max(map(len,(w,d,z)))
    if any(len(v) not in (1,count) for v in (w,d,z)):
        raise ValueError("配对模式下各栏数量应相同，单值可共用。需要交叉组合时请选择全部组合。")
    return [Plane(w[i%len(w)],z[i%len(z)],index,d[i%len(d)],fwhm) for i in range(count)]


def describe(p):
    source = "平面波" if p.source_mm is None else f"d₁ {p.source_mm:g} mm"
    band = f" ± {p.fwhm/2:g}" if p.fwhm else ""
    return f"{p.nm:g}{band} nm · {source} · d₂ {p.mm:g} mm"


def save_map(folder,name,data,colors,arrays=True):
    if not np.isfinite(data).all():
        raise ValueError("模拟结果无效，请检查参数。")
    if arrays:
        np.save(folder/(name+".npy"),data)
    a,b = data.min(),data.max()
    im = Image.fromarray(((data-a)*(255/max(float(b-a),1e-12))).astype(np.uint8))
    if not arrays:
        im.thumbnail((1024,1024),Image.Resampling.LANCZOS)
    ImageOps.colorize(im,*colors).save(folder/(name+".png"))


def read_dose(path):
    """Never rescale, recolor or silently quantize the user's exposure."""
    if Path(path).suffix.lower()==".npy":
        dose = np.load(path,allow_pickle=False)
        if dose.ndim!=2 or dose.dtype!=np.uint8 or min(dose.shape)<2:
            raise ValueError("剂量 NPY 需要二维 uint8 灰度数组。")
        return dose
    with Image.open(path) as im:
        if im.format!="BMP" or im.mode!="L" or min(im.size)<2:
            raise ValueError("请选择 8 位灰度曝光 BMP，不能使用彩色预览图。")
        return np.array(im)


def block_match(dose):
    """Fraction of aligned 2x2 blocks with four identical values."""
    if any(n%2 for n in dose.shape):
        return None
    a = dose[::2,::2]
    return float(np.mean((a==dose[::2,1::2]) & (a==dose[1::2,::2]) & (a==dose[1::2,1::2])))


def read_target(path,size):
    if Path(path).suffix.lower()==".npy":
        a = np.load(path,allow_pickle=False)
        if (a.ndim!=2 or a.dtype.kind not in "fiu" or not a.size or
                not np.isfinite(a).all() or a.min()<0 or a.max()==0):
            raise ValueError("目标 NPY 应为二维、非负、有限且非全黑的光强。")
        a = a.astype(float)
        if a.shape==size[::-1]:
            return a
        image = Image.fromarray((a/a.max()).astype(np.float32))
        return np.maximum(np.asarray(image.resize(size,Image.Resampling.LANCZOS)),0.)
    with Image.open(path) as im:
        return np.asarray(im.convert("L").resize(size,Image.Resampling.LANCZOS))


def rgb_target(paths,channel,size,peak):
    """Target intensities share a scale. Transparency has zero optical power."""
    if len(paths) not in (1,3) or not np.isfinite(peak) or peak<=0:
        raise ValueError("RGB 需要一张彩色图或三张灰度图，强度上限必须为正。")
    with Image.open(paths[0 if len(paths)==1 else channel]) as raw:
        rgba=raw.convert("RGBA")
        image=Image.new("RGB",raw.size)
        image.paste(rgba,mask=rgba.getchannel("A"))
        plane=image.getchannel(channel) if len(paths)==1 else image.convert("L")
        return np.asarray(plane.resize(size,Image.Resampling.LANCZOS),np.float32)*(peak/255)


def linewidth_controls(owner,box):
    owner.jitter = tk.BooleanVar(value=False)
    owner.fwhm = tk.StringVar(value="20")
    line = row(box)
    ttk.Checkbutton(line,text="波长扰动",variable=owner.jitter).pack(side="left",padx=(0,10))
    entry = field(line,"FWHM (nm)",owner.fwhm,6)
    label(line,"范围 ±FWHM/2，输出平均光强和中心波长相位",12,MUTED).pack(side="left")
    def update(*_):
        entry.configure(state="normal" if owner.jitter.get() else "disabled")
    owner.jitter.trace_add("write",update)
    update()


def linewidth(owner):
    if not owner.jitter.get():
        return 0.
    width = number(owner.fwhm,"FWHM")
    if not np.isfinite(width) or width<=0:
        raise ValueError("请填写正数 FWHM，单位 nm。")
    return width


def verify_metrics(intensity,path,mean):
    rows,cols = intensity.shape
    target = read_target(path,(cols,rows))
    if not target.any():
        raise ValueError("目标图不能全黑。")
    # Accumulate in strips to avoid keeping multiple full floating target arrays.
    scale = mean/target.mean()
    avg = intensity.mean(dtype=float)
    err = norm = xx = yy = xy = bright = 0.
    for first in range(0,rows,128):
        sl = slice(first,first+128)
        t = target[sl]*scale
        y = intensity[sl].astype(float)
        err += np.sum((y-t)**2)
        norm += np.sum(t*t)
        xx += np.sum((t-mean)**2)
        yy += np.sum((y-avg)**2)
        xy += np.sum((t-mean)*(y-avg))
        bright += y[t>mean].sum()
    pearson = float(xy/np.sqrt(xx*yy)) if xx>1e-20 and yy>1e-20 else None
    return dict(target=Path(path).name,mse=float(err/target.size),rrmsd=float(np.sqrt(err/norm)),
                pearson=pearson,energy=float(bright/target.size),total=float(avg))


def design_side(size,pitch,length):
    if size is None:
        if pitch is None or length is None or not np.isfinite([pitch,length]).all() or pitch<=0:
            raise ValueError("不提供初始 BMP 时，请填写设计 N，或同时填写设计 pitch 和 L。")
        size=length*1000/pitch
    if not np.isfinite(size) or not 2<=size<=16000 or not np.isclose(size,round(size),rtol=1e-9):
        raise ValueError("设计 N 应为 2～16000 的整数，请核对 L 和设计 pitch。")
    return round(size)


def initial_dose(proc,planes,images,bounds,cancel):
    """Deterministic chirped back-projection, using only the design grid."""
    from optics import kernel,propagate,phasor,illumination
    field=np.zeros(proc.shape,np.complex64)
    y,x=[(np.arange(n)-(n-1)/2)*proc.pitch for n in proc.shape]
    y=y[:,None]
    for i,(p,target) in enumerate(zip(planes,images)):
        if cancel and cancel.is_set():
            raise InterruptedError("已停止初始化。")
        chirp=np.pi*((.35+.16*(i%5))*x*x+(.73-.11*(i%5))*y*y+.17*x*y)/(p.nm*max(abs(p.mm),.001))
        back=propagate(np.sqrt(target)*phasor(chirp),kernel(proc.shape,proc.pitch,p),True)
        field+=phasor(np.angle(back*np.conj(illumination(proc.shape,proc.pitch,p))))
    lo,hi=height_window(proc,bounds) or (0,255)
    levels=np.arange(lo,hi+1,dtype=float)
    heights=proc.gt.max_depth_um-proc.gt.dose_to_depth(levels)
    order=np.argsort(heights)
    h=heights[order]
    span=min(2*np.pi/planes[0].scale,h[-1]-h[0])
    base=np.clip(1.,h[0],h[-1]-span)
    desired=base+np.remainder(np.angle(field),2*np.pi)*(span/(2*np.pi))
    return np.interp(desired,h,levels[order])


def simulate(bmp,gt,lp,folder,planes,pitch=None,length=None,targets=(),steps=0,rate=1.,cancel=None,
             ideal_size=None,login=None,progress=None,criterion=Loss(),monitor=None,interval=5,
             *,verify=False,repeat=1,arrays=True,height_bounds=None,design_size=None,exposure_pitch=None,
             rgb_peak=None):
    jitter = any(p.fwhm for p in planes)
    ideal = ideal_size is not None
    direct=bool(steps and not ideal)
    rgb=rgb_peak is not None
    dh=steps and criterion.helix
    if dh:
        expected=[Plane(630.,30.,None,d) for d in helix_distances()]
        if (not direct or rgb or bmp or targets or not login or not login.device.startswith("cuda")
                or planes!=expected or rate!=1.5 or height_bounds!=(.5,2.5)):
            raise ValueError("请重新选择旋转双光斑预设，使用 SSH CUDA，初始 BMP 和目标列表均留空。")
    if rgb:
        if not np.isfinite(rgb_peak) or rgb_peak<=0:
            raise ValueError("请设置正的 RGB 强度上限。")
        if not direct or bmp or not login or not login.device.startswith("cuda"):
            raise ValueError("正式 RGB 模式需要直写优化、初始 BMP 留空并选择 SSH CUDA。")
        if (len(planes)!=3 or any(p.source_mm or p.fwhm or p.mm!=planes[0].mm or p.mm<=0 for p in planes)
                or [p.nm for p in planes]!=[650,520,450] or criterion.mode!="MSE" or rate!=1.5):
            raise ValueError("正式 RGB 需要 650 520 450 nm 平面波、同一正距离、无扰动、MSE 和初始学习率 1.5。")
    if not direct and (exposure_pitch is not None or design_size is not None):
        raise ValueError("仅实测直写优化使用独立设计网格和加工 pitch。")
    if verify and (steps or ideal or login):
        raise ValueError("剂量验证只做本机前向预测，不执行优化。")
    if repeat not in (1,2) or (not verify and (repeat!=1 or not arrays)):
        raise ValueError("仅剂量验证支持复制像素或精简输出。")
    if verify and targets and len(targets)!=len(planes):
        raise ValueError("请按观测面顺序每面提供一张目标，或清空全部目标。")
    if ideal:
        if not steps or not 2<=ideal_size<=16000:
            raise ValueError("理想设计需要目标图和 2～16000 的网格边长。")
        rows = cols = ideal_size
        dose = None
    elif direct and not bmp:
        rows=cols=design_side(design_size,pitch,length)
        dose=None
    else:
        if not bmp:
            raise ValueError("仅预测或验证时必须提供待测曝光 BMP。")
        dose = read_dose(bmp)
        if repeat==2:
            dose = dose.repeat(2,0).repeat(2,1)
        rows,cols = dose.shape
        if design_size is not None and (rows,cols)!=(design_size,design_size):
            raise ValueError("初始 BMP 必须与设计网格同尺寸。")
    if length is not None:
        derived = length*1000/cols
        if pitch is not None and not np.isclose(derived,pitch):
            raise ValueError("L 为横向尺寸，应等于列数 × pitch。可留空其中一项。")
        pitch = derived
    if pitch is None or not planes:
        raise ValueError("请填写 pitch 或 L，并指定观测面。")
    design_shape=(rows,cols)
    design_pitch=pitch
    factor=exposure_factor(pitch,exposure_pitch)
    if dh and (design_shape!=(2000,2000) or pitch!=1 or factor!=2):
        raise ValueError("双光斑复现要求 N=2000，设计 1 μm，加工 0.5 μm。")
    if rgb and (rows%2 or any(method(design_shape,pitch,p)!="RSC" for p in planes)):
        raise ValueError("正式 RGB 求解器需要偶数 N 且三个通道均使用 RSC。")
    if factor>1 and max(rows,cols)*factor>16000:
        raise ValueError("加工网格边长超过 16000，请检查加工 pitch。")
    proc = Ideal(design_shape,pitch,planes[0].index) if ideal else Process(gt,lp,design_shape,pitch,exposure_pitch=exposure_pitch)
    device = "Local CPU"
    root = Path(folder)
    if root.exists() and not root.is_dir():
        raise ValueError("输出位置必须是文件夹。")
    names = ["height_um.npy","height_um.png","simulation.json"]
    if rgb:
        names.append("RGB.png")
    if steps:
        names += ["loss.csv","phase_650nm.npy" if ideal else "optimized.bmp"]
    names += [f"{i:02d}_{kind}.{ext}" for i in range(1,len(planes)+1)
              for kind in ("phase_rad","intensity") for ext in ("png","npy")]
    if any((root/name).exists() for name in names):
        raise FileExistsError("已有同名模拟结果，请选择新文件夹。")
    history = []
    if steps:
        if interval<1:
            raise ValueError("相位预览间隔须至少为 1 步。")
        if steps<1 or not np.isfinite(rate) or rate<=0:
            raise ValueError("优化迭代次数和学习率必须为正。")
        if not dh and len(targets)!=len(planes) and not (rgb and len(targets)==1):
            raise ValueError("按观测面顺序逐行填写目标图片路径，每面一张。")
        images = []
        paths=list(targets)*3 if rgb and len(targets)==1 else targets
        for channel,path in enumerate(paths):
            target = rgb_target(targets,channel,(cols,rows),rgb_peak) if rgb else read_target(path,(cols,rows)).astype(float)
            if not target.any():
                raise ValueError("目标图不能全黑。")
            if "energy" in criterion.names and np.ptp(target)==0:
                raise ValueError("目标图为均匀亮度，无法划分目标能量区域。请换图或使用 MSE。")
            images.append(target if rgb else normalize_target(target,criterion))
        if ideal:
            dose = np.full((rows,cols),np.pi)
        elif dh:
            from scipy.optimize import brentq
            lo,hi=height_window(proc,height_bounds)
            def offset(gray):
                return float(proc.gt.max_depth_um-proc.gt.dose_to_depth(np.array([gray*proc.response[0,0]]))[0])-1
            if offset(lo)*offset(hi)>0:
                raise ValueError("此 GT / LP 不能在灰度范围内产生 1 μm 初值。")
            dose=start_gray=brentq(offset,lo,hi)
        elif dose is None and not rgb:
            if progress:
                progress("由目标反向传播生成初始 Dose…")
            dose=initial_dose(proc,planes,images,height_bounds,cancel)
        if login:
            from remote import remote_optimize
            dose,history,device = remote_optimize(login,proc,dose,planes,images,steps,rate,cancel,progress,criterion,monitor,interval,height_bounds)
        else:
            dose,history = optimize(proc,dose,planes,images,steps,rate,cancel,progress,criterion,monitor,interval,height_bounds)
        if not ideal:
            # Quantize once. All exported maps and metrics use these exact BMP pixels.
            dose=np.rint(dose).astype(np.uint8)
            if factor>1:
                images.clear()
                dose=dose.repeat(factor,axis=0).repeat(factor,axis=1)
                rows,cols=dose.shape
                pitch=proc.exposure_pitch
                proc=Process(gt,lp,dose.shape,pitch)
    height = proc.height(dose)
    if height_bounds is not None:
        if ideal or not steps: raise ValueError('仅支持实测直写优化的高度约束。')
        from optics import height_report
        limits=height_window(proc,height_bounds)
        if dose.min()<limits[0] or dose.max()>limits[1]:
            raise ValueError("返回的 Dose 超出灰度约束，请检查求解器版本。")
        report=height_report(height,height_bounds)
    root.mkdir(exist_ok=True,parents=True)
    metadata = dict(shape=list(dose.shape),pitch_um=pitch,L_mm=cols*pitch/1000,
                    planes=[],device=device,mode="ideal" if ideal else "exposure")
    if ideal:
        metadata.update(reference_nm=650)
    else:
        metadata.update(cutoff_um_inv=proc.cutoff,gt_id=proc.gt.gt_id,
                        input_bmp=Path(bmp).name if bmp else None,pattern_id=proc.gt.pattern_id)
        if direct:
            metadata.update(design_shape=list(design_shape),design_pitch_um=design_pitch,
                            exposure_pitch_um=pitch,export_repeat=factor,
                            initialization="bmp" if bmp else "chirp_backprojection")
    if verify:
        metadata["verification"] = dict(repeat=repeat,input_pitch_um=pitch*repeat,
            blocks_equal=block_match(dose),dose_min=int(dose.min()),dose_max=int(dose.max()),
            exposure_sha256=hashlib.sha256(dose.tobytes()).hexdigest(),
            height_min_um=float(height.min()),height_max_um=float(height.max()),
            arrays=arrays,target_mean=criterion.target_mean if targets else None)
    if steps:
        if criterion.mode=="MSE":
            metadata["phase_mse" if ideal else "float_mse"] = history
        metadata["optimization"] = dict(steps=steps,learning_rate=rate,mode=criterion.mode,
            expression=criterion.expression,energy_goal=criterion.goal,preview_interval=interval,
            loss_history=history,final_loss=history[-1],loss_domain="phase" if ideal else "float_gray",
            targets=[Path(t).name for t in targets],target_mean=None if criterion.mode==PSF else criterion.target_mean,
            export_step=steps,selection="last")
        metadata["optimization"].update(batch_size=criterion.batch,batch_seed=criterion.seed,
            sampling="shuffle_deck" if 0<criterion.batch<len(planes) else "all",
            conditions=[asdict(p) for p in planes])
        if dh:
            metadata["initialization"]="uniform_height_1um"
            metadata["optimization"].update(initial_gray=start_gray,profile=DH,sigma_um=9,
                separation_um=150,angle_deg=[-75,75],target_mean=None,schedule="cosine",
                lr_min=.055,energy_weight=.15,preview_indices=list(range(1,82,10)))
        if rgb:
            metadata["initialization"]="rgb_gs17_projection81"
            metadata["optimization"].update(target_mean=None,rgb_peak=rgb_peak,offset_um=1.,
                reverse_passes=17,phase_candidates=81,schedule="cosine",lr_min=.055)
        if height_bounds is not None:
            metadata["optimization"].update(height_bounds_um=list(height_bounds),
                dose_bounds=list(limits),**report)
        if criterion.mode=="MSE":
            metadata["optimization"]["final_mse"] = history[-1]
        if jitter:
            metadata["optimization"]["seed"] = 1227
    previews = []
    with TemporaryDirectory(dir=root) as tmp:
        dest = Path(tmp)
        if ideal:
            np.save(dest/"phase_650nm.npy",dose)
        elif steps:
            Image.fromarray(dose).save(dest/"optimized.bmp")
        if steps:
            with (dest/"loss.csv").open("w",encoding="utf-8-sig",newline="") as f:
                writer = csv.writer(f)
                if 0<criterion.batch<len(planes):
                    writer.writerow(["step","loss","condition_ids_1based"]+([f"nm_{k+1}" for k in range(len(planes))] if jitter else []))
                    rng=np.random.default_rng(1227)
                    for k,(value,ids) in enumerate(zip(history,batches(len(planes),criterion,steps))):
                        writer.writerow([k,value," ".join(str(j+1) for j in ids)]+
                                        ([q.nm for q in sampled_planes(planes,rng)] if jitter else []))
                elif jitter:
                    writer.writerow(["step","loss"]+[f"nm_{k+1}" for k in range(len(planes))])
                    rng = np.random.default_rng(1227)
                    for k,value in enumerate(history):
                        writer.writerow([k,value]+[q.nm for q in sampled_planes(planes,rng)])
                else:
                    writer.writerow(["step","loss"])
                    writer.writerows(enumerate(history))
        save_map(dest,"height_um",height,("#102441","#50e6cc"),arrays)
        if rgb:
            composite=np.empty((rows,cols,3),np.uint8)
        for i,p in enumerate(planes,1):
            if dh and (i-1)%10:
                continue
            if cancel and cancel.is_set():
                raise ValueError("已停止模拟。")
            phase = height*p.scale
            if progress:
                progress(f"正在复算观测面 {i}/{len(planes)} · {describe(p)}")
            intensity = spectral_intensity(height,pitch,p,cancel)
            prefix = f"{i:02d}_"
            save_map(dest,prefix+"phase_rad",phase,("#271649","#ffcf71"),arrays and not dh)
            save_map(dest,prefix+"intensity",intensity[1700:2300,1700:2300] if dh else intensity,("black","white"),arrays and not dh)
            metrics = dict(**asdict(p),n=p.n,method=method(dose.shape,pitch,p),peak=float(intensity.max()))
            if steps:
                if dh:
                    target=helix_target(rows,pitch,i-1)
                    metrics["target_deg"]=150*(i-1)/80-75
                elif rgb:
                    target=rgb_target(targets,i-1,(cols,rows),rgb_peak)
                    composite[:,:,i-1]=np.rint(255*np.clip(intensity/rgb_peak,0,1))
                    metrics["pearson"]=float(np.mean((target-target.mean())*(intensity-intensity.mean()))/
                                             max(float(target.std()*intensity.std()),1e-20))
                elif factor>1:
                    target=read_target(targets[i-1],(cols,rows)).astype(float)
                    target=normalize_target(target,criterion)
                else:
                    target = images[i-1]
                metrics.update(target="analytic_DH" if dh else Path(paths[i-1]).name,**criterion.numpy(intensity,target,False,True))
            elif verify and targets:
                metrics.update(verify_metrics(intensity,targets[i-1],criterion.target_mean))
            if p.fwhm:
                metrics["spectrum_nm_weight"] = [[q.nm,w] for q,w in spectrum(p)]
                metrics["phase_nm"] = p.nm
            del phase,intensity
            metadata["planes"].append(metrics)
            previews.append((f"{i} · {describe(p)} · "+metrics["method"],prefix))
        if rgb:
            Image.fromarray(composite).save(dest/"RGB.png")
            metadata["rgb_preview"]="RGB.png"
        if verify and targets:
            metadata["verification"]["mean_mse"] = float(np.mean([m["mse"] for m in metadata["planes"]]))
        if steps:
            verified = float(np.mean([m["loss"] for m in metadata["planes"]]))
            metadata["optimization"]["preview_loss" if dh else "verified_loss"] = verified
            metadata["optimization"]["preview_mse" if dh else "verified_mse"] = float(np.mean([m["mse"] for m in metadata["planes"]]))
            if not ideal and not jitter and factor==1:
                metadata["optimization"]["quantization_delta"] = verified - history[-1]
        (dest/"simulation.json").write_text(json.dumps(metadata,indent=2,ensure_ascii=False,allow_nan=False),encoding="utf-8")
        files = list(dest.iterdir())
        if any((root/path.name).exists() for path in files):
            raise FileExistsError("已有同名模拟结果，请选择新文件夹。")
        if cancel and cancel.is_set():
            raise InterruptedError("已停止，未写入结果。")
        for path in files:
            path.rename(root/path.name)
    summary = f"{cols} × {rows} px   ·   高度 {height.min():.4g}～{height.max():.4g} μm   ·   L = {cols*pitch/1000:g} mm"
    if history and jitter:
        summary = f"导出第 {steps} 步 · 光谱平均光强 {criterion.mode} {verified:.6g}"
    elif history:
        if ideal:
            summary += f"   ·   相位设计 {criterion.mode} {history[0]:.5g} → {verified:.5g}"
        else:
            summary = (f"{cols} × {rows} px · {criterion.mode} 初始 {history[0]:.5g} → 末步浮点 {history[-1]:.5g}"
                       f" → 8 位 {verified:.5g}（Δ {verified-history[-1]:+.3g}）")
            if factor>1:
                summary=f"设计损失 {history[-1]:.5g} · 加工 {cols} × {rows} px · {pitch:g} μm · 复算 {verified:.5g}"
    if height_bounds is not None:
        flag='通过' if report['height_passed'] else f"越界 {report['outside_pixels']} px ({report['outside_fraction']:.4%})"
        summary=f'Dose {limits[0]}–{limits[1]} · 高度 {height.min():.5g}–{height.max():.5g} μm · {flag}'
    return root,previews,summary


class SimulationPage(Page):
    def __init__(self,parent):
        super().__init__(parent,"加工与光场","多波长、多平面 DOE 设计与直写预测")
        nav = row(self,(0,14))
        self.panels = [tk.Frame(self,bg=BG) for _ in range(5)]
        self.tabs = []
        for i,title in enumerate(["光学设置","目标与损失","计算设备","迭代监视","模拟结果"]):
            nav.columnconfigure(i,weight=1,uniform="tab")
            btn = tk.Button(nav,text=title,font=font(14,"bold"),cursor="hand2",bg=CARD,fg=MUTED,
                            activebackground="#d6f4ed",activeforeground=TEAL,relief="flat",borderwidth=0,
                            pady=9,command=lambda n=i:self.section(n))
            btn.grid(row=0,column=i,padx=(0,3),sticky="ew")
            self.tabs.append(btn)
        setup,self.options,compute,tracking,self.results = self.panels
        self.bmp,self.gt,self.lp,self.out = [tk.StringVar() for _ in range(4)]
        self.ideal = tk.BooleanVar()
        self.size = tk.StringVar(value="3000")
        mode_line = line = row(setup,(0,12))
        ttk.Radiobutton(line,text="实测 GT / LP 直写",variable=self.ideal,value=False,command=self.change_mode).pack(side="left")
        ttk.Radiobutton(line,text="理想相位设计",variable=self.ideal,value=True,command=self.change_mode).pack(side="left",padx=16)
        self.verifier = None
        ttk.Button(mode_line,text="验证 Dose…",command=self.open_verifier).pack(side="right",padx=8)
        self.inputs = box = card(setup,"输入与保存")
        self.source = tk.StringVar(value="平面波")
        self.d1 = tk.StringVar(value="100")
        self.product = tk.BooleanVar()
        self.grid_size = row(box)
        field(self.grid_size,"正方形边长 N",self.size,8)
        label(self.grid_size,"从 π 开始，保存 phase_650nm.npy，可交给第三页转换。",12,MUTED).pack(side="left")
        self.grid_size.pack_forget()
        self.file_rows = []

        for name,var,kind in [("曝光 BMP",self.bmp,"*.bmp"),("GT 模型",self.gt,"*.mat"),
                              ("LP 模型",self.lp,"*.mat"),("输出文件夹",self.out,"folder")]:
            file_row(box,name,var,kind,clear=var is self.bmp)
            self.file_rows.append(box.winfo_children()[-1])
        self.bmp_label=self.file_rows[0].winfo_children()[0]
        box = card(setup,"采样与照明")
        self.pitch,self.length,self.wave,self.z,self.n = [tk.StringVar(value=v) for v in (".5","","650","10","")]
        line = row(box)
        field(line,"pitch (μm)",self.pitch,6)
        self.pitch_label=line.winfo_children()[0]
        field(line,"L 横宽 (mm)",self.length,6)
        field(line,"折射率 n",self.n,6)
        label(line,"n 留空使用材料色散",12,MUTED).pack(side="left")
        line=row(box)
        self.geometry=tk.StringVar(value="光路示例 · 展开选择")
        choices=ttk.Combobox(line,textvariable=self.geometry,values=list(GEOMETRIES),width=26,state="readonly")
        choices.pack(side="left",padx=(0,10))
        choices.bind("<<ComboboxSelected>>",self.apply_geometry)
        label(line,"示例填入距离，可继续修改。以实际观测列表为准。",12,MUTED).pack(side="left")
        self.sampling_row=row(box)
        self.design_n=tk.StringVar()
        self.write_pitch=tk.StringVar()
        self.design_entry=field(self.sampling_row,"设计 N",self.design_n,6)
        field(self.sampling_row,"加工 pitch (μm)",self.write_pitch,6)
        ttk.Button(self.sampling_row,text="1 → 0.5 μm",command=self.double_sampling).pack(side="left")
        self.sampling_tip=label(box,size=12,color=TEAL,wraplength=715,justify="left")
        self.sampling_row.pack_forget()
        line = row(box)
        self.source_row=line
        ttk.Combobox(line,textvariable=self.source,values=["平面波","球面波点光源"],state="readonly",width=12).pack(side="left",padx=(0,10))
        self.d1entry = field(line,"光源 → DOE  d₁ (mm)",self.d1,17)
        self.source.trace_add("write",self.show_source)
        self.show_source()
        ttk.Button(line,text="三色点源示例",command=self.point_example).pack(side="left")
        line = row(box)
        field(line,"波长 (nm)",self.wave,18)
        field(line,"DOE → 屏  d₂ (mm)",self.z,18)
        linewidth_controls(self,box)
        line = row(box)
        ttk.Checkbutton(line,text="全部组合",variable=self.product).pack(side="left")
        label(line,"  默认逐项配对，单值共用。多值用空格分隔。pitch 和 L 可任选一项。",12,MUTED).pack(side="left")
        self.plan = label(box,size=12,color=TEAL,justify="left",wraplength=735)
        self.plan.pack(anchor="w")
        for v in (self.source,self.wave,self.z,self.d1,self.product,self.jitter,self.fwhm):
            v.trace_add("write",self.recipe)
        self.recipe()
        self.inverse = tk.BooleanVar()
        for variable in (self.bmp,self.design_n,self.pitch,self.length,self.write_pitch):
            variable.trace_add("write",self.sampling_info)
        self.steps,self.rate = tk.StringVar(value="30"),tk.StringVar(value="1")
        self.check = ttk.Checkbutton(mode_line,text="优化曝光 BMP",variable=self.inverse,command=self.toggle)
        self.check.pack(side="right")

        self.mode = tk.StringVar(value="MSE")
        self.expression = tk.StringVar(value=PRESETS["自定义"])
        self.goal = tk.StringVar(value="50")
        self.energy = tk.StringVar(value="50")
        self.interval = tk.StringVar(value="5")
        self.profile=tk.StringVar(value="常规")
        self.peak=tk.StringVar(value="4")
        preset=card(self.options,"求解方案")
        line=row(preset)
        selector=ttk.Combobox(line,textvariable=self.profile,state="readonly",width=22,
            values=["常规",DH,"正式 RGB · 鹦鹉","正式 RGB · 三圆","正式 RGB · 自定义"])
        selector.pack(side="left",padx=(0,14))
        selector.bind("<<ComboboxSelected>>",self.apply_profile)
        self.peak_field=field(line,"RGB 强度上限",self.peak,6)
        self.peak_field.configure(state="disabled")
        self.profile_note=label(preset,"选择正式 RGB 会载入三色参数并启用 SSH，需手动选择 GT、LP 和目标图。",12,MUTED,wraplength=695,justify="left")
        self.profile_note.pack(anchor="w")
        targetbox = card(self.options,"目标光强")
        line = row(targetbox)
        ttk.Button(line,text="追加目标图",command=self.add).pack(side="left")
        ttk.Button(line,text="清空",command=lambda:self.paths.delete("1.0","end")).pack(side="left",padx=8)
        self.count = label(line,size=13,color=TEAL,bold=True)
        self.count.pack(side="right")
        self.target_tip=label(line,"按观测面顺序，每行一张图或 NPY",12,MUTED)
        self.target_tip.pack(side="left",padx=6)
        paths_area = row(targetbox,0)
        self.paths = tk.Text(paths_area,height=4,width=42,wrap="none",bg="#f6f9fc",
                             padx=10,pady=6,bd=0,highlightthickness=1,highlightbackground=EDGE,font=font(12))
        vertical = ttk.Scrollbar(paths_area,command=self.paths.yview)
        self.paths.configure(yscrollcommand=vertical.set)
        vertical.pack(side="right",fill="y")
        self.paths.pack(side="left",fill="x",expand=True)
        scroll = ttk.Scrollbar(targetbox,orient="horizontal",command=self.paths.xview)
        scroll.pack(fill="x")
        self.paths.configure(xscrollcommand=scroll.set)
        self.paths.bind("<<Modified>>",self.count_paths)
        self.count_paths()
        options = card(self.options,"优化策略")
        line = row(options)
        self.batch=tk.StringVar(value="0")
        self.batch_seed=tk.StringVar(value="1227")
        field(line,"每步抽取条件数",self.batch,6)
        field(line,"抽样种子",self.batch_seed,8)
        label(line,"0 或 ≥ 总数时用全部条件",12,MUTED).pack(side="left")
        label(options,"每个条件 = 波长、物距、像距及对应目标。按种子洗牌，取完重排。最后全量评估。",12,MUTED,wraplength=700,justify="left").pack(anchor="w")
        line=row(options)
        field(line,"迭代次数",self.steps,7)
        self.rate_field=field(line,"学习率",self.rate,7)
        field(line,"预览间隔（步）",self.interval,6)
        self.bound_enabled=tk.BooleanVar(value=False)
        self.hmin=tk.StringVar(value="1")
        self.hmax=tk.StringVar(value="3")
        line=row(options)
        ttk.Checkbutton(line,text="按高度限 Dose（直写）",variable=self.bound_enabled).pack(side="left")
        field(line,"最低 (μm)",self.hmin,6)
        field(line,"最高 (μm)",self.hmax,6)
        line = row(options)
        label(line,"损失函数",13,MUTED).pack(side="left",padx=(0,8))
        self.loss_select=ttk.Combobox(line,textvariable=self.mode,values=list(PRESETS),width=14,state="readonly")
        self.loss_select.pack(side="left",padx=(0,14))
        self.energy_field=field(line,"目标均值 (%)",self.energy,5)
        self.goal_entry = field(line,"区域能量 (%)",self.goal,5)
        line = row(options)
        self.formula = field(line,"每面损失",self.expression,48)
        self.help = label(options,size=12,color=MUTED,wraplength=700,justify="left")
        self.help.pack(anchor="w",pady=(5,0))
        self.custom = PRESETS["自定义"]
        self.mode.trace_add("write",self.set_loss)
        self.set_loss()
        self.remote = RemotePanel(compute,lambda:self.busy)
        box = card(compute,"计算说明")
        label(box,"本机使用 CPU。远端运行 PyTorch 优化，回传后在本机复算。纯模拟始终在本机运行。",12,MUTED,wraplength=680,justify="left").pack(anchor="w")
        self.monitor = Monitor(tracking)
        self.determinate = False
        self.note = None
        self.footer("运行并保存","选择输入与保存位置，或切换至理想相位设计。")
        self.cancel = threading.Event()
        self.stop = ttk.Button(self.actions,text="停止",command=self.cancel.set,state="disabled")
        self.stop.pack(side="right")
        self.has_result = False
        self.result_box = card(self.results,"观测面结果")
        self.metrics = label(self.result_box,size=13,color=TEAL,wraplength=680,justify="left")
        self.metrics.pack(anchor="w",pady=(0,8))
        self.toggle()
        self.section(0)
        self.menu = ttk.Combobox(self.result_box,state="readonly")
        self.menu.bind("<<ComboboxSelected>>",self.preview)
        self.menu.pack(fill="x")
        self.views = []
        self.view_titles = []
        for text in ["预测高度 (μm)","相位 (rad)","相对光强"]:
            frame = tk.Frame(self.result_box,bg=CARD)
            frame.pack(side="left",expand=True)
            self.view_titles.append(label(frame,text,13,TEAL,True))
            self.view_titles[-1].pack(pady=12)
            im = tk.Label(frame,bg=CARD)
            im.pack()
            self.views.append(im)

    def open_verifier(self):
        from verification_ui import Verification
        if self.verifier is None or not self.verifier.winfo_exists():
            self.verifier = Verification(self)
        self.verifier.winfo_toplevel().lift()
        return self.verifier

    def change_mode(self):
        if self.ideal.get() and self.profile.get()!="常规":
            self.profile.set("常规")
            self.apply_profile()
        if self.ideal.get():
            for r in self.file_rows[:3]:
                r.pack_forget()
            self.grid_size.pack(before=self.file_rows[-1],fill="x")
            self.check.pack_forget()
            self.inverse.set(True)
            self.rate.set("0.02")
        else:
            self.grid_size.pack_forget()
            for r in self.file_rows[:3]:
                r.pack(before=self.file_rows[-1],fill="x",pady=4)
            self.check.pack(side="right")
            self.inverse.set(False)
            self.rate.set("1")
        self.toggle()

    def show_source(self,*_):
        self.d1entry.configure(state="disabled" if self.source.get()=="平面波" else "normal")

    def apply_geometry(self,event=None):
        if self.profile.get()!="常规":
            self.profile.set("常规")
            self.apply_profile()
        src,z,product=GEOMETRIES[self.geometry.get()]
        self.source.set("球面波点光源" if src else "平面波")
        if src:
            self.d1.set(src)
        self.z.set(z)
        self.wave.set("630")
        self.product.set(product)
        self.jitter.set(False)
        self.geometry.set("光路示例 · 展开选择")

    def point_example(self):
        if self.ideal.get():
            self.size.set("3000")
            self.pitch.set("1")
            self.length.set("3")
        self.source.set("球面波点光源")
        self.wave.set("650 520 450")
        self.d1.set("100")
        self.z.set("100")
        self.n.set("")
        self.product.set(False)

    def planes(self,index=None):
        return planes_for(self.wave.get(),self.z.get(),index,
                          self.d1.get() if self.source.get()!="平面波" else None,self.product.get(),linewidth(self))

    def recipe(self,*_):
        try:
            shots = self.planes()
            text = "    ".join(f"{i} · {describe(p)}" for i,p in enumerate(shots,1))
            d1={p.source_mm for p in shots}
            d2={p.mm for p in shots}
            kind=("平面波多工作距离" if len(d2)>1 else "平面波") if d1=={None} else (
                ("PSF 物像距全部组合" if self.product.get() else "PSF 物像距逐项配对")
                if len(d1)>1 and len(d2)>1 else "PSF 多物距" if len(d1)>1 else
                "PSF 多像距" if len(d2)>1 else "PSF 单物像距")
            if len(shots)>12:
                text="1 · "+describe(shots[0])+"  …  "+str(len(shots))+" · "+describe(shots[-1])
            self.plan.configure(text=f"{kind} · 共 {len(shots)} 面    "+text)
            if hasattr(self,"paths"):
                self.count_paths()
        except ValueError as exc:
            self.plan.configure(text=str(exc))

    def apply_profile(self,event=None):
        dh=self.profile.get()==DH
        rgb=self.profile.get().startswith("正式 RGB")
        if (rgb or dh) and self.ideal.get():
            self.profile.set("常规")
            messagebox.showinfo("直写预设","请先切换到实测 GT / LP 直写并勾选优化曝光 BMP。")
            return
        self.peak_field.configure(state="normal" if rgb else "disabled")
        self.loss_select.configure(state="disabled" if rgb or dh else "readonly")
        for entry in (self.energy_field,self.rate_field):
            entry.configure(state="disabled" if rgb or dh else "normal")
        self.target_tip.configure(text="一张彩色图，或 R / G / B 三张灰度图" if rgb else "按观测面顺序，每行一张图或 NPY")
        self.profile_note.configure(text="初始 BMP 留空。17 次反传，81 个候选相位，1 μm 偏置。Adam 学习率 1.5 → 0.055。" if rgb else
            "选择正式 RGB 会载入三色参数并启用 SSH，需手动选择 GT、LP 和目标图。")
        if dh:
            self.profile_note.configure(text="630 nm 球面波 · 81 个物距 · d₂ 30 mm · 1 μm 均匀初值。选择 1227 的 GT、LP，清空初始 BMP 与目标列表，启用 SSH CUDA。末步全量评估，本机复算 9 面。")
            self.target_tip.configure(text="解析双斑自动生成，无需添加图片")
            self.batch.set("4")
            self.batch_seed.set("1227")
            self.d1.set(" ".join(map(str,helix_distances())))
        if rgb or dh:
            self.peak.set("2.4" if self.profile.get().endswith("三圆") else "4")
            self.double_sampling()
            self.design_n.set("2000")
            self.length.set("2")
            self.wave.set("630" if dh else "650 520 450")
            self.z.set("30")
            self.n.set("")
            self.source.set("球面波点光源" if dh else "平面波")
            self.jitter.set(False)
            self.product.set(False)
            self.steps.set("1000")
            self.rate.set("1.5")
            self.interval.set("50")
            self.bound_enabled.set(True)
            self.hmin.set("0.5")
            self.hmax.set("2.5")
            self.mode.set(PSF if dh else "MSE")
            self.remote.enabled.set(True)
            self.remote.toggle()
        self.set_loss()
        self.sampling_info()
        self.count_paths()

    def set_loss(self,*args):
        mode = self.mode.get()
        if getattr(self,"previous_mode",None)=="自定义":
            self.custom = self.expression.get()
        self.previous_mode = mode
        self.expression.set(self.custom if mode=="自定义" else PRESETS[mode])
        self.formula.configure(state="normal" if mode=="自定义" else "readonly")
        self.goal_entry.configure(state="normal" if mode in ("目标区域能量","自定义") else "disabled")
        text = {
            PSF:"双光斑预设使用峰值为 1 的解析目标。常规 PSF 目标以峰值归一化。最大化强度相关性和目标加权能量。",
            "MSE":"最小化预测与目标的逐像素均方误差。目标均值按入射强度的百分比设置。",
            "RRMSD":"相对均方根偏差，按目标图的二范数归一化。各观测面等权。",
            "目标区域能量":"目标区域为高于目标均值的像素。仅约束区域内能量占入射能量的比例，不能保证图形细节。",
            "自定义":"可用 mse、rrmsd、energy（区域能量）、total（全图能量）、goal（区域目标）。支持括号、+ − * / 和 **2，除数须为正常量。"
        }
        self.energy_field.configure(state="disabled" if mode==PSF or self.profile.get().startswith("正式 RGB") else "normal")
        self.help.configure(text="三色等权 MSE，像素 255 对应 RGB 强度上限，透明区按零光强计算。" if self.profile.get().startswith("正式 RGB") else text[mode])

    def section(self,index):
        for i,(panel,btn) in enumerate(zip(self.panels,self.tabs)):
            if i!=index:
                panel.pack_forget()
            btn.configure(bg=TEAL if i==index else CARD,fg="white" if i==index else MUTED)
        anchor = self.bar if self.bar.winfo_manager() else self.actions
        self.panels[index].pack(before=anchor,fill="x")
        self.active = index
        if self.winfo_ismapped() and isinstance(self.master,tk.Canvas):
            self.master.yview_moveto(0)

    def count_paths(self,*_):
        if self.paths.edit_modified():
            self.paths.edit_modified(False)
        count = sum(bool(line.strip()) for line in self.paths.get("1.0","end").splitlines())
        try:
            n = len(self.planes())
        except ValueError:
            n = "?"
        if self.profile.get()==DH:
            self.count.configure(text="自动 81 面" if not count else "请清空目标",fg=TEAL if not count else "#ac6424")
            return
        rgb=self.profile.get().startswith("正式 RGB")
        valid=count in (1,3) if rgb else n==count
        self.count.configure(text=f"{count} / 1 或 3 张" if rgb else f"{count} / {n} 张",fg=TEAL if valid else "#ac6424")

    def double_sampling(self):
        self.pitch.set("1")
        self.write_pitch.set("0.5")

    def sampling_info(self,*_):
        if not self.inverse.get() or self.ideal.get():
            return
        has_bmp=bool(self.bmp.get().strip())
        self.design_entry.configure(state="disabled" if has_bmp else "normal")
        intro="按初始 BMP 尺寸优化" if has_bmp else "BMP 留空，按目标自动初始化"
        if getattr(self,"profile",None) and self.profile.get()==DH:
            intro="双光斑 · BMP 留空，初始高度 1 μm"
        try:
            pitch=number(self.pitch,"设计 pitch",True)
            length=number(self.length,"L",True)
            output=number(self.write_pitch,"加工 pitch",True)
            if has_bmp:
                detail="初始图按设计间距读取"
                if pitch is not None:
                    detail+=f"，导出放大 {exposure_factor(pitch,output)} 倍"
            else:
                value=self.design_n.get().strip()
                n=design_side(float(value) if value else None,pitch,length)
                if pitch is None and length is None:
                    raise ValueError("请填写设计 pitch 或 L。")
                if pitch is None:
                    pitch=length*1000/n
                if length is not None and not np.isclose(pitch*n,length*1000):
                    raise ValueError("L 和 N × 设计 pitch 不一致。")
                factor=exposure_factor(pitch,output)
                detail=f"设计 {n}² → 加工 {n*factor}²，L = {pitch*n/1000:g} mm"
        except ValueError:
            detail="N 可由 L 和设计 pitch 推算"
        self.sampling_tip.configure(text=f"{intro}。{detail}。加工 pitch 留空则原尺寸导出。")

    def toggle(self):
        opt = self.inverse.get()
        direct=opt and not self.ideal.get()
        self.bmp_label.configure(text="初始 BMP（选填）" if direct else "曝光 BMP")
        self.pitch_label.configure(text="设计 pitch (μm)" if direct else "pitch (μm)")
        if direct:
            self.sampling_row.pack(before=self.source_row,fill="x",pady=4)
            self.sampling_tip.pack(before=self.source_row,anchor="w")
            self.sampling_info()
        else:
            self.sampling_row.pack_forget()
            self.sampling_tip.pack_forget()
        for i in (1,2):
            self.tabs[i].configure(state="normal" if opt else "disabled")
        self.tabs[3].configure(state="normal" if opt or self.monitor.values_list else "disabled")
        self.tabs[4].configure(state="normal" if self.has_result else "disabled")
        self.button.configure(text="开始优化" if opt else "运行并保存")
        if not self.busy:
            self.status.set("在「目标与损失」中添加目标图并设置优化参数。" if opt else "只预测加工效果。勾选「优化曝光 BMP」可设置目标与损失。")

    def update_progress(self):
        if not self.remote.checking:
            self.remote.poll_stage(self.cancel)
        self.monitor.drain()

    def error(self,exc):
        self.stop.state(["disabled"])
        if isinstance(exc,InterruptedError) or self.cancel.is_set():
            self.cancel.clear()
            self.status.set("任务已停止，未保存未完成的设计。")
            return
        super().error(exc)

    def add(self):
        paths = filedialog.askopenfilenames(filetypes=[("目标光强","*.png *.jpg *.bmp *.tif *.tiff *.npy")])
        for path in paths:
            if self.paths.get("1.0","end-1c") and self.paths.get("end-2c","end-1c")!="\n":
                self.paths.insert("end","\n")
            self.paths.insert("end",path+"\n")

    def prepare(self):
        self.cancel.clear()
        inputs = [v.get().strip() for v in (self.bmp,self.gt,self.lp,self.out)]
        ideal = self.ideal.get()
        if ideal and not inputs[-1]:
            raise ValueError("请选择输出目录。")
        if not ideal and not all(inputs[1:]):
            raise ValueError("请选择 GT、LP 和输出目录。")
        if not ideal and not self.inverse.get() and not inputs[0]:
            raise ValueError("预测需要曝光 BMP。如需从目标开始设计，请勾选「优化曝光 BMP」。")
        planes = self.planes(number(self.n,"折射率",True))
        pitch,length = number(self.pitch,"pitch",True),number(self.length,"L",True)
        steps,rate = 0,1.
        if self.inverse.get():
            if not self.steps.get().isdigit() or int(self.steps.get())<=0:
                raise ValueError("请输入正整数迭代次数。")
            steps,rate = int(self.steps.get()),number(self.rate,"学习率")
        paths = [t.strip() for t in self.paths.get("1.0","end").splitlines() if t.strip()]
        criterion,interval = Loss(),5
        rgb_peak=number(self.peak,"RGB 强度上限") if steps and self.profile.get().startswith("正式 RGB") else None
        if steps:
            dh=self.profile.get()==DH
            if dh:
                if paths or inputs[0] or ideal or not self.remote.enabled.get():
                    raise ValueError("双光斑请留空初始 BMP 与目标列表，使用实测 GT/LP 和 SSH CUDA。")
            elif rgb_peak is not None:
                if inputs[0] or ideal or not self.remote.enabled.get():
                    raise ValueError("正式 RGB 请留空初始 BMP，启用实测直写和 SSH CUDA。")
                if len(paths) not in (1,3):
                    raise ValueError("请添加一张彩色图，或依次添加 R、G、B 灰度图。")
            elif len(paths)!=len(planes):
                self.section(1)
                raise ValueError(f"共 {len(planes)} 个观测面，请按顺序添加 {len(planes)} 张目标图。")
            if not self.interval.get().isdigit() or int(self.interval.get())<1:
                raise ValueError("相位预览间隔应为正整数。")
            interval = int(self.interval.get())
            goal = number(self.goal,"区域能量")/100 if self.mode.get() in ("目标区域能量","自定义") else .5
            if rgb_peak is None:
                criterion = Loss(self.mode.get(),self.expression.get(),.5 if self.mode.get()==PSF else number(self.energy,"目标均值")/100,goal)
            if not self.batch.get().isdecimal() or not self.batch_seed.get().isdecimal():
                raise ValueError("抽样数量和种子请填非负整数。")
            criterion=replace(criterion,batch=int(self.batch.get()),seed=int(self.batch_seed.get()),helix=dh)
        if ideal and not self.size.get().isdigit():
            raise ValueError("请输入正方形网格边长。")
        size = int(self.size.get()) if ideal else None
        design_n=write_pitch=None
        if steps and not ideal:
            write_pitch=number(self.write_pitch,"加工 pitch",True)
            if not inputs[0]:
                design_n=design_side(number(self.design_n,"设计 N",True),pitch,length)
        login = self.remote.login() if steps and self.remote.enabled.get() else None
        self.note = ""
        bounds=None
        if steps and self.bound_enabled.get():
            if ideal: raise ValueError("高度范围约束仅适用于实测 GT / LP 直写，请关闭约束或切换模式。")
            bounds=(float(self.hmin.get()),float(self.hmax.get()))
            if not np.isfinite(bounds).all() or not 0<=bounds[0]<bounds[1]:
                raise ValueError("请填写有效的最低、最高高度（μm），最低值须非负且小于最高值。")
        self.determinate = bool(steps)
        self.has_result = False
        self.tabs[4].configure(state="disabled")
        self.stop.state(["!disabled"])
        if steps:
            self.tabs[3].configure(state="normal")
            self.monitor.reset(steps,criterion.mode if ideal else "浮点灰度 · "+criterion.mode,("SSH · "+login.device) if login else "本机 CPU",interval)
            if any(p.fwhm for p in planes):
                self.monitor.info.configure(text="各步随机抽取波长。导出最后一步，按光谱加权复算光强。")
            if 0<criterion.batch<len(planes):
                self.monitor.info.configure(text=f"每步 {criterion.batch}/{len(planes)} 条件，种子 {criterion.seed}。曲线为抽样损失，最后一项为全量损失。")
            self.section(3)
        return lambda:simulate(*inputs,planes,pitch,length,paths,steps,rate,self.cancel,size,login,
                               lambda text:setattr(self,"note",text),criterion,self.monitor.receive,interval,height_bounds=bounds,
                               design_size=design_n,exposure_pitch=write_pitch,rgb_peak=rgb_peak)

    def finished(self,result):
        self.rootdir,self.items,summary = result
        self.stop.state(["disabled"])
        self.has_result = True
        self.toggle()
        self.details = json.loads((self.rootdir/"simulation.json").read_text(encoding="utf-8"))
        self.view_titles[0].configure(text="等效高度 (μm)" if self.details["mode"]=="ideal" else "预测高度 (μm)")
        self.status.set(summary)
        audit=self.details.get("optimization",{})
        if audit.get("height_passed") is False:
            messagebox.showwarning("预测高度越界，已保留末步 BMP",
                summary+f"\n低于下限最多 {audit['below_um']:.6g} μm，高于上限最多 {audit['above_um']:.6g} μm。\n请核对后再加工。")
        names=[name for name,_ in self.items]
        if self.details.get("rgb_preview"):
            names.append("RGB 合成 · 三通道统一标尺")
        self.menu.configure(values=names)
        self.menu.current(0)
        self.preview()
        self.section(4)

    def preview(self,*args):
        i = self.menu.current()
        if i<0:
            return
        if i==len(self.items) and self.details.get("rgb_preview"):
            self.metrics.configure(text="RGB 合成 · 相对光强上限 "+str(self.details["optimization"]["rgb_peak"]))
            for j,view in enumerate(self.views):
                self.view_titles[j].configure(text="三波长叠加" if j==1 else "")
                view.configure(image="")
            with Image.open(self.rootdir/"RGB.png") as im:
                im.thumbnail((360,360))
                self.views[1].photo=ImageTk.PhotoImage(im)
                self.views[1].configure(image=self.views[1].photo)
            return
        self.view_titles[0].configure(text="等效高度 (μm)" if self.details["mode"]=="ideal" else "预测高度 (μm)")
        self.view_titles[1].configure(text="相位 (rad)")
        self.view_titles[2].configure(text="中心 300 μm 光强" if self.details.get("optimization",{}).get("profile")==DH else "相对光强")
        prefix = self.items[i][1]
        m = self.details["planes"][i]
        text = f"光强峰值 {m['peak']:.5g}"
        if "loss" in m:
            text = (f"损失 {m['loss']:.5g}    MSE {m['mse']:.5g}    RRMSD {m['rrmsd']:.5g}    "
                    f"区域能量 {m['energy']:.2%}    全图能量 {m['total']:.2%}")
        self.metrics.configure(text=text)
        for view,name in zip(self.views,["height_um",prefix+"phase_rad",prefix+"intensity"]):
            with Image.open(self.rootdir/(name+".png")) as im:
                im.thumbnail((220,190))
                view.photo = ImageTk.PhotoImage(im)
                view.configure(image=view.photo)
