"""Optional PyTorch interface. Only calibration constants and kernels are detached."""
import torch
from torch import nn
from torch.nn import functional as F
from optics import Process, kernel, illumination


class DirectWrite(nn.Module):
    """Input is continuous exposure in gray levels, output is physical height in µm."""
    def __init__(self,gt_file,lp_file,shape,pitch_um):
        super().__init__()
        process = Process(gt_file,lp_file,shape,pitch_um)
        gt = process.gt
        self.configure(process.shape,pitch_um,gt.forward_kind,gt.max_depth_um,
                       gt.dose_limits,gt.forward_coeff,process.response)

    @classmethod
    def from_response(cls,shape,pitch,model,response):
        layer = cls.__new__(cls)
        nn.Module.__init__(layer)
        layer.configure(shape,pitch,model["kind"],model["maximum"],model["limits"],
                        model["coeff"],response)
        return layer

    def configure(self,shape,pitch,kind,maximum,limits,coeff,response):
        self.shape,self.pitch = tuple(shape),pitch
        self.kind,self.maximum = kind,maximum
        self.lo,self.hi = map(float,limits)
        self.register_buffer("coeff",torch.tensor(coeff,dtype=torch.float64))
        self.register_buffer("mtf",torch.from_numpy(response))

    def forward(self,dose):
        if tuple(dose.shape[-2:])!=self.shape or not dose.is_floating_point():
            raise ValueError("请输入与标定仿真网格一致的浮点曝光灰度。")
        response = self.mtf.to(dose)
        x = torch.fft.irfft2(torch.fft.rfft2(dose)*response,s=self.shape).clamp(self.lo,self.hi)
        c = self.coeff.to(dose)
        if self.kind in ("logsoftplus","softplus"):
            a,k,h,d = c[:4]
            u = torch.logaddexp(x.new_zeros(()),k*(x-h))
            if self.kind=="logsoftplus":
                u = torch.log1p(c[4]*u)
            depth = a*u+d
        else:
            depth = c[0]
            for z in c[1:]:
                depth = depth*x+z
        if self.kind!='polynomial':
            depth = torch.relu(depth)
        return self.maximum-depth


class Observation(nn.Module):
    """One plane, including dispersion and the reference zero-padding convention."""
    def __init__(self,process,plane):
        super().__init__()
        self.scale = plane.scale
        self.shape = process.shape
        self.register_buffer("source",torch.as_tensor(illumination(process.shape,process.pitch,plane)))
        self.register_buffer("H",torch.from_numpy(kernel(process.shape,process.pitch,plane)))

    def forward(self,height):
        if tuple(height.shape[-2:])!=self.shape:
            raise ValueError("高度图尺寸与传播核不符。")
        y,x = [(n+1)//2 for n in self.shape]
        field = torch.exp(1j*self.scale*height)
        field = field*self.source.to(field)
        spectrum = torch.fft.fft2(F.pad(field,(x,x,y,y)))
        out = torch.fft.ifft2(spectrum*self.H.to(field))
        return out[...,y:-y,x:-x].abs().square()
