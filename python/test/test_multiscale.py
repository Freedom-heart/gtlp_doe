import os
import sys
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from initialization import Start, METHODS, CUSTOM, RANDOM, initialize
from optics import Ideal, Plane, optimize
from losses import Loss
from pyramid import stages, penalty, resize


class ScaleTests(unittest.TestCase):
    def test_direct_starts(self):
        from optics import Process, height_window
        from initialization import CONSTANT, FOCI
        folder=Path(__file__).resolve().parents[1]/"demo_3lam"
        p=Process(folder/"GT.mat",folder/"LP.mat",(64,64),1.,exposure_pitch=.5)
        planes=[Plane(650,30),Plane(520,30,None,40)]
        targets=[np.eye(64),np.eye(64)[::-1]]
        bounds=(.5,2.5)
        custom=np.full(p.shape,163,dtype=np.uint8)
        lo,hi=height_window(p,bounds)
        for method in METHODS:
            a=initialize(p,planes,targets,bounds,None,Start(method,passes=2),custom)
            self.assertEqual(a.shape,p.shape)
            self.assertTrue(lo<=a.min()<=a.max()<=hi)
            if method==CONSTANT:
                np.testing.assert_allclose(p.height(a),1.,atol=1e-5)
            if method==CUSTOM:
                np.testing.assert_array_equal(a,custom)
        with self.assertRaises(ValueError):
            initialize(p,planes,targets,bounds,None,Start(FOCI,points="0 0; 0 0"))
        with self.assertRaises(ValueError):
            Loss(smooth_weight=float("nan"))

    def test_desktop_example(self):
        import tkinter as tk
        from simulation_ui import SimulationPage,DH
        from initialization import CONSTANT,GS
        try:
            root=tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        page=SimulationPage(root)
        page.pack()
        errors=[]
        root.report_callback_exception=lambda *exc: errors.append(exc[1])
        page.demo_btn.invoke()
        root.update()
        self.assertTrue(page.inverse.get() and page.remote.enabled.get())
        self.assertEqual(page.start_options().mode,CONSTANT)
        self.assertEqual([p.nm for p in page.planes()],[650,520,450])
        self.assertTrue(page.multiscale.get() and page.bound_enabled.get())
        self.assertEqual(page.smoothing.get(),"1")
        self.assertEqual(page.steps.get(),"1000")
        self.assertEqual(len(page.paths.get("1.0","end").strip().splitlines()),3)
        self.assertTrue(all(Path(t).is_file() for t in page.paths.get("1.0","end").strip().splitlines()))
        page.ideal.set(True)
        page.change_mode()
        self.assertFalse(page.bound_enabled.get())
        page.ideal.set(False)
        page.change_mode()
        self.assertTrue(page.bound_enabled.get())
        page.profile.set(DH)
        page.apply_profile()
        page.profile.set("正式 RGB · 三圆")
        page.apply_profile()
        self.assertEqual(page.batch.get(),"0")
        self.assertEqual(page.start_options().mode,GS)
        page.bmp.set("start.bmp")
        self.assertEqual(page.start_options().mode,CUSTOM)
        page.bmp.set("")
        self.assertEqual(page.start_options().mode,GS)
        self.assertEqual(errors,[])

    def test_plan(self):
        self.assertEqual(stages((2000,2000),1000,True),
                         {0:(250,250),150:(500,500),300:(1000,1000),500:(2000,2000)})
        self.assertEqual(stages((35,37),4,True)[3],(35,37))
        self.assertEqual(stages((35,37),1,False),{0:(35,37)})
        with self.assertRaises(ValueError):
            stages((32,32),3,True)

    def test_gradient(self):
        rng=np.random.default_rng(17)
        a=rng.normal(size=(11,9))
        b=rng.normal(size=(32,36))
        self.assertAlmostEqual((resize(a,b.shape)*b).sum(),(a*resize(b,a.shape,True)).sum())
        cost,g=penalty(a,(98,212),1.,True)
        self.assertAlmostEqual((a*g).sum(),2*cost)
        delta=rng.normal(size=a.shape)
        def val(t):
            return penalty(a+t*delta,(98,212),1.)
        self.assertAlmostEqual((g*delta).sum(),(val(.001)-val(-.001))/.002,places=10)

    @unittest.skipUnless(os.getenv("GTLP_TEST_CUDA")=="1","requires CUDA")
    def test_repeatable_cuda_gradient(self):
        import torch
        for shape in [(25,25),(50,50),(100,100),(37,41)]:
            a=torch.zeros(shape,device="cuda",requires_grad=True)
            g=torch.randn((200,200),device="cuda")
            def derivative():
                return torch.autograd.grad(resize(a,g.shape),a,g)[0]
            first=derivative()
            self.assertTrue(torch.equal(first,derivative()))
            np.testing.assert_allclose(first.cpu().numpy(),resize(g.cpu().numpy(),shape,True),
                                       atol=2e-5,rtol=2e-5)

    def test_phase(self):
        proc=Ideal((32,32),1.)
        planes=[Plane(650,30),Plane(520,50)]
        target=np.eye(32)
        targets=[target,target.T]
        def seed(method):
            return initialize(proc,planes,targets,None,None,
                              Start(method,passes=2,phase_file=str(path)))
        with TemporaryDirectory() as d:
            path=Path(d)/"phase.npy"
            np.save(path,target)
            for method in METHODS:
                a=seed(method)
                self.assertTrue(np.isfinite(a).all())
                self.assertEqual(a.shape,proc.shape)
            np.testing.assert_array_equal(seed(CUSTOM),target)
            np.testing.assert_array_equal(seed(RANDOM),seed(RANDOM))
            x,history=optimize(proc,a,planes,targets,8,.01,criterion=Loss(multiscale=True))
            self.assertEqual(x.shape,proc.shape)
            self.assertEqual(len(history),9)
            self.assertTrue(np.isfinite(history).all())
