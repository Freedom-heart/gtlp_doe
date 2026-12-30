"""Regression tests for condition batches, generic PSF loss and the CUDA preset."""
import hashlib
import os
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from losses import Loss,PSF,batches
from optics import Ideal,objective,optimize
from simulation_ui import DH,GEOMETRIES,helix_distances,planes_for,SimulationPage


class Conditions(unittest.TestCase):
    def test_deck(self):
        opt=Loss(batch=4)
        choices=list(batches(81,opt,1000))
        rng=np.random.default_rng(1227)
        ref=np.concatenate([rng.permutation(81)[::-1] for _ in range(50)])
        np.testing.assert_array_equal(np.ravel(choices[:-1]),ref[:4000])
        self.assertEqual(list(choices[-1]),list(range(81)))
        self.assertNotEqual(choices[0],next(batches(81,replace(opt,seed=42),1)))
        for n in [0,3,5]:
            self.assertEqual(list(batches(3,Loss(batch=n),2)),[range(3)]*3)
        with self.assertRaises(ValueError):
            Loss(batch=-1)

    def test_conditions(self):
        self.assertEqual(helix_distances()[::40],[30,40,60])
        for (src,z,product),count in zip(GEOMETRIES.values(),[3,3,3,9,3]):
            ps=planes_for("630",z,None,src,product)
            self.assertEqual(len(ps),count)
            self.assertEqual(len(set(ps)),count)
            self.assertTrue(all((p.source_mm is None)==(src is None) for p in ps))

    def test_general(self):
        rng=np.random.default_rng(123)
        shape=(42,42)
        x=rng.random(shape)
        proc=Ideal(shape,1)
        for src,z,product in GEOMETRIES.values():
            ps=planes_for("630",z,None,src,product)
            ts=[rng.random(shape) for p in ps]
            opt=Loss(PSF,batch=2)
            y,hist=optimize(proc,x,ps,ts,5,.02,criterion=opt)
            ids=next(batches(len(ps),opt,5))
            ref=objective(proc,x,[ps[i] for i in ids],[ts[i] for i in ids],
                          [None]*2,False,opt)[0]
            self.assertAlmostEqual(hist[0],ref)
            self.assertAlmostEqual(hist[-1],objective(proc,y,ps,ts,[None]*len(ps),False,opt)[0])

    @unittest.skipUnless(os.getenv("GTLP_TEST_CUDA")=="1","requires loopback SSH and CUDA")
    def test_worker(self):
        from remote import remote_optimize
        from test_ssh import server
        rng=np.random.default_rng(44)
        x=rng.random((64,64))
        proc=Ideal(x.shape,1)
        for src,z,product in GEOMETRIES.values():
            ps=planes_for("630",z,None,src,product)
            ts=[rng.random(x.shape) for p in ps]
            opt=Loss(PSF,batch=2)
            with server() as (login,_):
                y,h,_=remote_optimize(replace(login,device="cuda:0"),proc,x,ps,ts,4,.02,criterion=opt)
            self.assertEqual(len(h),5)
            ref=objective(proc,y,ps,ts,[None]*len(ps),False,opt)[0]
            np.testing.assert_allclose(h[-1],ref,rtol=2e-4)

    @unittest.skipUnless(os.getenv("GTLP_DH_REPLAY")=="1","requires 1227 pair, CUDA and Tk")
    def test_replay(self):
        import tkinter as tk
        from test_ssh import server
        root=tk.Tk()
        self.addCleanup(root.destroy)
        page=SimulationPage(root)
        page.pack()
        page.check.invoke()
        page.profile.set(DH)
        page.apply_profile()
        data=Path(os.environ["GTLP_MAT_DIR"])
        page.gt.set(str(data/"GT.mat"))
        page.lp.set(str(data/"LP.mat"))
        with TemporaryDirectory() as tmp,server() as (login,_):
            page.out.set(tmp)
            with patch.object(page.remote,"login",return_value=replace(login,device="cuda:0")):
                page.finished(page.prepare()())
            self.assertEqual(len(page.items),9)
            digest=hashlib.sha256((Path(tmp)/"optimized.bmp").read_bytes()).hexdigest()
            self.assertEqual(digest,"afae2da652301068bc3a71a7ea3c13f979e3adc151b508a16f0a9cefd2bc016a")
