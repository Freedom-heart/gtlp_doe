import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import optics
from simulation_ui import simulate


class HeightBounds(unittest.TestCase):
    def setUp(self):
        default=Path(__file__).parent/"result"
        self.data=Path(os.environ.get("GTLP_MAT_DIR",default))
        self.gt,self.lp=self.data/"GT.mat",self.data/"LP.mat"
        self.x=np.zeros((64,64),dtype=np.uint8)
        self.x[:,32:]=255
        self.model=optics.Process(self.gt,self.lp,self.x.shape,.5)
        self.planes=[optics.Plane(630,1,None,30,20)]

    def test_range(self):
        for pair in [(3,1),(1,1),(-1,2),(100,101),(1,np.nan)]:
            with self.assertRaises(ValueError):
                optics.height_window(self.model,pair)

    def test_steps_and_file(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)
            Image.fromarray(self.x).save(p/"input.bmp")
            simulate(p/"input.bmp",self.gt,self.lp,p,self.planes,.5,
                     targets=[p/"input.bmp"],steps=8,rate=12,height_bounds=(1,3))
            bmp=np.array(Image.open(p/"optimized.bmp"))
            h=self.model.height(bmp)
            a,b=optics.height_window(self.model,(1,3))
            self.assertTrue(a<=bmp.min()<=bmp.max()<=b)
            np.testing.assert_allclose(h,np.load(p/"height_um.npy"))
            cfg=json.loads((p/"simulation.json").read_text(encoding="utf8"))["optimization"]
            self.assertEqual(cfg["height_bounds_um"],[1,3])

    @unittest.skipUnless(os.getenv("GTLP_TEST_CUDA")=="1","CUDA opt-in")
    def test_gpu(self):
        from test_ssh import server
        from dataclasses import replace
        from remote import remote_optimize
        with server() as (login,_):
            x,h,_=remote_optimize(replace(login,device="cuda:0"),self.model,self.x,
                                  self.planes,[self.x/255.],8,12,height_bounds=(1,3))
        self.assertEqual(len(h),9)
        a,b=optics.height_window(self.model,(1,3))
        self.assertTrue(a<=x.min()<=x.max()<=b)

    def test_no_repair(self):
        report=optics.height_report(np.array([.9,1,2,3,3.3]),(1,3))
        self.assertEqual(report["outside_pixels"],2)
        self.assertAlmostEqual(report["above_um"],.3)
        self.assertFalse(report["height_passed"])

    def test_initial_and_each_step(self):
        original=optics.objective
        a,b=optics.height_window(self.model,(1,3))
        def audit(proc,dose,*args):
            self.assertTrue(a<=dose.min()<=dose.max()<=b)
            return original(proc,dose,*args)
        with patch.object(optics,"objective",side_effect=audit) as spy:
            optics.optimize(self.model,self.x,self.planes,[self.x/255.],8,30,height_bounds=(1,3))
            self.assertEqual(spy.call_count,9)
