"""Numeric curve definitions shared by calibration, MAT reload and phase conversion."""
from dataclasses import dataclass

import numpy as np
from scipy.optimize import curve_fit, least_squares, nnls

GT_TYPES = ("logsoftplus", "softplus", "bernstein5") + tuple(f"poly{i}" for i in range(1,9))
LP_TYPES = ("lorentz2", "gaussian", "lorentz", "exp1", "exp2", "poly2", "poly3", "poly5")
SIZES = dict(softplus=4, logsoftplus=5, bernstein5=6, gaussian=1, lorentz=1, lorentz2=2,
             exp1=2, exp2=4, **{f"poly{i}": i+1 for i in range(1,9)})


def function(kind, coeff):
    """One real analytic expression on the whole calibrated interval."""
    c = np.atleast_1d(np.asarray(coeff, float)).ravel()
    if len(c) != SIZES.get(kind) or not np.isfinite(c).all():
        raise ValueError(f"模型 {kind} 已移除或系数无效，请重新标定。")
    if kind.startswith("poly") or kind=="bernstein5":
        return lambda x: np.polyval(c,x)
    if kind in ("softplus","logsoftplus"):
        a,k,h,d = c[:4]
        if a<=0 or k<=0 or (kind=="logsoftplus" and c[4]<=0):
            raise ValueError("Softplus 的幅度、斜率及压缩系数须为正。")
        if kind=="softplus":
            return lambda x: a*np.logaddexp(0,k*(x-h))+d
        return lambda x: a*np.log1p(c[4]*np.logaddexp(0,k*(x-h)))+d
    if kind.startswith("exp"):
        return lambda x: sum(a*np.exp(b*x) for a,b in c.reshape(-1,2))
    if np.any(c<0):
        raise ValueError("MTF 衰减系数不能为负。")
    if kind=="gaussian":
        return lambda x: np.exp(-c[0]*x*x)
    return lambda x: (1+c[0]*x*x)**(-c[1] if len(c)==2 else -1.)


def softplus_fit(x,y,compressed):
    """Optimize the shape in normalized units, anchoring both measured endpoints."""
    span = x[-1]-x[0]
    t = (x-x[0])/span
    def params(p):
        k,h = p[:2]
        z = np.logaddexp(0,k*(t-h))
        if compressed:
            z = np.log1p(p[2]*z)
        a = (y[-1]-y[0])/(z[-1]-z[0])
        d = y[0]-a*z[0]
        return a*z+d,np.r_[a,k/span,x[0]+h*span,d,p[2:]]
    n = 3 if compressed else 2
    # Keep the transition resolvable in double precision, including its inverse.
    result = least_squares(lambda p:params(p)[0]-y,[22,.3,.04][:n],
                           bounds=([.2,-.5,.0001][:n],[50,.6,5][:n]))
    if not result.success:
        raise ValueError("Softplus 拟合未收敛。")
    return params(result.x)[1]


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
    # A small positive slope also at both endpoints keeps the inverse analytic.
    control = .9999*control + .0001*np.linspace(y[0],y[-1],6)
    return np.pad(sum(b*v for b,v in zip(basis,control)).coef,(0,6))[:6][::-1]


def coefficients(x,y,kind):
    if kind=="bernstein5":
        return bernstein(x,y)
    if kind in ("softplus","logsoftplus"):
        if len(x)<(5 if kind=="logsoftplus" else 4):
            raise ValueError("Softplus 的有效点不足。")
        return softplus_fit(x,y,kind=="logsoftplus")
    if len(x)<SIZES[kind]:
        raise ValueError(f"{kind} 至少需要 {SIZES[kind]} 个不同的点。")
    if kind.startswith("poly"):
        return np.polyfit(x,y,SIZES[kind]-1)
    starts = dict(gaussian=[12], lorentz=[25], lorentz2=[15,1.5])
    return curve_fit(lambda t,*c:function(kind,c)(t),x,y,p0=starts[kind],
                     bounds=(0,np.inf),maxfev=10000)[0]


def mtf_coefficients(x,y,kind):
    """Fit a single MTF with a fixed DC value of one, without a low-frequency splice."""
    if kind=="exp1":
        k, = curve_fit(lambda f,k:np.exp(-k*f),x,y,p0=[3],bounds=(0,np.inf))[0]
        return np.array([1.,-k])
    if kind=="exp2":
        if len(x)<3:
            raise ValueError("双指数至少需要三个有效频率点。")
        w,k,r = curve_fit(lambda f,w,k,r:w*np.exp(-k*f)+(1-w)*np.exp(-r*f),
                          x,y,p0=[.5,1,8],bounds=(0,[1,np.inf,np.inf]),maxfev=3000)[0]
        return np.array([w,-k,1-w,-r])
    if kind.startswith("poly"):
        # Decreasing Bernstein control values enforce 0 < MTF <= 1.
        from math import comb
        from numpy.polynomial import Polynomial
        degree = SIZES[kind]-1
        if len(x)<degree:
            raise ValueError(f"{kind} 至少需要 {degree} 个有效频率点。")
        t = Polynomial([0,1/x[-1]])
        basis = [comb(degree,i)*t**i*(1-t)**(degree-i) for i in range(degree+1)]
        matrix = np.column_stack([sum(basis[i:])(x) for i in range(1,degree+1)])
        delta = nnls(matrix,1-y)[0]
        delta /= max(1.,delta.sum()/(1-1e-6))
        control = 1-np.r_[0,delta.cumsum()]
        c = sum(b*v for b,v in zip(basis,control)).coef
        return np.pad(c,(0,degree+1-len(c)))[::-1]
    return coefficients(x,y,kind)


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


