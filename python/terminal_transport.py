"""PTY + SFTP transport for gateways that cannot execute an SSH exec request."""
import base64
import io
import hashlib
import json
import re
import secrets
import shlex
import socket
import time
import zlib
import numpy as np

# Run in a private temporary directory relative to the actual login directory.
# Archive and result never cross the terminal. Only fixed tokens, text and
# base64-encoded 192x192 previews are sent via the PTY.
_SCRIPT = r"""
import base64,hashlib,json,os,select,sys,tempfile,zipfile
from pathlib import Path
token,device,size=sys.argv[1:]
print(flush=True)  # end any shell prompt or terminal control sequence
size=int(size)
def emit(*items):
    print(token,*items,flush=True)
def wait(word):
    if not select.select([sys.stdin],[],[],600)[0] or input().strip()!=word:
        raise InterruptedError('transfer stopped')
try:
    import torch,numpy,scipy
    if device.startswith('cuda:') and int(device.split(':')[1])>=torch.cuda.device_count():
        raise RuntimeError('CUDA unavailable, check GPU index and CUDA_VISIBLE_DEVICES')
    device=torch.device(device)
    if device.type=='cuda':
        if not torch.cuda.is_available() or device.index>=torch.cuda.device_count():
            raise RuntimeError('CUDA unavailable; check PyTorch and CUDA_VISIBLE_DEVICES')
        torch.cuda.set_device(device)
    x=torch.ones((32,32),device=device,requires_grad=True)
    torch.fft.fft2(x).abs().square().mean().backward()
    if not torch.isfinite(x.grad).all():
        raise RuntimeError('non-finite FFT gradient')
    info=str(torch.__version__)+' '+(torch.cuda.get_device_name(device) if device.type=='cuda' else 'CPU')
    with tempfile.TemporaryDirectory(prefix='.gtlp-',dir=os.getcwd()) as d:
        root=Path(d).resolve()
        emit('READY',json.dumps([info+" "+sys.executable,str(root)]))
        if size:
            wait('GO')
            job=root/'job.zip'
            if job.stat().st_size!=size:
                raise ValueError('incomplete upload')
            with zipfile.ZipFile(job) as z:
                z.extractall(root)
            job.unlink()
            sys.path.insert(0,str(root))
            from gpu_worker import solve
            def report(i,loss,frame):
                buf='-' if frame is None else base64.b64encode(frame.tobytes()).decode('ascii')
                emit('STEP',i,loss,buf)
            a=solve(root,device,report,lambda: bool(select.select([sys.stdin],[],[],0)[0]))
            with (root/'result.bin').open('wb') as f:
                a.tofile(f)
            emit('RESULT',a.nbytes,hashlib.sha256(a).hexdigest())
            wait('ACK')
    emit('DONE')
except Exception as exc:
    emit('ERROR',json.dumps(type(exc).__name__+': '+str(exc)[:900]))
"""


def terminal_exchange(tr, login, fp, size, shape, ideal, steps, progress, monitor, mode, jitter):
    from remote import validate_result, update, python_command
    token = secrets.token_hex(12)
    packed = base64.b64encode(zlib.compress(_SCRIPT.encode())).decode()
    boot = f"import base64,zlib;exec(zlib.decompress(base64.b64decode('{packed}')))"
    command = python_command(login,"-u","-c",boot,token,login.device,str(size))
    if len(command.encode())>3800:
        raise ValueError("远端 Python 路径过长。")
    try:
        sftp = tr.open_sftp_client()
    except Exception as exc:
        raise ConnectionError("网关未建立 SFTP 通道。如果实例支持非交互命令，请选择标准 SSH exec。") from exc
    sftp.get_channel().settimeout(120)
    channel = tr.open_session(timeout=20)
    channel.settimeout(120)
    channel.get_pty(term="dumb",width=240,height=40)
    channel.invoke_shell()
    channel.sendall(("stty -echo && exec "+command+"\n").encode())
    stream = channel.makefile("rb")
    def read(expected,timeout=600):
        deadline = time.monotonic()+timeout
        while True:
            channel.settimeout(max(.1,deadline-time.monotonic()))
            try:
                raw = stream.readline(65536)
            except socket.timeout as exc:
                raise TimeoutError("等待云端响应超时，请检查实例及远端 Python 路径。") from exc
            if not raw or time.monotonic()>=deadline:
                raise RuntimeError("云端终端已断开或无响应，请检查 Python 路径、环境和 SFTP 支持。")
            text=raw.decode("utf8","replace").strip()
            if not text.startswith(token+" "):
                continue
            tag,_,value=text[len(token)+1:].partition(" ")
            if tag=="ERROR":
                raise RuntimeError("远端计算失败："+json.loads(value))
            if tag!=expected:
                raise ValueError("远端数据顺序错误。")
            return value
    info,root=json.loads(read("READY",120))
    if not re.fullmatch(r"/(?:[^/\r\n]+/)*\.gtlp-[\w-]+",root):
        raise ValueError("远端工作目录无效。")
    info += " · 终端 + SFTP"
    if not size:
        read("DONE")
        return info
    if progress:
        progress("已连接 "+info+"，正在上传模型和目标…")
    sftp.putfo(fp,root+"/job.zip",file_size=size)
    channel.sendall(b"GO\n")
    history=[]
    stride=(max(shape)+191)//192
    dims=tuple((n+stride-1)//stride for n in shape)
    for i in range(steps+1):
        num,value,buf=read("STEP").split()
        if int(num)!=i or not np.isfinite(float(value)):
            raise ValueError("云端迭代记录无效。")
        history.append(float(value))
        frame=None
        if buf!="-":
            frame=np.frombuffer(base64.b64decode(buf,validate=True),np.uint8).reshape(dims)
        update(info,i,steps,history[-1],mode,frame,monitor,progress,jitter)
    count,digest=read("RESULT").split()
    expected=int(np.prod(shape))*4
    if int(count)!=expected or sftp.stat(root+"/result.bin").st_size!=expected:
        raise ValueError("云端结果尺寸不符。")
    buf=io.BytesIO()
    sftp.getfo(root+"/result.bin",buf,max_concurrent_prefetch_requests=32)
    data=buf.getvalue()
    if hashlib.sha256(data).hexdigest()!=digest:
        raise ValueError("云端结果校验失败。")
    channel.sendall(b"ACK\n")
    read("DONE")
    return validate_result(data,shape,ideal),history,info
