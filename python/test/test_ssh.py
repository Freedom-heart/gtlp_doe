"""Loopback password SSH server. Runs only the application's fixed worker."""
from pathlib import Path
from contextlib import contextmanager
from dataclasses import replace
import socket
import subprocess
import importlib.util
import secrets
import sys
import threading
import unittest
import os

import numpy as np
from PIL import Image
import paramiko
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from remote import Login,key_id,connect,exchange,parse_ssh,remote_optimize,_BOOT
from optics import Plane,Process,Ideal,objective
import shlex


@contextmanager
def server(second=None,methods="password,publickey",repeat=False):
    key = paramiko.RSAKey.generate(2048)
    pw = secrets.token_hex(16)
    authenticated = []
    class Server(paramiko.ServerInterface):
        def get_allowed_auths(self,user):
            return methods

        def check_auth_password(self,user,password):
            authenticated.append(user)
            if user=="name@node":
                if len(authenticated)==1 and password==pw:
                    return paramiko.AUTH_PARTIALLY_SUCCESSFUL if second else paramiko.AUTH_SUCCESSFUL
                if len(authenticated)==2 and second and password==second:
                    return paramiko.AUTH_PARTIALLY_SUCCESSFUL if repeat else paramiko.AUTH_SUCCESSFUL
            return paramiko.AUTH_FAILED

        def check_channel_request(self,kind,chanid):
            return paramiko.OPEN_SUCCEEDED if kind=="session" else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

        def check_channel_exec_request(self,channel,command):
            argv = shlex.split(command.decode())
            if (argv[:4]!=[sys.executable,"-u","-c",_BOOT] or
                    len(argv)!=6 or not argv[5].isdigit() or argv[4] not in ("cpu","cuda:999","cuda:0")):
                return False
            self.argv = argv
            self.ready.set()
            return True

    def serve():
        conn,_ = sock.accept()
        handler = Server()
        handler.ready = threading.Event()
        with paramiko.Transport(conn) as tr:
            tr.add_server_key(key)
            tr.start_server(server=handler)
            ch = tr.accept(10)
            if not ch or not handler.ready.wait(5):
                return
            env = dict(os.environ,OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1")
            with subprocess.Popen(handler.argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE,env=env) as p:
                line = p.stdout.readline()
                if line:
                    ch.sendall(line)
                    size = int(handler.argv[-1])
                    while size:
                        b = ch.recv(min(65536,size))
                        if not b:
                            break
                        p.stdin.write(b)
                        size -= len(b)
                    p.stdin.flush()
                    ch.sendall(p.stdout.read())
                error = p.stderr.read()
                if error:
                    ch.sendall_stderr(error)
                ch.send_exit_status(p.wait())
                ch.shutdown_write()
                ch.recv(1)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        sock.listen()
        t = threading.Thread(target=serve,daemon=True)
        t.start()
        try:
            python = sys.executable if sys.platform.startswith("linux") else "python3"
            yield Login("127.0.0.1",sock.getsockname()[1],"name@node",pw,key_id(key),python,"cpu"),authenticated
        finally:
            t.join(12)


worker_available = sys.platform.startswith("linux") and importlib.util.find_spec("torch") is not None


class SSHTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_ssh("ssh name@node@example.com -p 2222"),Login("example.com",2222,"name@node"))
        self.assertEqual(parse_ssh("ssh -p2222 -l me example.com"),Login("example.com",2222,"me"))
        with self.assertRaises(ValueError):
            parse_ssh("ssh me@example.com && command")

    def test_partial_success(self):
        second = secrets.token_hex(12)
        prompts = []
        with server(second) as (login,events):
            def respond(text):
                prompts.append(text)
                return second
            tr = connect(replace(login,continuation=respond))
            try:
                self.assertTrue(tr.is_authenticated())
                self.assertEqual(events,[login.user]*2)
                self.assertEqual(len(prompts),1)
                self.assertIn("password, publickey",prompts[0])
                self.assertNotIn(login.password,prompts[0])
            finally:
                tr.close()

    def test_two_partial_responses_stop(self):
        token = secrets.token_hex(12)
        with server(token,repeat=True) as (login,events):
            with self.assertRaisesRegex(paramiko.AuthenticationException,"连续两次"):
                connect(replace(login,continuation=lambda text:token))
            self.assertEqual(events,[login.user]*2)

    def test_no_password_replay(self):
        with server("next") as (login,events):
            with self.assertRaises(InterruptedError):
                connect(replace(login,continuation=lambda text:None))
            self.assertEqual(events,[login.user])
        with server("next",methods="publickey") as (login,events):
            with self.assertRaisesRegex(paramiko.AuthenticationException,"publickey"):
                connect(replace(login,continuation=lambda text:self.fail("unexpected password request")))
            self.assertEqual(events,[login.user])
        with server("next") as (login,events):
            with self.assertRaisesRegex(paramiko.AuthenticationException,"后续口令认证未通过"):
                connect(replace(login,continuation=lambda text:"incorrect"))
            self.assertEqual(events,[login.user]*2)

    @unittest.skipUnless(worker_available,'Linux worker and PyTorch required')
    def test_partial_optimization(self):
        token = secrets.token_hex(12)
        proc = Ideal((32,32),1.)
        x = np.full(proc.shape,np.pi)
        target = np.random.default_rng(7).random(proc.shape)
        with server(token) as (login,events):
            gray,history,info = remote_optimize(replace(login,continuation=lambda text:token),
                                                proc,x,[Plane(630,.8)],[target],3,.02)
            self.assertEqual(events,[login.user]*2)
            self.assertIn("CPU",info)
            self.assertEqual(len(history),4)
            self.assertEqual(gray.shape,x.shape)

    def test_key_before_password(self):
        with server() as (login,log):
            self.assertEqual(connect(login,True),login.fingerprint)
            self.assertFalse(log)
        with server() as (login,log):
            with self.assertRaises(ValueError):
                connect(replace(login,fingerprint="wrong"))
            self.assertFalse(log)
        with server() as (login,log):
            with self.assertRaises(paramiko.AuthenticationException):
                connect(replace(login,password="wrong"))

    @unittest.skipUnless(worker_available,'Linux worker and PyTorch required')
    def test_no_silent_fallback(self):
        with server() as (login,log):
            with self.assertRaisesRegex(RuntimeError,"CUDA unavailable"):
                exchange(replace(login,device="cuda:999"))

    @unittest.skipUnless(worker_available,'Linux worker and PyTorch required')
    def test_round_trip(self):
        with server() as (login,log):
            self.assertIn("CPU",exchange(login))
        data = Path(__file__).with_name("result")
        dose = np.array(Image.open(data/"GT_LP.bmp"))
        planes = [Plane(650,1,None,100),Plane(520,1.5,None,80),Plane(450,2)]
        ring = np.array(Image.open(data/"optics/ring.png")).astype(float)
        targets = [np.roll(ring*.5/ring.mean(),i*10,0) for i in range(3)]
        for proc,initial,rate in [(Process(data/"GT.mat",data/"LP.mat",dose.shape,.5),dose,1.),
                                  (Ideal(dose.shape,1.),np.full(dose.shape,np.pi),.02)]:
            with server() as (login,log):
                final,history,info = remote_optimize(login,proc,initial,planes,targets,4,rate)
                self.assertEqual(log,["name@node"])
                self.assertLess(history[-1],history[0])
                for array,score in ((initial,history[0]),(final,history[-1])):
                    local,_ = objective(proc,array,planes,targets,[None]*3,False)
                    self.assertAlmostEqual(local,score,places=5)

    @unittest.skipUnless(worker_available,'Linux worker and PyTorch required')
    def test_remote_formula_and_live_phase(self):
        from losses import Loss
        proc = Ideal((256,256),1.)
        image = np.array(Image.open(Path(__file__).with_name("result")/"optics/ring.png"),float)
        targets = [image*.5/image.mean(),image[::-1]*.5/image.mean()]
        planes = [Plane(650,1,None,100),Plane(450,2)]
        cfg = Loss("自定义","rrmsd + (energy-goal)**2 + 0.1*mse",goal=.4)
        frames = {}
        def monitor(i,score,phase):
            if phase is not None:
                frames[i] = phase
        with server() as (login,_):
            final,scores,_ = remote_optimize(login,proc,np.full(proc.shape,np.pi),planes,targets,5,.02,
                                        criterion=cfg,monitor=monitor,interval=2)
        self.assertEqual(list(frames),[0,2,4,5])
        self.assertEqual(frames[0].shape,(128,128))
        self.assertFalse(np.array_equal(frames[0],frames[5]))
        local,_ = objective(proc,final,planes,targets,[None]*2,False,cfg)
        self.assertAlmostEqual(local,scores[-1],places=5)