def gt_issue(kind,coeff,bounds):
    """Check all extrema of polynomial slope, including both boundaries."""
    if kind.startswith("poly") or kind=="bernstein5":
        slope = np.polyder(coeff)
        crit = np.roots(np.polyder(slope))
        inside = crit.real[(abs(crit.imag)<1e-8) & (crit.real>bounds[0]) & (crit.real<bounds[1])]
        if np.min(np.polyval(slope,np.r_[bounds,inside]))<=0:
            return "回折或斜率为零"
    if function(kind,coeff)(bounds[0]) < -1e-9:
        return "负深度"
    return ""


def invert_forward(kind,coeff,bounds):
    """Use the closed form when available. Solve strictly increasing polynomials directly."""
    issue = gt_issue(kind,coeff,bounds)
    if issue:
        raise ValueError(f"正向模型出现{issue}，请改用单调解析模型。")
    if kind in ("logsoftplus","softplus"):
        a,k,h,d = coeff[:4]
        def inverse(depth):
            z = (np.asarray(depth)-d)/a
            if kind=="logsoftplus":
                z = np.expm1(z)/coeff[4]
            return h + np.log(np.expm1(z))/k
        return inverse
    if kind=="poly1":
        return lambda depth: (depth-coeff[1])/coeff[0]
    def solve(depth):
        target = np.asarray(depth,dtype=float)
        result = np.empty_like(target)
        # Chunk the solve to bound temporary storage for 4000 x 4000 images.
        for start in range(0,target.size,262144):
            part = slice(start,start+262144)
            y = target.flat[part]
            lo,hi = bounds
            for _ in range(48):
                mid = (lo+hi)*.5
                below = np.polyval(coeff,mid)<y
                lo,hi = np.where(below,mid,lo),np.where(below,hi,mid)
            result.flat[part] = (lo+hi)*.5
        return result
    return solve


def gt_curve(data,mask,kind,reverse=False):
    if kind not in GT_TYPES:
        raise ValueError(f"不支持的 GT 模型 {kind}，请使用解析模型。")
    rx,ry = data['raw_dose'][mask],data['raw_depth'][mask]
    x,y = gt_nodes(rx,ry)
    if reverse:
        x,y,rx,ry = y,x,ry,rx
    c = coefficients(rx,ry,kind) if kind.startswith("poly") else coefficients(x,y,kind)
    return Curve(kind,c,rx,ry,function(kind,c),x[[0,-1]])


def gt_curves(data,mask,forward,inverse):
    c = gt_curve(data,mask,forward)
    if inverse=="inverse":
        fn = invert_forward(forward,c.coeff,c.domain)
        r = Curve(inverse,np.array([]),c.y,c.x,fn,c.fn(c.domain))
    else:
        r = gt_curve(data,mask,inverse,True)
    return [c,r],(c.domain,r.domain)


def lp_curve(data,mask,kind):
    if kind not in LP_TYPES:
        raise ValueError(f"不支持的 LP 模型 {kind}，请使用解析模型。")
    if mask.sum()<2:
        raise ValueError("至少保留两个频率点。")
    x,y = 1/data["all_periods_um"][mask],data["all_mod"][mask]
    if np.any(y<=0) or not np.isfinite(y).all():
        raise ValueError("调制度无效，请检查波段。")
    order = np.argsort(x)
    x,y = x[order],y[order]/y.max()
    c = mtf_coefficients(x,y,kind)
    return Curve(kind,c,x,y,function(kind,c))


def fit(kind,data,mask,names):
    """Build a preview. Never write files. Return issues so failed fits can still be inspected."""
    fields = {k:data[k] for k in ('pattern_id','pixel_um','gt_id') if k in data}
    errors,notes = [],[]
    if kind=="GT":
        curves,limits = gt_curves(data,mask,*names)
        model = {}
        for key,curve,bounds in zip(('dose','gt'),curves,limits):
            curve.domain = bounds
            if curve.name!="inverse":
                issue = gt_issue(curve.name,curve.coeff,bounds)
                if issue:
                    errors.append(f"{key} 模型出现{issue}，请调整范围或模型。")
            a = curve.fn(np.linspace(*bounds,4097))
            if not np.isfinite(a).all():
                errors.append(f"{key} 曲线存在非有限值。")
            if a.min() < -1e-8 or (key=="gt" and (a.max()>limits[0][1]+1e-8 or a.min()<limits[0][0]-1e-8)):
                errors.append(f"{key} 输出超界，请调整模型或范围。")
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
            errors.append("MTF 局部上升，请核对频点。")
        if a.max()>1+1e-8:
            errors.append("MTF 超过 1，请更换模型。")
        notes.append(f"有效上限 {c.x[-1]:.4g} μm⁻¹")
        fields['lp_model'] = dict(analytic=1,fit_type=c.name,mtf_coeff=c.coeff,f_max=c.x[-1],f_min=c.x[0])
    return fields,curves,limits,errors,notes
