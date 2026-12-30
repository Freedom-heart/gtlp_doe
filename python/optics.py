"""Scalar diffraction and differentiable exposure. Lengths in µm except where named."""
from dataclasses import dataclass, replace
import sys
import numpy as np
from scipy import fft
from scipy.special import expit
from losses import Loss,sample_phase



@dataclass(frozen=True)
class Plane:
    nm: float
    mm: float
    index: float = None
    source_mm: float = None
    fwhm: float = 0.

    def __post_init__(self):
        if not np.isfinite([self.nm,self.mm]).all() or self.nm<=0:
            raise ValueError("波长须为正，传播距离须为有限值。")
        if not np.isfinite(self.fwhm) or self.fwhm<0 or self.fwhm>=2*self.nm:
            raise ValueError("FWHM 必须非负且小于中心波长的两倍。")
        if self.fwhm:
            for sign in (-1,1):
                replace(self,nm=self.nm+sign*self.fwhm/2,fwhm=0.)
        if self.source_mm is not None and (not np.isfinite(self.source_mm) or self.source_mm<=0):
            raise ValueError("点光源到 DOE 的距离 d₁ 须为正。")
        if not np.isfinite(self.n) or self.n<=1:
            raise ValueError("折射率须大于 1，请检查波长或手动输入折射率。")

    @property
    def n(self):
        # Material dispersion from mult_lam_distance.ipynb, wavelength in nm.
        return self.index if self.index is not None else 1.591+13400/self.nm**2-3.3e8/self.nm**4

    @property
    def scale(self):
        return 2*np.pi*(self.n-1)*1000/self.nm


def sampled_planes(planes,rng):
    """Truncate at half maximum. Share each draw across distances of one laser."""
    offsets = {}
    sampled = []
    for p in planes:
        if not p.fwhm:
            sampled.append(p)
            continue
        key = p.nm,p.fwhm
        if key not in offsets:
            sigma = p.fwhm/np.sqrt(8*np.log(2))
            while True:
                delta = rng.normal(0.,sigma)
                if abs(delta)<=p.fwhm/2:
                    offsets[key] = delta
                    break
        sampled.append(replace(p,nm=p.nm+offsets[key],fwhm=0.))
    return sampled


def spectrum(p):
    """Nine-node composite Simpson rule for the truncated Gaussian power spectrum."""
    if not p.fwhm:
        return [(p,1.)]
    x = np.linspace(-.5,.5,9)
    weights = np.exp(-4*np.log(2)*x*x)*[1,4,2,4,2,4,2,4,1]
    return [(replace(p,nm=float(p.nm+p.fwhm*t),fwhm=0.),float(w))
            for t,w in zip(x,weights/weights.sum())]


def spectral_intensity(height,pitch,p,cancel=None):
    result = None
    for q,w in spectrum(p):
        if cancel and cancel.is_set():
            raise ValueError("已停止模拟。")
        field = illumination(height.shape,pitch,q)*phasor(height*q.scale)
        intensity = abs(propagate(field,kernel(height.shape,pitch,q)))**2
        if result is None:
            result = intensity*w
        else:
            result += intensity*w
    return result


def phasor(angle):
    """Unit complex field. Some Windows compatibility runtimes lack cexp."""
    if sys.platform == "win32":
        result = np.empty_like(angle, dtype=np.result_type(angle, np.complex64))
        np.cos(angle, out=result.real)
        np.sin(angle, out=result.imag)
        return result
    return np.exp(1j*angle)


def illumination(shape,pitch,plane):
    """Unit amplitude, endpoint-inclusive coordinates as in the point-source notebook."""
    if plane.source_mm is None:
        return 1.
    y,x = (np.linspace(-n*pitch/2,n*pitch/2,n)**2 for n in shape)
    z = plane.source_mm*1000
    # Remove constant piston. Rationalization avoids loss of precision at large d1.
    rr = y[:,None]+x
    opd = rr/(np.sqrt(rr+z*z)+z)
    return phasor((2*np.pi*1000/plane.nm)*opd)


class Ideal:
    """One shared 650 nm phase map, converted into equivalent relief."""
    def __init__(self,shape,pitch,index=None):
        if not np.isfinite(pitch) or pitch<=0:
            raise ValueError("曝光 pitch 必须为正。")
        self.shape,self.pitch = tuple(shape),pitch
        self.base = Plane(650,0,index).scale

    def height(self,phase):
        return phase/self.base


def method(shape,pitch,plane):
    wave = plane.nm*.001
    critical = 2*min(shape)*pitch**2/wave*np.sqrt(max(0,1-(wave/(2*pitch))**2))
    return "RSC" if abs(plane.mm)*1000>critical else "ASM"


