import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from optics import Plane,Process,propagate,kernel,objective,optimize,method
from simulation_ui import simulate,planes_for
from patterns import Pattern
from demo import instrument_pair
from calibrate import calibrate_pair
from test_patterns import approve_example
from converter import load_lp,GTModel

HERE = Path(__file__).parent/"result"
GT,LP = HERE/"GT.mat", HERE/"LP.mat"


class OpticsTests(unittest.TestCase):
    def setUp(self):
        self.shape = 25,32
        self.proc = Process(GT,LP,self.shape,.5)
        self.dose = np.random.default_rng(7).uniform(90,170,self.shape)
        self.planes = [Plane(650,.008),Plane(520,.2)]
        self.targets = [self.dose/255,self.dose[::-1]/255]
        self.ops = [kernel(self.shape,.5,p) for p in self.planes]

    def loss(self,dose):
        return objective(self.proc,dose,self.planes,self.targets,self.ops)

    def test_height_and_units(self):
        dose = np.asarray(Image.open(HERE/"GT_LP.bmp"))
        h = Process(GT,LP,dose.shape,.5).height(dose)
        np.testing.assert_allclose(h,GTModel(GT).max_depth_um-GTModel(GT).dose_to_depth(load_lp(LP).forward(dose,.5)))
        np.testing.assert_allclose(h,np.load(HERE.parents[2]/"examples/0920/results/GT_LP_height_um.npy"))
        self.assertEqual([method(self.shape,.5,p) for p in self.planes],["ASM","RSC"])
        identity = kernel(self.shape,.5,Plane(650,0))
        np.testing.assert_allclose(propagate(self.dose,identity),self.dose)
        with self.assertRaises(ValueError):
            Process(GT,LP,self.shape,1.)
        with self.assertRaises(ValueError):
            planes_for("650 520","1 2 3",None)

    def test_adjoint(self):
        loss,grad = self.loss(self.dose)
        v = np.random.default_rng(88).normal(size=self.shape)
        eps = 1e-4
        diff = (self.loss(self.dose+eps*v)[0]-self.loss(self.dose-eps*v)[0])/(2*eps)
        np.testing.assert_allclose(diff,(grad*v).sum(),rtol=1e-6,atol=1e-10)
        best,history = optimize(self.proc,self.dose,self.planes,self.targets,10,1.)
        self.assertLess(min(history),history[0])
        self.assertAlmostEqual(min(history),self.loss(best.astype(float))[0])

    def test_optional_autograd(self):
        try:
            import torch
        except ImportError:
            self.skipTest("optional torch")
        from torch_process import DirectWrite,Observation
        torch.set_num_threads(1)
        model = DirectWrite(GT,LP,self.shape,.5)
        x = torch.tensor(self.dose,requires_grad=True)
        height = model(x)
        loss = sum((Observation(model,p)(height)-torch.tensor(t.copy())).square().mean()
                   for p,t in zip(self.planes,self.targets))/2
        loss.backward()
        reference,grad = self.loss(self.dose)
        self.assertAlmostEqual(loss.item(),reference)
        np.testing.assert_allclose(x.grad.numpy(),grad,atol=1e-11)

    def test_bmp_and_optimize(self):
        with TemporaryDirectory() as root:
            folder = Path(root)
            source = folder/"input.bmp"
            Image.fromarray(self.dose.astype("uint8")).save(source)
            simulate(source,GT,LP,folder,self.planes,length=.016,targets=[source]*2,steps=4)
            best = np.asarray(Image.open(folder/"optimized.bmp"))
            h = self.proc.height(best)
            np.testing.assert_allclose(h,np.load(folder/"height_um.npy"))
            np.testing.assert_allclose(self.planes[0].scale*h,np.load(folder/"01_phase_rad.npy"))
            with self.assertRaises(FileExistsError):
                simulate(source,GT,LP,folder,self.planes,.5)

    def test_custom_chart(self):
        for periods in [(2,3,4,5,6,8,10,16,60),(2,3,5,8,20)]:
            plan = Pattern.custom(.5,periods)
            self.assertEqual(plan.pixel_um,.5)
            self.assertEqual(plan.periods_um[0]/plan.pixel_um,4.)
            with TemporaryDirectory() as root:
                folder = Path(root)
                saved = Pattern.load(plan.generate(folder))
                self.assertEqual(saved.identity,plan.identity)
                instrument_pair(folder,plan)
                _,lp = calibrate_pair(saved,folder/"gt.csv",folder/"lp.csv",folder,choose=approve_example)
                np.testing.assert_allclose(lp["f0"],1/np.array(periods))
