"""Gateway regression cases. The terminal fixture runs the actual packaged worker on Linux."""
import contextlib
import io
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from remote import Login, use_terminal, probe_optimizer, validate_result, remote_optimize
from terminal_transport import _SCRIPT
from optics import Ideal, Process, Plane, objective, sampled_planes
from losses import Loss
from PIL import Image
from test_ssh import worker_available


class Transport:
    """File-backed SFTP and a pipe instead of a PTY. No networking or logins."""
    def __init__(self,root):
        self.root=Path(root).resolve()
        self.proc=None
        self.dir=None

    def get_channel(self):
        return self

    open_sftp_client=get_channel

    def open_session(self,timeout):
        return self

    def settimeout(self,timeout):
        pass

    def get_pty(self,term,width,height):
        pass

    def invoke_shell(self):
        pass

    def sendall(self,data):
        if self.proc is None:
            cmd=shlex.split(data.decode())
            assert cmd[:7]==["stty","-echo","&&","exec",sys.executable,"-u","-c"]
            # Execute only the fixed bootstrap, never arbitrary shell text.
            self.proc=subprocess.Popen([sys.executable,"-u","-c",_SCRIPT,*cmd[-3:]],
                       cwd=self.root,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                       env=dict(os.environ,OMP_NUM_THREADS="1"))
        else:
            self.proc.stdin.write(data)
            self.proc.stdin.flush()

    def makefile(self,mode):
        return self.proc.stdout

    def local(self,name):
        path=Path(name).resolve()
        assert path.parent.parent==self.root
        return path

    def putfo(self,fp,name,file_size):
        path=self.local(name)
        with path.open("wb") as out:
            shutil.copyfileobj(fp,out)
        assert path.stat().st_size==file_size

    def stat(self,name):
        return self.local(name).stat()

    def getfo(self,name,fp,**kwargs):
        with self.local(name).open("rb") as src:
            shutil.copyfileobj(src,fp)

    def close(self):
        if self.proc:
            self.proc.stdin.close()
            self.proc.stdout.close()
            self.proc.wait(timeout=20)


@contextlib.contextmanager
def gateway():
    with tempfile.TemporaryDirectory() as d:
        tr=Transport(d)
        with patch("remote.connect",return_value=tr):
            yield Login("gateway.example",2222,"name@instance",python=sys.executable,
                        device="cpu",transport="terminal")
        assert not list(Path(d).iterdir())


class GatewayTest(unittest.TestCase):
    def test_mode(self):
        for host in ("ssh.bj8.bz1.paratera.com","ssh.zw1.paratera.com"):
            self.assertTrue(use_terminal(Login(host,2233,"root@instance")))
            self.assertFalse(use_terminal(Login(host,2233,"root@instance",transport="exec")))
        self.assertFalse(use_terminal(Login("ordinary.example",22,"test")))
        with self.assertRaises(ValueError):
            Login("node",22,"test",python="-bad/python")

    def test_malformed_result(self):
        for x in [np.nan, np.inf, -1., 256.]:
            with self.assertRaises(ValueError):
                validate_result(np.full((5,7),x,"<f4").tobytes(),(5,7),False)
        with self.assertRaises(ValueError):
            validate_result(b"",(5,7),True)

    @unittest.skipUnless(worker_available,"Linux + torch")
    def test_probe(self):
        with gateway() as login:
            self.assertIn("CPU",probe_optimizer(login))

    @unittest.skipUnless(worker_available,"Linux + torch")
    def test_direct_jitter_with_custom_loss(self):
        folder=Path(__file__).with_name("result")
        initial=np.array(Image.open(folder/"GT_LP.bmp"))
        proc=Process(folder/"GT.mat",folder/"LP.mat",initial.shape,.5)
        target=np.asarray(Image.open(folder/"optics/ring.png"),float)
        target*=.5/target.mean()
        planes=[Plane(630,1,None,60,20),Plane(630,2,None,60,20)]
        targets=[target,target.T]
        messages=[]
        cfg=Loss("自定义","rrmsd + (energy-goal)**2")
        with gateway() as login:
            out,hist,_=remote_optimize(login,proc,initial,planes,targets,4,1.,
                                        progress=messages.append,criterion=cfg)
        self.assertIn("最后一步",messages[-1])
        rng=np.random.default_rng(1227)
        for _ in hist:
            last=sampled_planes(planes,rng)
        score=objective(proc,out,last,targets,[None]*2,False,cfg)[0]
        np.testing.assert_allclose(score,hist[-1],rtol=.001)
