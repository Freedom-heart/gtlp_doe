"""Rank interpolation on the current measured samples, independently of approval."""
from dataclasses import dataclass
import warnings

import numpy as np
from scipy.optimize import OptimizeWarning
from fitting import GT_TYPES, LP_TYPES, gt_curves, lp_curve


@dataclass
class Score:
    name: str
    rmse: float = np.nan
    r2: float = np.nan
    validation: float = np.nan
    status: str = "可用"


def evaluate(gt, data, mask, name):
    if gt:
        curves,limits = gt_curves(data,mask,name,"pchip")
        c = curves[0]
        domain = limits[0]
    else:
        c = lp_curve(data,mask,name)
        domain = (0,c.x[-1])
    y = c.fn(np.linspace(*domain,4097))
    if not np.isfinite(y).all():
        issue = "非有限值"
    elif gt:
        issue = "回折" if np.any(np.diff(y)<0) else ("负深度" if y.min() < -1e-8 else "")
    elif y.min()<=0 or y.max()>1+1e-8:
        issue = "超出范围"
    else:
        issue = "局部上升" if np.any(np.diff(y)>1e-8) else ""
    return c,issue


def compare(kind,data,mask):
    """Use interior holdouts only. Never remove an endpoint or MTF reference."""
    gt = kind=="GT"
    if gt:
        x,y = data["raw_dose"],data["raw_depth"]
    else:
        x,y = 1/data["all_periods_um"],data["all_mod"]
    ids = np.flatnonzero(mask)
    ids = ids[np.argsort(x[ids])]
    hold = ids[1:-1]
    if not gt and len(ids):
        anchor = ids[np.argmax(y[ids])]
        hold = hold[hold!=anchor]
        if y[anchor]>0:
            y = y/y[anchor]
    if len(hold)>33:
        hold = hold[np.linspace(0,len(hold)-1,33,dtype=int)]
    scores = []
    for name in GT_TYPES if gt else LP_TYPES:
        score = Score(name)
        scores.append(score)
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore",OptimizeWarning)
                curve,issue = evaluate(gt,data,mask,name)
                err = curve.fn(x[ids])-y[ids]
                score.rmse = np.sqrt(np.mean(err**2))
                if np.var(y[ids])>0:
                    score.r2 = 1-np.mean(err**2)/np.var(y[ids])
                if issue:
                    score.status = issue
                    continue
                if not len(hold):
                    score.status = "无内部点"
                    continue
                residuals = []
                for i in hold:
                    keep = mask.copy()
                    keep[i] = False
                    candidate,issue = evaluate(gt,data,keep,name)
                    if issue:
                        score.status = "留点"+issue
                        break
                    residuals.append(candidate.fn(x[i])-y[i])
                else:
                    score.validation = np.sqrt(np.mean(np.square(residuals)))
        except (ValueError,RuntimeError,FloatingPointError,OverflowError,np.linalg.LinAlgError):
            score.status = "拟合失败" if np.isnan(score.rmse) else "留点失败"
    scores.sort(key=lambda r:r.validation if np.isfinite(r.validation) else np.inf)
    valid = [s for s in scores if np.isfinite(s.validation)]
    best = None
    if valid:
        best = valid[0]
        if gt and best.name=="linear":
            best = next((s for s in valid if s.name!="linear" and
                         s.validation<=1.05*best.validation+1e-12),best)
    return scores,best,len(hold)


def description(curve):
    """Show the fitted coefficients in the basis actually evaluated."""
    name,c = curve.name,curve.coeff
    if name=="inverse":
        return "沿正向曲线反求，无第二组系数"
    if name in ("pchip","linear"):
        x,y = np.split(c,2)
        if name=="linear":
            return "分段线性插值，节点 (x, y)\n"+"\n".join(f"{a:.10g}   {b:.10g}" for a,b in zip(x,y))
        lines = ["pchip    t = x − 左端点，y = a t³ + b t² + c t + d    下列各段依次为 a, b, c, d"]
        for a,b,v in zip(x,x[1:],curve.fn.c.T):
            lines.append(f"[{a:.7g}, {b:.7g}]   "+"   ".join(f"{k:.9g}" for k in v))
        return "\n".join(lines)
    if name.startswith("poly") or name=="bernstein5":
        return f"{name}    y = Σ cᵢ xⁱ\n"+"   ".join(f"c{i} = {v:.10g}" for i,v in enumerate(c[::-1]))
    formula = dict(gaussian="exp(−a x²)",lorentz="1 / (1 + a x²)",lorentz2="(1 + a x²)^(−b)",
                   exp1="a exp(b x)",exp2="a exp(b x) + c exp(d x)",power1="a x^b",power2="a x^b + c")
    return f"{name}    y = {formula[name]}\n"+"    ".join(f"{k} = {v:.10g}" for k,v in zip("abcd",c))
