"""Host-key-pinned SSH optimization with exec and gateway terminal transports."""
import base64
from dataclasses import dataclass,field,asdict
import hashlib
import json
from pathlib import Path
import re
import shlex
import socket
import tempfile
import threading
import zipfile
from typing import Callable, Optional

import numpy as np
import paramiko
from optics import Ideal
from losses import Loss


@dataclass(frozen=True)
class Login:
    host: str
    port: int
    user: str
    password: str = field(default="",repr=False)
    fingerprint: str = ""
    python: str = "python3"
    device: str = "cuda:0"
    # Only consulted after a verified host reports partial authentication.
    continuation: Optional[Callable[[str], Optional[str]]] = field(default=None,repr=False,compare=False)
    transport: str = "auto"

    def __post_init__(self):
        if self.transport not in ("auto","exec","terminal"):
            raise ValueError("不支持该 SSH 通道。")
        if (not self.host or not self.user or not 1<=self.port<=65535 or
                any(c.isspace() for c in self.host+self.user)):
            raise ValueError("请检查主机名、端口和用户名。")
        if not re.fullmatch(r"(?:/(?:[\w.\-+]+/)*)?python(?:\d+(?:\.\d+)*)?",self.python):
            raise ValueError("请填 python3 或 Linux 上 Python 解释器的绝对路径。")
        if not re.fullmatch("cpu|cuda:[0-9]+",self.device):
            raise ValueError("设备请填 cuda:0、cuda:1 或 cpu。")


def parse_ssh(text):
    """Parse connection details only. Never pass a pasted command to a shell."""
    args = shlex.split(text)
    if not args or args.pop(0)!="ssh":
        raise ValueError("格式示例  ssh -p 2222 用户名@主机")
    user,host,port = "","",22
    while args:
        arg = args.pop(0)
        if arg in ("-p","-l") and args:
            value = args.pop(0)
            if arg=="-l":
                user = value
            else:
                port = int(value)
        elif arg.startswith("-p") and arg[2:].isdigit():
            port = int(arg[2:])
        elif arg.startswith("-") or host:
            raise ValueError("仅支持 ssh、-p、-l 和 用户名@主机，请移除其他参数。")
        else:
            host = arg
    if "@" in host:
        user,host = host.rsplit("@",1)
    return Login(host.strip("[]"),port,user)


def key_id(key):
    return "SHA256:"+base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip("=")


def _authenticate(tr,login):
    """Continue one explicitly requested password stage, never retry failures."""
    try:
        methods = tr.auth_password(login.user,login.password)
    except paramiko.BadAuthenticationType as exc:
        raise paramiko.AuthenticationException(
            "服务器未接受密码方式。请向平台确认允许的登录方式。") from exc
    except paramiko.AuthenticationException as exc:
        raise paramiko.AuthenticationException(
            "SSH 首次认证未通过。请检查完整用户名、密码、实例状态及登录策略。") from exc
    if tr.is_authenticated():
        return
    if not tr.is_active() or not methods:
        raise ConnectionError("SSH 在认证完成前断开，请检查实例状态和网关连接。")
    allowed = ", ".join(m for m in methods if m in ("password","publickey","keyboard-interactive"))
    detail = f"SSH 仅部分认证成功（partial success）。后续方式为 {allowed or '其他方式'}。"
    if "password" not in methods or login.continuation is None:
        raise paramiko.AuthenticationException(detail+" 请向平台确认下一阶段的认证要求。")
    answer = login.continuation(
        f"{login.user}@{login.host}  端口 {login.port}\n{detail}\n"
        "仅在平台明确要求后续口令时输入。若只提供了一份密码，请取消并向平台确认。")
    if not answer:
        raise InterruptedError("已取消后续认证，未再次发送密码。")
    if not tr.is_active():
        raise ConnectionError("等待后续认证时连接已断开。请检查实例状态或登录超时。")
    try:
        remaining = tr.auth_password(login.user,answer,fallback=False)
    except paramiko.AuthenticationException as exc:
        raise paramiko.AuthenticationException("后续口令认证未通过，已停止。请向平台确认登录要求。") from exc
    if tr.is_authenticated():
        return
    if remaining and tr.is_active():
        raise paramiko.AuthenticationException(
            "连续两次 partial success，仍未完成认证。已停止，未发送第三次密码。"
            "请向平台核实账号、实例状态、网关和实例各自的认证要求。")
    raise ConnectionError("后续认证时 SSH 连接已断开。")


