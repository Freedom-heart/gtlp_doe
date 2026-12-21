"""Numeric curve definitions shared by calibration, MAT reload and phase conversion."""
from dataclasses import dataclass

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.optimize import curve_fit, nnls

GT_TYPES = ("pchip", "bernstein5", "linear") + tuple(f"poly{i}" for i in (5,6,7,8,2,3,4))
LP_TYPES = ("lorentz2", "gaussian", "lorentz", "pchip", "linear",
            "exp2", "exp1", "power1", "power2", "poly2", "poly3", "poly5")
SIZES = dict(bernstein5=6, gaussian=1, lorentz=1, lorentz2=2, exp1=2, exp2=4, power1=2, power2=3,
             **{f"poly{i}": i+1 for i in range(2,9)})


def function(kind, coeff):
    c = np.atleast_1d(np.asarray(coeff, float)).ravel()
    if not np.isfinite(c).all():
        raise ValueError("模型系数非有限。")
    if kind in ("linear", "pchip"):
        x,y = np.split(c, 2)
        if x.size < 2 or np.any(np.diff(x)<=0):
            raise ValueError("插值节点须严格递增。")
        return PchipInterpolator(x,y) if kind=="pchip" else lambda v: np.interp(v,x,y)
    if len(c) != SIZES.get(kind):
        raise ValueError(f"不支持的模型或系数长度不符 {kind}")
    if kind.startswith("poly") or kind=="bernstein5":
        return lambda x: np.polyval(c,x)
    if kind=="gaussian":
        return lambda x: np.exp(-c[0]*x*x)
    if kind.startswith("lorentz"):
        return lambda x: (1+c[0]*x*x)**(-c[1] if len(c)==2 else -1.)
    if kind.startswith("exp"):
        return lambda x: sum(a*np.exp(b*x) for a,b in c.reshape(-1,2))
    return lambda x: c[0]*np.power(x,c[1]) + (c[2] if len(c)==3 else 0.)


def mtf_function(kind, coeff, first):
    # A bounded continuation also permits the two singular power families.
    fn = function(kind,coeff)
    anchor = fn(first)
    def response(x):
        x = np.asarray(x, float)
        return np.where(x < first, 1+(anchor-1)*x/first, fn(np.maximum(first,x)))
    return fn if kind in ("gaussian","lorentz","lorentz2","pchip","linear") else response


def bernstein(x,y):
    """Monotone quintic, fixed endpoints. Convert Bernstein basis to ordinary coefficients."""
    from math import comb
    from numpy.polynomial import Polynomial
    t = Polynomial([-x[0],1])/(x[-1]-x[0])
    basis = [comb(5,i)*t**i*(1-t)**(5-i) for i in range(6)]
    # Nonnegative increments with a common scale enforce monotonicity.
    matrix = np.column_stack([sum(basis[i:])(x) for i in range(1,6)])
    delta = nnls(matrix,y-y[0])[0]
    if not delta.sum():
        raise ValueError("无法拟合单调曲线。")
    control = y[0]+np.r_[0,delta.cumsum()]*(y[-1]-y[0])/delta.sum()
    return np.pad(sum(b*v for b,v in zip(basis,control)).coef,(0,6))[:6][::-1]


def coefficients(x,y,kind):
    if kind in ("linear","pchip"):
        return np.r_[x,y]
    if kind=="bernstein5":
        return bernstein(x,y)
    if len(x)<SIZES[kind]:
        raise ValueError(f"{kind} 至少需要 {SIZES[kind]} 个不同的点。")
    if kind.startswith("poly"):
        return np.polyfit(x,y,SIZES[kind]-1)
    starts = dict(exp1=[1,-3], exp2=[.5,-1,.5,-8], power1=[.1,-.5],
                  power2=[-1,1,1], gaussian=[12], lorentz=[25], lorentz2=[15,1.5])
    bounds = (0,np.inf) if kind.startswith(("gaussian","lorentz")) else (-np.inf,np.inf)
    def predict(t,*c):
        return function(kind,c)(t)
    with np.errstate(over="ignore", invalid="ignore"):
        return curve_fit(predict,x,y,p0=starts[kind],bounds=bounds,maxfev=10000)[0]


@dataclass
class Curve:
    name: str
    coeff: np.ndarray
    x: np.ndarray
    y: np.ndarray
    fn: object
    domain: object = None

    def metrics(self):
        err = self.y-self.fn(np.clip(self.x, *self.domain) if self.domain is not None else self.x)
        r2 = 1-np.sum(err**2)/max(1e-20,np.sum((self.y-self.y.mean())**2))
        return f"RMSE {np.sqrt(np.mean(err**2)):.5g}    R² {r2:.5f}"


def gt_nodes(x,y):
    pools = []
    for value in y:
        pools.append((value,1))
        while len(pools)>1 and pools[-2][0]>pools[-1][0]:
            b,n = pools.pop()
            a,m = pools.pop()
            pools.append(((a*m+b*n)/(m+n),m+n))
    smooth = np.maximum(0.,np.repeat(*zip(*pools)))
    depth,first,size = np.unique(smooth,return_index=True,return_counts=True)
    if len(depth)<3:
        raise ValueError("至少需要三个有效深度。")
    dose = (x[first]+x[first+size-1])/2
    dose[0],dose[-1] = x[0],x[-1]
    return dose,depth


