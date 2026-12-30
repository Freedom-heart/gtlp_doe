"""Shared intensity objectives. No eval, code execution or dynamic imports."""
import ast
from dataclasses import dataclass
from functools import lru_cache

import numpy as np


PSF = "PSF 相关性与能量"
PRESETS = {PSF:"1 - cosine(I,T) - 0.15 log(mean(I*T) + 1e-9)", "MSE":"mse", "RRMSD":"rrmsd", "目标区域能量":"(energy - goal)**2",
           "自定义":"rrmsd + 0.5 * (energy - goal)**2"}
VARIABLES = {"mse","rrmsd","energy","total","goal"}


@lru_cache(maxsize=128)
def formula(text):
    if not text or len(text)>200:
        raise ValueError("损失公式需包含 1～200 个字符。")
    try:
        tree = ast.parse(text,mode="eval").body
    except (SyntaxError,ValueError):
        raise ValueError("损失公式有误，请检查变量、运算符和括号。") from None
    names = set()
    def validate(n):
        if isinstance(n,ast.Name) and n.id in VARIABLES:
            names.add(n.id)
        elif isinstance(n,ast.Constant) and type(n.value) in (int,float) and abs(n.value)<=1e6:
            return
        elif isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.USub,ast.UAdd)):
            validate(n.operand)
        elif isinstance(n,ast.BinOp) and isinstance(n.op,(ast.Add,ast.Sub,ast.Mult,ast.Div,ast.Pow)):
            validate(n.left)
            validate(n.right)
            if isinstance(n.op,ast.Pow) and not (isinstance(n.right,ast.Constant) and n.right.value==2):
                raise ValueError("只支持平方，请写成 **2。")
            if isinstance(n.op,ast.Div) and not (isinstance(n.right,ast.Constant) and n.right.value>=1e-10):
                raise ValueError("分母须为正数常量。")
        else:
            raise ValueError("公式仅支持 mse、rrmsd、energy、total、goal、数值、括号、+ - * / 和 **2。")
    validate(tree)
    if not names-{"goal"}:
        raise ValueError("损失公式至少应包含一个可优化指标。")
    return tree,frozenset(names)


def combine(node,values):
    """Same scalar arithmetic for torch autograd and the CPU chain rule."""
    if isinstance(node,ast.Constant):
        return float(node.value)
    if isinstance(node,ast.Name):
        return values[node.id]
    if isinstance(node,ast.UnaryOp):
        x = combine(node.operand,values)
        return -x if isinstance(node.op,ast.USub) else x
    a = combine(node.left,values)
    b = combine(node.right,values)
    if isinstance(node.op,ast.Add):
        return a+b
    if isinstance(node.op,ast.Sub):
        return a-b
    if isinstance(node.op,ast.Mult):
        return a*b
    if isinstance(node.op,ast.Div):
        return a*(1./b)
    return a*a


class _Scalar:
    """Partial derivatives w.r.t. MSE, masked energy, total energy."""
    def __init__(self,value,grad):
        self.value,self.grad = value,np.asarray(grad,dtype=float)

    def __add__(self,b):
        if isinstance(b,_Scalar):
            return _Scalar(self.value+b.value,self.grad+b.grad)
        return _Scalar(self.value+b,self.grad)
    __radd__ = __add__

    def __neg__(self):
        return _Scalar(-self.value,-self.grad)

    def __sub__(self,b):
        return self+(-b)

    def __rsub__(self,b):
        return (-self)+b

    def __mul__(self,b):
        if isinstance(b,_Scalar):
            return _Scalar(self.value*b.value,self.grad*b.value+b.grad*self.value)
        return _Scalar(self.value*b,self.grad*b)
    __rmul__ = __mul__