def connect(login,inspect=False):
    try:
        sock = socket.create_connection((login.host,login.port),timeout=12)
    except ConnectionRefusedError as exc:
        raise ConnectionRefusedError("SSH 端口拒绝连接，尚未认证。请核对实例、地址、端口和来源 IP 规则。") from exc
    tr = paramiko.Transport(sock)
    try:
        tr.start_client(timeout=15)
        fingerprint = key_id(tr.get_remote_server_key())
        if inspect:
            tr.close()
            return fingerprint
        if fingerprint!=login.fingerprint.strip():
            raise ValueError("SSH 主机指纹不匹配，未发送密码。请先独立核对服务器公钥指纹。")
        if not login.password:
            raise ValueError("请输入 SSH 密码。")
        tr.auth_timeout = 20
        _authenticate(tr,login)
        tr.set_keepalive(15)
        return tr
    except EOFError as exc:
        tr.close()
        raise ConnectionError("SSH 网关在建立会话前断开，请核对实例是否运行、用户名和当前登录信息。") from exc
    except Exception:
        tr.close()
        raise


# stdin contains only the length-bounded job archive. stdout is a progress stream
# followed by one fixed-shape array. No shell interpolation of host/user/password.
_BOOT = """
import os,sys,tempfile,zipfile,runpy
import torch,numpy,scipy
if sys.argv[1].startswith('cuda:') and int(sys.argv[1].split(':')[1])>=torch.cuda.device_count():
    raise RuntimeError('CUDA unavailable, check GPU index and CUDA_VISIBLE_DEVICES')
device=torch.device(sys.argv[1])
if device.type=='cuda':
    if not torch.cuda.is_available() or device.index>=torch.cuda.device_count():
        raise RuntimeError('CUDA unavailable, check PyTorch build, GPU and CUDA_VISIBLE_DEVICES')
    torch.cuda.set_device(device)
x=torch.ones((32,32),device=device,requires_grad=True)
torch.fft.fft2(x).abs().square().mean().backward()
assert torch.isfinite(x.grad).all()
print('READY',torch.__version__,torch.cuda.get_device_name(device) if device.type=='cuda' else 'CPU',sys.executable,flush=True)
size=int(sys.argv[2])
if size:
    with tempfile.TemporaryDirectory(prefix='gtlp-') as root:
        os.chdir(root)
        with tempfile.TemporaryFile() as fp:
            while size:
                block=sys.stdin.buffer.read(min(size,262144))
                if not block: raise EOFError('upload cancelled')
                fp.write(block)
                size-=len(block)
            with zipfile.ZipFile(fp) as z:
                z.extractall('.')
        sys.path.insert(0,root)
        runpy.run_path('gpu_worker.py',run_name='__main__')
"""


