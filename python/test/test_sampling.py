import json,os,sys,tempfile,unittest
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from simulation_ui import SimulationPage,simulate,design_side
from optics import Process,Plane,exposure_factor

class Sampling(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)
        root=Path(os.environ.get('GTLP_MAT_DIR',Path(__file__).parent/'result'))
        self.gt,self.lp=root/'GT.mat',root/'LP.mat'
        self.target=self.p/'t.png'
        a=np.zeros((64,64),np.uint8)
        a[16:35,22:45]=255
        Image.fromarray(a).save(self.target)
        self.planes=[Plane(w,.5) for w in (650,520,450)]

    def verify(self,folder):
        meta=json.loads((folder/'simulation.json').read_text(encoding='utf8'))
        self.assertEqual(meta['design_shape'],[64,64])
        self.assertEqual(meta['shape'],[128,128])
        self.assertEqual(meta['L_mm'],.064)
        self.assertEqual(meta['pitch_um'],.5)
        self.assertEqual(meta['export_repeat'],2)
        a=np.asarray(Image.open(folder/'optimized.bmp'))
        self.assertGreater(a.std(),0)
        np.testing.assert_array_equal(a,a[::2,::2].repeat(2,0).repeat(2,1))
        h=Process(self.gt,self.lp,a.shape,.5).height(a)
        np.testing.assert_allclose(h,np.load(folder/'height_um.npy'),rtol=1e-6)
        self.assertEqual(meta['optimization']['outside_pixels'],int(((h<.5)|(h>2.5)).sum()))
        self.assertEqual(np.load(folder/'01_intensity.npy').shape,a.shape)
        return a

    def test_optional(self):
        def run(i,bmp=None):
            folder=self.p/str(i)
            simulate(bmp,self.gt,self.lp,folder,self.planes,1,.064,[self.target]*3,3,
                     height_bounds=(.5,2.5),exposure_pitch=.5)
            return self.verify(folder)
        a=run(1)
        np.testing.assert_array_equal(a,run(2))
        Image.fromarray(a[::2,::2]).save(self.p/'start.bmp')
        run(3,self.p/'start.bmp')

    def test_invalid(self):
        self.assertEqual(design_side(None,1,2),2000)
        self.assertEqual(exposure_factor(1,.5),2)
        self.assertEqual(exposure_factor(1),1)
        for bad in [.6,2,0,-1,np.nan]:
            with self.assertRaises(ValueError):exposure_factor(1,bad)
        with self.assertRaises(ValueError):design_side(None,1,.0641)
        with self.assertRaises(ValueError):simulate('',self.gt,self.lp,self.p,self.planes,1)
        with self.assertRaises(ValueError):simulate('',self.gt,self.lp,self.p,self.planes,1,2,steps=1,design_size=100,exposure_pitch=.5)

    @unittest.skipUnless(os.getenv("GTLP_TEST_CUDA")=="1","CUDA opt-in")
    def test_gui_gpu(self):
        import tkinter as tk
        from test_ssh import server
        root=tk.Tk()
        self.addCleanup(root.destroy)
        page=SimulationPage(root)
        page.pack()
        page.check.invoke()
        page.double_sampling()
        page.gt.set(str(self.gt))
        page.lp.set(str(self.lp))
        page.out.set(str(self.p))
        page.wave.set('650 520 450')
        page.length.set('.064')
        page.z.set('0.5')
        page.steps.set('3')
        page.bound_enabled.set(True)
        page.hmin.set('.5')
        page.hmax.set('2.5')
        page.paths.insert('1.0',(str(self.target)+'\n')*3)
        page.remote.enabled.set(True)
        root.update()
        self.assertTrue(page.sampling_row.winfo_ismapped())
        with server() as (login,_),patch.object(page.remote,'login',return_value=replace(login,device='cuda:0')):
            result=page.prepare()()
        self.verify(self.p)
        self.assertEqual(len(result[1]),3)
        page.check.invoke()
        self.assertFalse(page.sampling_row.winfo_manager())
        with self.assertRaises(ValueError):page.prepare()