@dataclass(frozen=True)
class Loss:
    mode: str = "MSE"
    custom: str = PRESETS["自定义"]
    target_mean: float = .5
    goal: float = .5

    batch: int = 0
    seed: int = 1227
    helix: bool = False
    multiscale: bool = False
    smooth_weight: float = 0.
    rgb_profile: bool = False
    gs_passes: int = 17

    def __post_init__(self):
        if not np.isfinite(self.smooth_weight) or self.smooth_weight<0:
            raise ValueError("Dose 平滑权重应为有限非负值。")
        if type(self.batch) is not int or self.batch < 0 or type(self.seed) is not int or self.seed < 0:
            raise ValueError("抽样数量和种子应为非负整数。")
        if self.helix and self.mode != PSF:
            raise ValueError("双光斑预设需要 PSF 损失。")
        if self.mode not in PRESETS:
            raise ValueError("请选择受支持的损失函数。")
        if not np.isfinite(self.target_mean) or not 0<self.target_mean<=1:
            raise ValueError("目标图平均强度应大于 0 且不超过 1。")
        if not 0<=self.goal<=1:
            raise ValueError("目标区域能量比例应在 0～1 之间。")
        if self.mode != PSF:
            formula(self.expression)

    @property
    def expression(self):
        return self.custom.strip() if self.mode=="自定义" else PRESETS[self.mode]

    @property
    def names(self):
        return frozenset() if self.mode==PSF else formula(self.expression)[1]

    def numpy(self,intensity,target,gradient=True,metrics=False):
        """Return loss and N*dL/dI. RRMSD at an exact match uses zero subgradient."""
        delta = intensity-target
        mse = np.mean(delta**2)
        if self.mode=="MSE" and not metrics:
            return mse,2*delta if gradient else None
        norm = np.mean(target**2)
        if norm<=0:
            raise ValueError("目标强度不能全为 0。")
        rrmsd = np.sqrt(mse/norm)
        mask = target>target.mean()
        energy = np.mean(intensity*mask)
        total = intensity.mean()
        values = dict(mse=_Scalar(mse,[1,0,0]),
                      rrmsd=_Scalar(rrmsd,[.5/(norm*rrmsd) if rrmsd else 0,0,0]),
                      energy=_Scalar(energy,[0,1,0]),total=_Scalar(total,[0,0,1]),goal=self.goal)
        if self.mode==PSF:
            q = np.sum(intensity*target)
            r = np.sqrt(np.sum(intensity**2)*np.sum(target**2))
            den = r+1e-6
            n = intensity.size
            val = 1-q/den-.15*np.log(q/n+1e-9)
            if metrics:
                return dict(mse=float(mse),rrmsd=float(rrmsd),energy=float(energy),
                            total=float(total),loss=float(val))
            if not gradient:
                return val,None
            slope = -target*(n/den+.15/(q/n+1e-9))
            if r>0:
                slope += intensity*(n*q*np.sum(target**2)/r/den**2)
            return val,slope
        result = combine(formula(self.expression)[0],values)
        if metrics:
            return {k:float(v.value) for k,v in values.items() if k!="goal"} | {"loss":float(result.value)}
        a,b,c = result.grad
        return result.value,(2*a*delta+b*mask+c) if gradient else None

    def tensor(self,intensity,target,mask=None):
        if self.mode=="MSE":
            return (intensity-target).square().mean()
        if self.mode==PSF:
            q = (intensity*target).sum()
            return 1-q/(intensity.norm()*target.norm()+1e-6)-.15*(q/intensity.numel()+1e-9).log()
        values = {"goal":self.goal}
        if "mse" in self.names:
            values["mse"] = (intensity-target).square().mean()
        if "rrmsd" in self.names:
            values["rrmsd"] = (intensity-target).norm()/target.norm()
        if "energy" in self.names:
            if mask is None:
                mask = target>target.mean()
            values["energy"] = (intensity*mask).mean()
        if "total" in self.names:
            values["total"] = intensity.mean()
        return combine(formula(self.expression)[0],values)


def sample_phase(height,scale):
    """Fixed 0..2π scale. Transfer at most 192² bytes per preview."""
    stride = (max(height.shape)+191)//192
    sample = height[::stride,::stride]
    if not isinstance(sample,np.ndarray):
        sample = sample.detach().cpu().numpy()
    return np.floor((sample*scale/(2*np.pi)%1)*256).clip(0,255).astype(np.uint8)


def batches(count,criterion,steps):
    """Shuffle a deck, drawing across deck boundaries as in the DH experiment."""
    rng = np.random.default_rng(criterion.seed)
    deck = []
    for i in range(steps+1):
        if not 0<criterion.batch<count or i==steps:
            yield range(count)
            continue
        ids = []
        for _ in range(criterion.batch):
            if not deck:
                deck = list(rng.permutation(count))
            ids.append(int(deck.pop()))
        yield ids