def package(fp,proc,initial,planes,targets,steps,rate,criterion=Loss(),interval=0,height_bounds=None):
    if not planes or (not criterion.helix and len(planes)!=len(targets)):
        raise ValueError("每个观测面需提供一张目标强度图。")
    from optics import height_window
    job = dict(window=height_window(proc,height_bounds),pitch=proc.pitch,criterion=asdict(criterion),preview_every=interval,planes=[asdict(p) for p in planes],steps=steps,rate=rate)
    if criterion.helix:
        if np.isscalar(initial):
            job["start_gray"]=float(initial)
    elif initial is None:
        from converter import convert_array
        p=planes[0]
        angles=np.linspace(0,2*np.pi,81,dtype=np.float32).reshape(1,-1)
        job["rgb_lut"]=convert_array(proc.gt,angles,"phase",p.nm,p.n,1.).ravel().tolist()
    with zipfile.ZipFile(fp,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
        def add(name,data):
            with archive.open(name,"w",force_zip64=True) as out:
                np.save(out,data,allow_pickle=False)
        for name in ("gpu_worker.py","torch_process.py","optics.py","losses.py","pyramid.py"):
            archive.write(Path(__file__).with_name(name),name)
        if not isinstance(proc,Ideal):
            gt = proc.gt
            job["gt"] = dict(kind=gt.forward_kind,maximum=gt.max_depth_um,
                             limits=list(map(float,gt.dose_limits)),coeff=gt.forward_coeff.tolist())
            add("response.npy",proc.response.astype("float32"))
        archive.writestr("job.json",json.dumps(job))
        if criterion.helix:
            archive.write(Path(__file__).with_name("helix.py"),"helix.py")
        if criterion.helix or criterion.rgb_profile or initial is None:
            archive.write(Path(__file__).with_name("rgb_solver.py"),"rgb_solver.py")
        if initial is not None and not np.isscalar(initial):
            add("start.npy",initial)
        for i,target in enumerate(targets):
            add(f"t{i}.npy",target.astype("float32"))
            if "energy" in criterion.names:
                add(f"mask{i}.npy",target>target.mean())
    size = fp.tell()
    fp.seek(0)
    return size


def validate_result(data,shape,ideal):
    if len(data)!=int(np.prod(shape))*4:
        raise ValueError("远端结果长度不符。")
    result = np.frombuffer(data,"<f4").reshape(shape)
    limit = 2*np.pi+1e-6 if ideal else 255
    if not np.isfinite(result).all() or result.min()<0 or result.max()>limit:
        raise ValueError("远端返回的相位或曝光灰度无效。")
    return result


def update(info,i,steps,value,mode,frame,monitor,progress,jitter):
    if monitor:
        monitor(i,value,frame)
    if progress:
        suffix = "波长抽样 · 导出最后一步" if jitter else "导出最后一步"
        progress(f"{info} · {i}/{steps} · {mode} {value:.6g} · {suffix}")


def python_command(login,*args):
    if login.python!="python3":
        return shlex.join([login.python,*args])
    # Non-interactive SSH sessions often do not inherit the Conda PATH.
    script = ('for py in "$HOME/gtlp-gpu/bin/python" python3 "$HOME/miniconda3/bin/python" '
              '"/opt/conda/bin/python" "$HOME/anaconda3/bin/python" python; do '
              'if command -v "$py" >/dev/null 2>&1 && "$py" -c '
              '"import importlib.util as u,sys;sys.exit(not all(u.find_spec(n) for n in (\'torch\',\'numpy\',\'scipy\')))" '
              '</dev/null >/dev/null 2>&1; then exec "$py" "$@"; fi; done; '
              'echo "No Python with torch, numpy, scipy. Set Python absolute path." >&2; exit 127')
    return shlex.join(["sh","-c",script,"gtlp",*args])


def use_terminal(login):
    if login.transport!="auto":
        return login.transport=="terminal"
    return login.host.rstrip(".").lower().endswith(".paratera.com")


def exchange(login,fp=None,size=0,shape=None,ideal=False,steps=0,cancel=None,progress=None,monitor=None,mode="MSE",jitter=False):
    if cancel and cancel.is_set():
        raise InterruptedError("已取消远端任务。")
    tr = connect(login)
    done = threading.Event()
    def watch():
        while not done.wait(.25):
            if cancel.is_set():
                tr.close()
                return
    if cancel:
        threading.Thread(target=watch,daemon=True).start()
    try:
        if use_terminal(login):
            from terminal_transport import terminal_exchange
            return terminal_exchange(tr,login,fp,size,shape,ideal,steps,progress,monitor,mode,jitter)
        channel = tr.open_session(timeout=20)
        channel.settimeout(600)
        channel.exec_command(python_command(login,"-u","-c",_BOOT,login.device,str(size)))
        errors = bytearray()
        def collect():
            while True:
                part = channel.recv_stderr(4096)
                if not part:
                    break
                errors.extend(part)
                del errors[:-4096]
        reader = threading.Thread(target=collect,daemon=True)
        reader.start()
        stream = channel.makefile("rb")
        def line():
            raw = stream.readline(4096)
            if not raw:
                reader.join(2)
                msg = errors.decode("utf8","replace").strip()[-900:]
                raise RuntimeError("远端计算中断，请检查 Python、torch、numpy、scipy 和显存。\n"+msg)
            return raw.decode("utf8","replace").strip()
        header = line()
        if not header.startswith("READY "):
            raise RuntimeError("远端标准输出含额外信息，请关闭非交互 shell 的欢迎消息。")
        info = header[6:]
        if not size:
            if channel.recv_exit_status()!=0:
                raise RuntimeError("远端自检未正常结束。")
            return info
        if progress:
            progress("已连接 "+info+"，正在上传模型参数和优化数据…")
        while block:=fp.read(262144):
            channel.sendall(block)
        history = []
        for i in range(steps+1):
            tag,num,value,h,w = line().split()
            if tag!="STEP" or int(num)!=i or not np.isfinite(float(value)):
                raise ValueError("远端进度异常。")
            history.append(float(value))
            h,w = int(h),int(w)
            frame = None
            if (h,w)!=(0,0):
                stride = (max(shape)+191)//192
                if (h,w)!=tuple((n+stride-1)//stride for n in shape):
                    raise ValueError("远端相位预览尺寸无效。")
                raw = stream.read(h*w)
                if len(raw)!=h*w:
                    raise ValueError("远端相位预览不完整。")
                frame = np.frombuffer(raw,np.uint8).reshape(h,w)
            update(info,i,steps,history[-1],mode,frame,monitor,progress,jitter)
        dtype = np.dtype("<f4")
        expected = int(np.prod(shape))*dtype.itemsize
        if line()!=f"RESULT {expected}":
            raise ValueError("远端返回尺寸不符。")
        data = stream.read(expected)
        if len(data)!=expected or channel.recv_exit_status()!=0:
            raise ValueError("远端结果不完整，请重新运行。")
        return validate_result(data,shape,ideal),history,info
    except EOFError as exc:
        raise ConnectionError("SSH 会话在传输期间关闭，请检查实例和通道。") from exc
    finally:
        done.set()
        tr.close()
        if cancel and cancel.is_set():
            raise InterruptedError("已取消远端任务。")


def remote_optimize(login,proc,initial,planes,targets,steps,rate,cancel=None,progress=None,criterion=Loss(),monitor=None,interval=5,height_bounds=None):
    with tempfile.TemporaryFile() as fp:
        size = package(fp,proc,initial,planes,targets,steps,rate,criterion,interval if monitor else 0,height_bounds)
        return exchange(login,fp,size,proc.shape,isinstance(proc,Ideal),steps,cancel,progress,monitor,criterion.mode,
                        jitter=any(p.fwhm for p in planes))


def probe_optimizer(login):
    """Exercise the real client and solver, including jitter, data return and live frames."""
    from optics import Plane, sampled_planes, objective
    process = Ideal((64,64),1.)
    planes = [Plane(630,.15,None,25.,20.), Plane(630,.25,None,25.,20.)]
    rng = np.random.default_rng(43)
    initial = rng.uniform(.6,5.6,process.shape)
    targets = [rng.random(process.shape) for _ in planes]
    frames = []
    def observe(step,value,frame):
        if frame is not None:
            if frame.shape!=initial.shape:
                raise ValueError("SSH 相位预览尺寸不匹配。")
            frames.append(step)
    result,history,info = remote_optimize(login,process,initial,planes,targets,3,.02,
                                          monitor=observe,interval=2)
    if frames!=[0,2,3] or len(history)!=4 or np.array_equal(initial.astype("float32"),result):
        raise RuntimeError("远端相位更新或监视数据异常。")
    replay = np.random.default_rng(1227)
    for _ in history:
        sampled = sampled_planes(planes,replay)
    score,_ = objective(process,result,sampled,targets,[None]*len(planes),False)
    if not np.isclose(score,history[-1],rtol=2e-3,atol=1e-5):
        raise RuntimeError(f"返回相位复算不一致：{score:.6g} / {history[-1]:.6g}")
    return info
