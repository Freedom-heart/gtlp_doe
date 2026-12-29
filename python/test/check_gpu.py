"""Run a small end-to-end SSH GPU test from a source checkout, without a GUI."""
import argparse
from dataclasses import replace
from getpass import getpass
from pathlib import Path
import sys
import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from optics import Plane,Process,objective
from remote import parse_ssh,connect,probe_optimizer,remote_optimize


def verify(login):
    print("FFT / autograd / wavelength jitter / phase replay",probe_optimizer(login))
    data = Path(__file__).resolve().with_name("result")
    with Image.open(data/"GT_LP.bmp") as image:
        dose = np.array(image)
    proc = Process(data/"GT.mat",data/"LP.mat",dose.shape,.5)
    planes = [Plane(650,1,None,100),Plane(520,1.5,None,80),Plane(450,2)]
    with Image.open(data/"optics/ring.png") as image:
        ring = np.array(image,dtype=float)
    targets = [np.roll(ring*.5/ring.mean(),i*10,0) for i in range(3)]
    final,history,_ = remote_optimize(login,proc,dose,planes,targets,3,1.,progress=print)
    scores = [objective(proc,array,planes,targets,[None]*3,False)[0] for array in (dose,final)]
    np.testing.assert_allclose(scores,[history[0],history[-1]],rtol=.001,atol=1e-5)
    print(f"远程优化和本地复算通过，MSE {scores[0]:.6f} → {scores[1]:.6f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ssh",help='例如 "ssh -p 2222 user@host"')
    parser.add_argument("--python",default="python3",help="服务器 Python 解释器")
    parser.add_argument("--device",default="cuda:0")
    parser.add_argument("--transport",choices=("auto","exec","terminal"),default="auto")
    args = parser.parse_args()
    login = replace(parse_ssh(args.ssh),python=args.python,device=args.device,transport=args.transport)
    value = connect(login,inspect=True)
    print(f"服务器 {login.host} 端口 {login.port} 返回的主机指纹为 {value}")
    pin = input("请从可信控制台或管理员处核对并输入 SHA256 指纹，直接回车取消 ").strip()
    if pin!=value:
        raise SystemExit("指纹未确认，未发送密码。")
    print("将发送 256 × 256 示例数组及加工模型参数，执行 3 步优化。")
    verify(replace(login,fingerprint=pin,password=getpass("SSH 密码 "),
                   continuation=lambda text:getpass(text+"\n后续口令（回车取消） ")))


if __name__=="__main__":
    main()
