"""Coarse-to-fine variables on a fixed physical propagation grid."""
from functools import lru_cache
import numpy as np


def stages(shape,steps,enabled):
    shape=tuple(shape)
    if not enabled:
        return {0:shape}
    if steps<4 or min(shape)<8:
        raise ValueError("多尺度至少需要 4 步和 8×8 网格。")
    starts=[0,max(1,steps*15//100)]
    starts.extend([max(starts[1]+1,steps*30//100)])
    starts.append(max(starts[2]+1,steps//2))
    return {i:tuple(max(1,(v+d-1)//d) for v in shape)
            for i,d in zip(starts,(8,4,2,1))}


@lru_cache(maxsize=32)
def weights(n,m):
    """Area reduction or bilinear expansion with edge replication."""
    from scipy.sparse import csr_matrix
    if m<n:
        starts=np.arange(m)*n//m
        stops=((np.arange(1,m+1)*n+m-1)//m)
        r=np.repeat(np.arange(m),stops-starts)
        c=np.concatenate([np.arange(a,b) for a,b in zip(starts,stops)])
        return csr_matrix((1./(stops-starts)[r],(r,c)),shape=(m,n))
    p=np.clip((np.arange(m)+.5)*n/m-.5,0,n-1)
    j=p.astype(int)
    r=np.arange(m)
    return csr_matrix((np.r_[1-(p-j),p-j],(np.r_[r,r],np.r_[j,np.minimum(j+1,n-1)])),shape=(m,n))


@lru_cache(maxsize=32)
def _columns(n,m,device,dtype):
    """Transpose of half-pixel interpolation as a padded gather table."""
    import torch
    pos=np.clip((np.arange(m)+.5)*n/m-.5,0,n-1)
    left=pos.astype(int)
    index=np.r_[left,np.minimum(left+1,n-1)]
    coeff=np.r_[1-(pos-left),pos-left]
    order=np.argsort(index,kind='stable')
    counts=np.bincount(index,minlength=n)
    offsets=counts.cumsum()-counts
    columns=np.arange(counts.max())[None,:]
    valid=columns<counts[:,None]
    ids=order[np.where(valid,offsets[:,None]+columns,0)]
    return (torch.as_tensor((ids%m).ravel(),device=device),
            torch.as_tensor(np.where(valid,coeff[ids],0.),device=device,dtype=dtype))


def _reduce_last(g,n):
    import torch
    ids,coeff=_columns(n,g.shape[-1],g.device,g.dtype)
    block=torch.index_select(g.contiguous(),1,ids).reshape(len(g),*coeff.shape)
    return (block*coeff).sum(-1)


@lru_cache(maxsize=1)
def _fixed_bilinear():
    import torch
    class Expand(torch.autograd.Function):
        @staticmethod
        def forward(ctx,a,size):
            ctx.shape=a.shape
            return torch.nn.functional.interpolate(a[None,None],size=size,mode='bilinear',
                                                   align_corners=False)[0,0]

        @staticmethod
        def backward(ctx,g):
            # Gather in a fixed order. CUDA bilinear backward uses atomic adds.
            h,w=ctx.shape
            return _reduce_last(_reduce_last(g,w).T,h).T.contiguous(),None
    return Expand.apply


def resize(a,size,adjoint=False):
    if tuple(a.shape)==tuple(size):
        return a
    if isinstance(a,np.ndarray):
        u,v=[weights(m,n).T if adjoint else weights(n,m) for n,m in zip(a.shape,size)]
        return (v@(u@a).T).T
    from torch.nn import functional as F
    if a.shape[0]>size[0] or a.shape[1]>size[1]:
        return F.interpolate(a[None,None],size=size,mode="area")[0,0]
    if a.is_cuda and a.requires_grad:
        return _fixed_bilinear()(a,tuple(size))
    return F.interpolate(a[None,None],size=size,mode="bilinear",align_corners=False)[0,0]


def smooth(target,size):
    return resize(resize(target,size),target.shape)


def transition(x,size,optimizer):
    """Start new moments in the new basis, preserving the scheduled LR."""
    import torch
    y=torch.nn.Parameter(resize(x.detach(),size))
    optimizer.state.clear()
    optimizer.param_groups[0]["params"]=[y]
    return y


def penalty(a,window,weight,gradient=False):
    """Average squared first differences on the full design grid."""
    lo,hi=window or (0,255)
    factor=weight/(2*max(1,hi-lo)**2)
    dy=a[1:]-a[:-1]
    dx=a[:,1:]-a[:,:-1]
    val=factor*((dy*dy).mean()+(dx*dx).mean())
    if not gradient:
        return val
    g=np.zeros_like(a)
    dy*=2*factor/dy.size
    dx*=2*factor/dx.size
    g[1:]+=dy
    g[:-1]-=dy
    g[:,1:]+=dx
    g[:,:-1]-=dx
    return val,g


def regularize(x,shape,window,weight,backward):
    """Rebuild only interpolation, independent of the freed optical graph."""
    cost=penalty(resize(x,shape),window,weight)
    if backward:
        cost.backward()
    return cost.detach()