def invert_forward(fn, bounds, linear_nodes=None):
    """Invert the accepted curve, including every knot, at <0.004 gray spacing."""
    if linear_nodes is not None:
        x,y = np.split(linear_nodes,2)
        if np.any(np.diff(y)<=0):
            raise ValueError("正向线性节点须严格递增。")
        return lambda depth: np.interp(depth,y,x)
    x = np.linspace(*bounds,65537)
    if isinstance(fn,PchipInterpolator):
        x = np.union1d(x,fn.x)
    y = fn(x)
    if not np.isfinite(y).all() or np.any(np.diff(y)<0) or y[-1]<=max(y[0],0):
        raise ValueError("正向模型回折或深度无效，无法同曲线反求。")
    return lambda depth: np.interp(depth,y,x)


def gt_curves(data,mask,forward,inverse):
    raw_x,raw_y = data['raw_dose'][mask],data['raw_depth'][mask]
    x,y = gt_nodes(raw_x,raw_y)
    curves = []
    for kind,u,v,rx,ry in [(forward,x,y,raw_x,raw_y),(inverse,y,x,raw_y,raw_x)]:
        if kind=="inverse" and curves:
            forward_fn = curves[0].fn
            bounds = x[[0,-1]]
            inverse_fn = invert_forward(forward_fn,bounds,curves[0].coeff if forward=="linear" else None)
            curves.append(Curve(kind,np.array([]),rx,ry,inverse_fn))
            return curves,(bounds,np.maximum(0.,forward_fn(bounds)))
        if kind not in GT_TYPES:
            raise ValueError("未知 GT 类型")
        # Fit polynomials to measured pairs. Shape-preserving curves pool noisy plateaus.
        c = coefficients(rx,ry,kind) if kind.startswith("poly") else coefficients(u,v,kind)
        fn = function(kind,c)
        curves.append(Curve(kind,c,rx,ry,fn))
    return curves, (x[[0,-1]],y[[0,-1]])


def lp_curve(data,mask,kind):
    if kind not in LP_TYPES or mask.sum()<2:
        raise ValueError("至少保留两个频率点。")
    x,y = 1/data["all_periods_um"][mask],data["all_mod"][mask]
    if np.any(y<=0) or not np.isfinite(y).all():
        raise ValueError("调制度无效，请检查波段。")
    order = np.argsort(x)
    x,y = x[order],y[order]/y.max()
    if kind in ("linear","pchip"):
        c = coefficients(np.r_[0,x],np.r_[1,y],kind)
    else:
        c = coefficients(x,y,kind)
    return Curve(kind,c,x,y,mtf_function(kind,c,x[0]))


def fit(kind,data,mask,names):
    """Build a preview. Never write files. Return issues so failed fits can still be inspected."""
    fields = {k:data[k] for k in ('pattern_id','pixel_um','gt_id') if k in data}
    errors,notes = [],[]
    if kind=="GT":
        curves,limits = gt_curves(data,mask,*names)
        model = {}
        for key,curve,bounds in zip(('dose','gt'),curves,limits):
            curve.domain = bounds
            a = curve.fn(np.linspace(*bounds,4097))
            if not np.isfinite(a).all() or np.any(np.diff(a)<-1e-9):
                errors.append(f"{key} 曲线存在回折，请调整范围或用 pchip。")
            if a.min() < -1e-8 or (key=="gt" and (a.max()>limits[0][1]+1e-8 or a.min()<limits[0][0]-1e-8)):
                notes.append(f"{key} 输出超界，将作限幅。")
            model.update({key+'_type':curve.name,key+'_coeff':curve.coeff,key+'_x':bounds,
                          key+'_y':curve.fn(bounds)})
        if names[1]=="inverse":
            del model["gt_coeff"]
        model['dep_max'] = max(0.,float(model['dose_y'][1]))
        if model['dep_max']<=0:
            errors.append("正向模型没有有效深度。")
        notes.append(f"灰度 {limits[0][0]:g}–{limits[0][1]:g}，深度 {limits[1][0]:.4g}–{limits[1][1]:.4g} μm")
        grid = np.linspace(*limits[1],501)
        back = curves[0].fn(np.clip(curves[1].fn(grid),*limits[0]))
        notes.append(f"深度往返 RMSE {1000*np.sqrt(np.mean((grid-back)**2)):.2f} nm")
        fields['gt_model'] = model
    else:
        c = lp_curve(data,mask,names[0])
        curves,limits = [c],[(0,c.x[-1])]
        a = c.fn(np.linspace(*limits[0],4097))
        if not np.isfinite(a).all() or np.any(a<=0):
            errors.append("MTF 含非正值或无效值，请换模型。")
        if np.any(np.diff(a)>1e-8):
            notes.append("MTF 局部上升，请核对频点。")
        if a.max()>1+1e-8:
            notes.append("MTF 超过 1，转换时上限为 1。")
        notes.append(f"有效上限 {c.x[-1]:.4g} μm⁻¹")
        fields['lp_model'] = dict(fit_type=c.name,mtf_coeff=c.coeff,f_max=c.x[-1],f_min=c.x[0])
    return fields,curves,limits,errors,notes
