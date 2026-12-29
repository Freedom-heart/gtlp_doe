"""Final-iterate regression tests. Set GTLP_TEST_CUDA=1 on a Linux GPU host."""
import csv
import json
import os
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from losses import Loss
from optics import Ideal, Plane, objective, optimize
from remote import probe_optimizer, remote_optimize
from simulation_ui import simulate
from test_ssh import server


def overshoot(test, login=None):
    model = Ideal((32,32),1.)
    initial = np.full(model.shape,np.pi)
    target = np.random.default_rng(19).random(model.shape)
    planes = [Plane(650,.12)]
    args = model,initial,planes,[target],1,1.
    if login is None:
        out,hist = optimize(*args)
    else:
        out,hist,_ = remote_optimize(login,*args)
    score,_ = objective(model,out,planes,[target],[None],False)
    test.assertGreater(hist[-1],hist[0])
    np.testing.assert_allclose(score,hist[-1],rtol=.001,atol=1e-5)
    print("Overshoot: initial, final, replay",hist[0],hist[-1],score)


class LastStep(unittest.TestCase):
    def test_cpu_overshoot(self):
        overshoot(self)

    @unittest.skipUnless(os.getenv("GTLP_TEST_CUDA")=="1","opt-in CUDA")
    def test_cuda(self):
        with server() as (login,_):
            print("GPU probe",probe_optimizer(replace(login,device="cuda:0")))
        with server() as (login,_):
            overshoot(self,replace(login,device="cuda:0"))
        data=Path(__file__).with_name("result")
        for ideal,width,loss in [(True,0,Loss()),(False,0,Loss()),
                                  (True,20,Loss("RRMSD")),
                                  (False,20,Loss("自定义","rrmsd + (energy-goal)**2"))]:
            with self.subTest(ideal=ideal,width=width),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                planes=[Plane(630,1,None,80,width),Plane(520,2,None,None,width)]
                frames=[]
                def monitor(i,value,frame):
                    if frame is not None:
                        frames.append(i)
                with server() as (login,_):
                    simulate(data/"GT_LP.bmp",data/"GT.mat",data/"LP.mat",root,planes,
                             pitch=.5,targets=[data/"optics/ring.png"]*2,steps=5,
                             rate=.02 if ideal else 1.,ideal_size=256 if ideal else None,
                             login=replace(login,device="cuda:0"),criterion=loss,
                             monitor=monitor,interval=2)
                self.assertEqual(frames,[0,2,4,5])
                meta=json.loads((root/"simulation.json").read_text(encoding="utf8"))
                cfg=meta["optimization"]
                self.assertEqual((cfg["selection"],cfg["export_step"]),("last",5))
                self.assertFalse(any(k.startswith("best") for k in cfg))
                with (root/"loss.csv").open(encoding="utf-8-sig") as stream:
                    rows=list(csv.DictReader(stream))
                self.assertEqual(len(rows),6)
                self.assertEqual(float(rows[-1]["loss"]),cfg["final_loss"])
                self.assertNotIn("best_loss",rows[-1])
                if ideal:
                    phase=np.load(root/"phase_650nm.npy")
                    self.assertEqual(phase.shape,(256,256))
                    if not width:
                        np.testing.assert_allclose(cfg["verified_loss"],cfg["final_loss"],rtol=.001)
                else:
                    with Image.open(root/"optimized.bmp") as bmp:
                        self.assertEqual(bmp.size,(256,256))
                    if not width:
                        self.assertAlmostEqual(cfg["quantization_delta"],cfg["verified_loss"]-cfg["final_loss"])
                print(meta["mode"],width,loss.mode,frames,cfg["loss_history"][0],cfg["final_loss"],cfg["verified_loss"])
