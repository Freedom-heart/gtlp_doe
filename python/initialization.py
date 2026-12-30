"""Deterministic start policies for DOE design."""
from dataclasses import dataclass
import numpy as np
from optics import Ideal,height_window,illumination,phasor,kernel,propagate

CONSTANT,RANDOM,BACK,GS,LENS,FOCI,CUSTOM=METHODS=(
    "恒定","随机","单次反传","多轮 GS","解析透镜","解析多焦点","自定义")


@dataclass(frozen=True)
class Start:
    mode: str
    value: float=1.
    seed: int=1227
    passes: int=17
    reference: int=1
    points: str="-75 0; 75 0"
    phase_file: str=""

    def __post_init__(self):
        if self.mode not in METHODS or not np.isfinite(self.value):
            raise ValueError("请选择初始化方式并填写有限常数。")
        if self.seed<0 or self.passes<2 or self.reference<1:
            raise ValueError("种子须非负，GS 至少 2 轮，参考条件编号从 1 开始。")


def constant(proc,bounds,value):
    from scipy.optimize import brentq
    lo,hi=height_window(proc,bounds) or (0,255)
    def offset(gray):
        return float(proc.gt.max_depth_um-proc.gt.dose_to_depth(np.array([gray*proc.response[0,0]]))[0])-value
    if offset(lo)*offset(hi)>0:
        raise ValueError(f"恒定高度超出当前 Dose 窗口可达范围 {offset(hi)+value:.5g}～{offset(lo)+value:.5g} μm。")
    return brentq(offset,lo,hi)


def focus_points(text):
    try:
        pts=[tuple(map(float,row.replace(","," ").replace("，"," ").split()))
             for row in text.replace("；",";").split(";") if row.strip()]
        if len(pts)>=2 and all(len(q)==2 and np.isfinite(q).all() for q in pts) and len(set(pts))==len(pts):
            return pts
    except ValueError:
        pass
    raise ValueError("多焦点至少需要两对不同的 x y 坐标（μm），如 -75 0; 75 0。")


def from_phase(proc,phase,plane,bounds):
    if isinstance(proc,Ideal):
        return np.remainder(phase,2*np.pi)*proc.base/plane.scale
    lo,hi=height_window(proc,bounds) or (0,255)
    levels=np.arange(lo,hi+1,dtype=float)
    heights=proc.gt.max_depth_um-proc.gt.dose_to_depth(levels)
    order=np.argsort(heights)
    h=heights[order]
    span=min(2*np.pi/plane.scale,h[-1]-h[0])
    base=np.clip(1.,h[0],h[-1]-span)
    desired=base+np.remainder(phase,2*np.pi)*(span/(2*np.pi))
    return np.interp(desired,h,levels[order])


def initialize(proc,planes,targets,bounds,cancel,start,custom=None,progress=None):
    ideal=isinstance(proc,Ideal)
    mode=start.mode
    if mode==CUSTOM:
        if ideal:
            if not start.phase_file:
                raise ValueError("请选择自定义初始相位 NPY。")
            a=np.load(start.phase_file,allow_pickle=False)
            if a.shape!=proc.shape or a.dtype.kind not in 'fiu' or not np.isfinite(a).all():
                raise ValueError("相位 NPY 应为与设计尺寸相同的二维有限实数数组，单位 rad。")
            return np.remainder(a,2*np.pi)
        if custom is None:
            raise ValueError("自定义直写初值需要在光学设置中选择设计网格的灰度 BMP 或 uint8 NPY。")
        return custom.astype(float)
    if mode==CONSTANT:
        value=start.value%(2*np.pi) if ideal else constant(proc,bounds,start.value)
        return np.full(proc.shape,value)
    if mode==RANDOM:
        low,high=(0,2*np.pi) if ideal else (height_window(proc,bounds) or (0,255))
        return np.random.default_rng(start.seed).uniform(low,high,proc.shape)
    y,x=[(np.arange(n)-(n-1)/2)*proc.pitch for n in proc.shape]
    y=y[:,None]
    field=np.zeros(proc.shape,np.complex64)
    def check():
        if cancel and cancel.is_set():
            raise InterruptedError("已停止初始化。")
    if mode in (LENS,FOCI):
        if start.reference>len(planes):
            raise ValueError("参考条件编号超过观测条件总数。")
        p=planes[start.reference-1]
        if p.mm<=0:
            raise ValueError("解析聚焦要求参考 d₂ 大于零。")
        z=p.mm*1000
        for cx,cy in ([(0,0)] if mode==LENS else focus_points(start.points)):
            check()
            rr=(x-cx)**2+(y+cy)**2
            field+=phasor((-2*np.pi*1000/p.nm)*rr/(np.sqrt(rr+z*z)+z))
        return from_phase(proc,np.angle(field*np.conj(illumination(proc.shape,proc.pitch,p))),p,bounds)
    passes=start.passes if mode==GS else 1
    for i,(p,target) in enumerate(zip(planes,targets,strict=True)):
        check()
        if progress:
            progress(f"{mode} · 条件 {i+1}/{len(planes)} · {passes} 次反传")
        chirp=np.pi*((.35+.16*(i%5))*x*x+(.73-.11*(i%5))*y*y+.17*x*y)/(p.nm*max(abs(p.mm),.001))
        H=kernel(proc.shape,proc.pitch,p)
        source=illumination(proc.shape,proc.pitch,p)
        amp=np.sqrt(target)
        u=amp*phasor(chirp)
        for j in range(passes):
            check()
            phase=phasor(np.angle(propagate(u,H,True)*np.conj(source)))
            if j+1<passes:
                u=amp*phasor(np.angle(propagate(phase*source,H)))
        field+=phase
    return from_phase(proc,np.angle(field),planes[0],bounds)
