"""Objective, adjoint, remote autograd and saved-design regression tests."""
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import json
import sys
import unittest
import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from losses import Loss,PRESETS,sample_phase
from optics import Process,Ideal,Plane,kernel,objective,optimize
from simulation_ui import simulate

DATA = Path(__file__).with_name("result")
CASES = [Loss(key) for key in PRESETS] + [Loss("自定义","0.3*mse + rrmsd/2 + (energy-goal)**2 - total*0.1",.38,.27)]


class LossTest(unittest.TestCase):
    def setUp(self):
        self.shape = (18,23)
        self.proc = Process(DATA/"GT.mat",DATA/"LP.mat",self.shape,.5)
        self.ideal = Ideal(self.shape,.5)
        rng = np.random.default_rng(47)
        self.plane = [Plane(650,.008),Plane(520,.5,None,100)]
        self.ops = [kernel(self.shape,.5,p) for p in self.plane]
        self.initial = rng.uniform(80,140,self.shape)
        self.targets = [rng.random(self.shape),rng.random(self.shape)]
        self.v = rng.normal(size=self.shape)

    def test_mask_notebook_definition(self):
        target = np.array([[.1,.5],[.5,.9]])
        observed = np.array([[2.,1.],[.5,.75]])
        m = Loss("目标区域能量",goal=.25).numpy(observed,target,metrics=True)
        self.assertEqual(m["energy"],.75/4)
        self.assertEqual(m["total"],4.25/4)
        self.assertEqual(m["loss"],(.75/4-.25)**2)
        self.assertAlmostEqual(m["rrmsd"],np.linalg.norm(target-observed)/np.linalg.norm(target))
        value,derivative = Loss("RRMSD").numpy(target,target)
        self.assertEqual(value,0)
        np.testing.assert_equal(derivative,0)

    def test_invalid_formulas(self):
        for text in ["1","goal","unknown", "np.sqrt(mse)","mse.real", "mse/0",
                     "mse/total","mse**3","mse if energy else total","mse+1e500","rrmsd +"]:
            with self.assertRaises(ValueError,msg=text):
                Loss("自定义",text)
        for kw in [{"goal":np.nan},{"goal":1.1},{"target_mean":0}]:
            with self.assertRaises(ValueError):
                Loss(**kw)

    def test_directional_derivative(self):
        for proc,x in [(self.proc,self.initial),(self.ideal,self.initial/40)]:
            for cfg in CASES:
                def f(array):
                    return objective(proc,array,self.plane,self.targets,self.ops,criterion=cfg)
                eps = 1.e-5
                numerical = (f(x+eps*self.v)[0]-f(x-eps*self.v)[0])/(2*eps)
                actual = (f(x)[1]*self.v).sum()
                np.testing.assert_allclose(numerical,actual,rtol=5e-6,atol=1e-9)

    def test_torch_loss(self):
        try:
            import torch
        except ImportError:
            self.skipTest("optional torch")
        for loss in CASES:
            for x in self.targets:
                value,grad = loss.numpy(x,self.targets[0])
                variable = torch.tensor(x,requires_grad=True)
                y = loss.tensor(variable,torch.tensor(self.targets[0]))
                y.backward()
                self.assertAlmostEqual(y.item(),value)
                np.testing.assert_allclose(variable.grad.numpy(),grad/x.size,atol=1e-13)

    def test_live_and_best(self):
        for criterion in CASES:
            frames = {}
            def record(i,loss,frame):
                if frame is not None:
                    frames[i] = frame
            best,scores = optimize(self.proc,self.initial,self.plane,self.targets,7,5,
                                  criterion=criterion,monitor=record,interval=3)
            self.assertEqual(list(frames),[0,3,6,7])
            phase = sample_phase(self.proc.height(np.rint(self.initial)),Plane(650,0).scale)
            np.testing.assert_equal(frames[0],phase)
            local,_ = objective(self.proc,best,self.plane,self.targets,self.ops,False,criterion)
            self.assertAlmostEqual(min(scores),local)

    def test_output(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = DATA/"optics/ring.png"
            cfg = CASES[-1]
            folder,_,_ = simulate(None,None,None,root,self.plane,.5,targets=[target,target],
                                steps=9,rate=.05,ideal_size=64,criterion=cfg)
            data = json.loads((folder/"simulation.json").read_text())
            report = data["optimization"]
            self.assertNotIn("phase_mse",data)
            self.assertEqual(report["target_mean"],cfg.target_mean)
            self.assertEqual(report["expression"],cfg.expression)
            self.assertAlmostEqual(report["verified_loss"],report["best_loss"])
            self.assertEqual(report["best_step"],np.argmin(report["loss_history"]))
            with (folder/"loss.csv").open(encoding="utf-8-sig") as fp:
                self.assertEqual([float(r['loss']) for r in csv.DictReader(fp)],report["loss_history"])

    def test_flat_mask_and_conflict(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad = root/"flat.png"
            Image.new("L",(16,16),150).save(bad)
            with self.assertRaisesRegex(ValueError,"均匀"):
                simulate(None,None,None,root,self.plane,.5,targets=[bad,bad],steps=1,
                         ideal_size=16,criterion=Loss("目标区域能量"))
            (root/"loss.csv").write_text("keep")
            with self.assertRaises(FileExistsError):
                simulate(None,None,None,root,self.plane,.5,targets=[bad,bad],steps=1,ideal_size=16)
            self.assertEqual((root/"loss.csv").read_text(),"keep")
