import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from optics import (Plane, Ideal, illumination, kernel, phasor, propagate,
                    sampled_planes, spectrum, spectral_intensity, optimize)
from simulation_ui import planes_for, simulate, read_target
from test_ssh import server, worker_available


class LinewidthTest(unittest.TestCase):
    def test_distribution(self):
        planes = planes_for('630 520','30 50',None,'30',True,20)
        rng = np.random.default_rng(1227)
        a = np.array([[p.nm for p in sampled_planes(planes,rng)] for _ in range(3000)])
        np.testing.assert_array_equal(a[:,0],a[:,1])
        self.assertTrue((abs(a[:,0]-630)<10).all())
        self.assertTrue((abs(a[:,2]-520)<10).all())
        self.assertGreater(np.mean(abs(a[:,0]-630)<5),.55)
        self.assertAlmostEqual(a[:,0].mean(),630,delta=.3)
        self.assertLess(abs(np.corrcoef(a[:,0],a[:,2])[0,1]),.08)
        for width in (-1,1260,float('inf'),float('nan')):
            with self.assertRaises(ValueError):
                Plane(630,30,None,30,width)

    def test_incoherent_sum(self):
        p = Plane(630,30,None,30,20)
        h = np.random.default_rng(2).random((32,34))
        nodes = spectrum(p)
        self.assertEqual([q.nm for q,w in nodes][::4],[620,630,640])
        self.assertAlmostEqual(sum(w for q,w in nodes),1.)
        expected = 0
        for q,w in nodes:
            field = illumination(h.shape,1,q)*phasor(h*q.scale)
            expected += w*abs(propagate(field,kernel(h.shape,1,q)))**2
        np.testing.assert_allclose(spectral_intensity(h,1,p),expected)
        self.assertEqual(spectrum(Plane(630,30)),[(Plane(630,30),1.)])

    def test_export_and_replay(self):
        data = Path(__file__).with_name('result')
        p = Plane(630,.1,None,30,20)
        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp)
            a = np.random.default_rng(2).uniform(0,.001,(24,24))
            np.save(d/'target.npy',a)
            np.testing.assert_equal(read_target(d/'target.npy',(24,24)),a)
            Image.fromarray((a*200000).astype('B')).save(d/'start.bmp')
            args = [data/'GT.mat',data/'LP.mat']
            opts = dict(planes=[p],pitch=.5,targets=[d/'target.npy'])
            simulate(d/'start.bmp',*args,d/'train',steps=4,**opts)
            simulate(d/'train/optimized.bmp',*args,d/'check',verify=True,**opts)
            t = json.loads((d/'train/simulation.json').read_text(encoding='utf8'))
            c = json.loads((d/'check/simulation.json').read_text(encoding='utf8'))
            self.assertEqual(t['optimization']['export_step'],4)
            self.assertAlmostEqual(t['optimization']['verified_mse'],c['verification']['mean_mse'])
            with (d/'train/loss.csv').open(encoding='utf-8-sig') as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(set(r['nm_1'] for r in rows)),5)
            for a in ([-1,1],[[np.nan]],[[1j]],[[0]],[[1,-1]]):
                np.save(d/'bad.npy',a)
                with self.assertRaises(ValueError):
                    read_target(d/'bad.npy',(24,24))

    @unittest.skipUnless(worker_available,'Linux worker and PyTorch required')
    def test_worker(self):
        from remote import remote_optimize
        proc = Ideal((32,32),1)
        initial = np.random.default_rng(2).uniform(.5,5,proc.shape)
        planes = [Plane(630,.2,None,30,20),Plane(520,.3,None,None,15)]
        args = (proc,initial,planes,[initial/5,initial.T/5],4,.015)
        a,loss = optimize(*args)
        with server() as (login,_):
            b,remote,_ = remote_optimize(login,*args)
        np.testing.assert_allclose(loss,remote,rtol=2e-5)
        np.testing.assert_allclose(a,b,atol=2e-4)