def kernel(shape,pitch,plane):
    """Unshifted frequency kernel matching wave_propagation.py, with rectangular support."""
    ny,nx = [n+2*((n+1)//2) for n in shape]
    wave,z = plane.nm*.001,plane.mm*1000
    k = 2*np.pi/wave
    rsc = method(shape,pitch,plane)=="RSC"
    def axis(n):
        if rsc:
            # Preserve the reference implementation's linspace endpoints.
            return np.linspace(-n*pitch/2,n*pitch/2-pitch/n,n)**2
        return (2*np.pi*fft.fftfreq(n,pitch))**2
    x,y = axis(nx),axis(ny)
    result = np.empty((ny,nx),np.complex64 if max(shape)>=1024 else np.complex128)
    for start in range(0,ny,128):
        block = slice(start,start+128)
        rr = y[block,None]+x
        if rsc:
            r = np.sqrt(rr+z*z)
            ik = 1j*np.sign(z)*k
            result[block] = abs(z)/(2*np.pi*r*r)*(1/r-ik)*phasor(ik.imag*r)
        else:
            result[block] = phasor(z*np.sqrt(np.maximum(k*k-rr,0)))
    if rsc:
        result = fft.fft2(fft.fftshift(result),overwrite_x=True)
        norm = abs(result[0,0])
        if not np.isfinite(norm) or norm==0:
            raise ValueError("RSC 归一化失败，请检查传播参数。")
        result /= norm
    return result


def propagate(field,H,adjoint=False):
    # Centered crop and zero extension are each other's adjoints.
    y,x = [(n+1)//2 for n in field.shape]
    padded = np.pad(field.astype(H.dtype,copy=False),((y,y),(x,x)))
    spectrum = fft.fft2(padded,overwrite_x=True)
    if adjoint:
        for i in range(0,len(H),128):
            spectrum[i:i+128] *= H[i:i+128].conj()
    else:
        spectrum *= H
    return fft.ifft2(spectrum,overwrite_x=True)[y:-y,x:-x].copy()


def exposure_factor(pitch, exposure_pitch=None):
    """An integer replication preserves both the design pixels and the field size."""
    if not np.isfinite(pitch) or pitch<=0:
        raise ValueError("设计 pitch 必须为正。")
    if exposure_pitch is None:
        return 1
    if not np.isfinite(exposure_pitch) or exposure_pitch<=0:
        raise ValueError("加工 pitch 必须为正。")
    ratio=pitch/exposure_pitch
    if not np.isfinite(ratio) or ratio<1 or not np.isclose(ratio,round(ratio),rtol=1e-9):
        raise ValueError("设计 pitch 必须是加工 pitch 的正整数倍，例如 1 → 0.5 μm。")
    return round(ratio)


class Process:
    def __init__(self,gt_file,lp_file,shape,pitch,*,exposure_pitch=None):
        if not np.isfinite(pitch) or pitch<=0:
            raise ValueError("曝光 pitch 必须为正。")
        self.shape,self.pitch = tuple(shape),pitch
        self.exposure_pitch = pitch/exposure_factor(pitch,exposure_pitch)
        from converter import GTModel, load_lp
        self.gt = g = GTModel(gt_file)
        lp = load_lp(lp_file)
        if lp.gt_id and lp.gt_id!=g.gt_id:
            raise ValueError("GT 与 LP 模型不配套。")
        if lp.pattern_id and g.pattern_id and g.pattern_id!=lp.pattern_id:
            raise ValueError("标定图案不匹配。")
        for m in (g,lp):
            if m.pixel_um is not None and not np.isclose(self.exposure_pitch,m.pixel_um):
                raise ValueError(f"加工 pitch 与标定曝光像素 {m.pixel_um:g} μm 不符。请检查加工间距。")
        self.cutoff = lp.f_max
        # Same response, DC and out-of-band policy as phase conversion.
        _,response,band = lp._prepare(np.zeros(shape,np.float32),pitch)
        response[~band] = 0.
        self.response = response

    def filter(self,dose):
        return fft.irfft2(fft.rfft2(dose)*self.response,s=self.shape)

    def height(self,dose):
        return self.gt.max_depth_um-self.gt.dose_to_depth(self.filter(dose))

    def slope(self,x,depth):
        g = self.gt
        c = g.forward_coeff
        if g.forward_kind in ("logsoftplus","softplus"):
            a,k,h,d = c[:4]
            t = k*(x-h)
            slope = a*k*expit(t)
            if g.forward_kind=="logsoftplus":
                slope *= c[4]/(1+c[4]*np.logaddexp(0,t))
        else:
            slope = np.polyval(np.polyder(c),x)
        lo,hi = g.dose_limits
        active = (x>=lo)&(x<=hi)
        if g.mode!="polynomial":
            active &= depth>0
        return np.where(active,slope,0.)


def objective(process,dose,planes,targets,operators,gradient=True,criterion=Loss(),snapshot=None):
    """Equal-weight plane loss with an adjoint derivative for gray levels or phase."""
    if not planes or len(planes)!=len(targets) or len(operators)!=len(planes):
        raise ValueError("每个观测面需提供一张目标强度图。")
    if isinstance(process,Ideal):
        height = process.height(dose)
    else:
        x = process.filter(dose)
        depth = process.gt.dose_to_depth(x)
        height = process.gt.max_depth_um-depth
    if snapshot is not None:
        snapshot(height)
    if gradient:
        grad = np.zeros_like(height)
    loss = 0.
    for plane,target,saved in zip(planes,targets,operators):
        if isinstance(saved,tuple):
            H,source = saved
        else:
            H = saved if saved is not None else kernel(process.shape,process.pitch,plane)
            source = illumination(process.shape,process.pitch,plane)
        field = source*phasor(height*plane.scale)
        out = propagate(field,H)
        value,error = criterion.numpy(abs(out)**2,target,gradient)
        loss += value
        if gradient:
            back = propagate(out*error,H,True)
            grad += 2*plane.scale*(field.conj()*back).imag/dose.size
        del H,field,out,error
        if gradient:
            del back
    if not np.isfinite(loss):
        raise ValueError("光强计算溢出，请核对输入。")
    derivative = None
    if gradient:
        if isinstance(process,Ideal):
            derivative = grad/(process.base*len(planes))
        else:
            derivative = -process.filter(grad*process.slope(x,depth))/len(planes)
    return loss/len(planes),derivative



def height_window(proc,bounds):
    if bounds is None:
        return None
    if isinstance(proc,Ideal):
        raise ValueError("高度约束需要实测 GT / LP 直写模式。")
    low,high=map(float,bounds)
    if not (np.isfinite([low,high]).all() and 0<=low<high):
        raise ValueError("高度范围需满足 0 ≤ 最低高度 < 最高高度。")
    g=proc.gt
    x=np.arange(256,dtype=float)
    y=g.max_depth_um-g.dose_to_depth(x)
    valid=np.flatnonzero((y>=low)&(y<=high))
    if not valid.size or not np.all(np.isfinite(y)) or np.any(np.diff(y)>1e-9):
        raise ValueError("GT 曲线需单调，且指定高度范围内要有可用整数灰度。")
    return int(valid[0]),int(valid[-1])


def height_report(height,bounds):
    low,high=bounds
    if not np.isfinite(height).all():
        raise ValueError("预测高度包含非有限数值。")
    n=int(np.count_nonzero((height<low)|(height>high)))
    a,b=float(height.min()),float(height.max())
    return dict(actual_height_um=[a,b],height_passed=n==0,outside_pixels=n,
                outside_fraction=n/height.size,below_um=max(0.,low-a),above_um=max(0.,b-high))


def optimize(process,initial,planes,targets,steps,rate,cancel=None,progress=None,criterion=Loss(),monitor=None,interval=5,height_bounds=None):
    """Projected Adam. Return the parameters after exactly steps updates."""
    if steps<1 or not np.isfinite(rate) or rate<=0:
        raise ValueError("优化迭代次数和学习率必须为正。")
    if interval<1:
        raise ValueError("相位预览间隔须至少为 1 步。")
    scale = Plane(650,0,planes[0].index).scale
    window=height_window(process,height_bounds)
    dose = initial.astype(float)
    if window is not None:
        np.clip(dose,*window,out=dose)
    jitter = any(p.fwhm for p in planes)
    rng = np.random.default_rng(1227)
    cache = dose.size*len(planes)<=2_000_000
    ideal = isinstance(process,Ideal)
    ops = [(kernel(dose.shape,process.pitch,p),illumination(dose.shape,process.pitch,p))
           if cache and not p.fwhm else None for p in planes]
    eps = 1e-8 if ideal else 1e-12
    m,v = 0.,0.
    history = []
    from pyramid import penalty,stages,resize,smooth
    shape=dose.shape
    plan=stages(shape,steps,criterion.multiscale)
    from losses import batches
    for i,ids in enumerate(batches(len(planes),criterion,steps)):
        if cancel and cancel.is_set():
            raise ValueError("已停止优化。")
        if i in plan:
            level=plan[i]
            dose=resize(dose,level)
            stage_targets=[smooth(a,level) for a in targets]
            m,v,start=0.,0.,i
        frame = []
        capture = monitor is not None and (i%interval==0 or i==steps)
        active = sampled_planes(planes,rng) if jitter else planes
        def inspect_height(h):
            if capture:
                frame.append(sample_phase(h,scale))
        score,grad = objective(process,resize(dose,shape),[active[j] for j in ids],
                               [stage_targets[j] for j in ids],[ops[j] for j in ids],i<steps,criterion,inspect_height)
        if criterion.smooth_weight:
            cost,g=penalty(resize(dose,shape),window,criterion.smooth_weight,True)
            score+=cost
            if i<steps:
                grad+=g
        if monitor:
            monitor(i,float(score),frame[0] if frame else None)
        history.append(float(score))
        if progress:
            status = "抽样 " + " / ".join(f"{nm:.2f}" for nm in dict.fromkeys(p.nm for p in active)) + " nm" if jitter else "导出最后一步"
            progress(f"迭代 {i}/{steps}    {criterion.mode} {score:.6g}    {status}")
        if i==steps:
            break
        grad=resize(grad,level,adjoint=True)
        m,v = .9*m+.1*grad,.999*v+.001*grad**2
        dose -= rate*(m/(1-.9**(i-start+1)))/(np.sqrt(v/(1-.999**(i-start+1)))+eps)
        if ideal:
            np.remainder(dose,2*np.pi,out=dose)
        else:
            np.clip(dose,*(window or (0,255)),out=dose)
    return dose,history
