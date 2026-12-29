"""Run with GTLP_TEST_CUDA=1, a display and GTLP_MAT_DIR to include SSH GPU replay."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from dataclasses import replace

import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from simulation_ui import SimulationPage, rgb_target


class RGB(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.image=self.root/"target.png"
        data=np.full((32,32,4),255,np.uint8)
        data[:4,:,3]=0
        data[4:,:,:3]=0
        for i in range(3):
            data[5+i*7:12+i*7,4:21,i]=255
        Image.fromarray(data).save(self.image)

    def test_shared_scale(self):
        with Image.open(self.image) as im:
            a=np.asarray(im)
        paths=[]
        for i in range(3):
            paths.append(self.root/f"{i}.png")
            Image.fromarray(np.where(a[:,:,3],a[:,:,i],0).astype(np.uint8)).save(paths[-1])
        for i in range(3):
            t=rgb_target([self.image],i,(32,32),2.4)
            np.testing.assert_array_equal(t,rgb_target(paths,i,(32,32),2.4))
            np.testing.assert_array_equal(t[:4],0)
            self.assertAlmostEqual(float(t.max()),2.4,places=5)
        for v in (0,-1,np.nan):
            with self.assertRaises(ValueError):
                rgb_target(paths,0,(32,32),v)

    @unittest.skipUnless(os.getenv("GTLP_TEST_CUDA")=="1","CUDA opt-in")
    def test_desktop(self):
        import tkinter as tk
        from test_ssh import server
        root=tk.Tk()
        self.addCleanup(root.destroy)
        p=SimulationPage(root)
        p.pack()
        p.check.invoke()
        data=Path(os.environ.get("GTLP_MAT_DIR",Path(__file__).parent/"result"))
        p.gt.set(str(data/"GT.mat"))
        p.lp.set(str(data/"LP.mat"))
        p.out.set(str(self.root))
        p.profile.set("正式 RGB · 三圆")
        p.apply_profile()
        self.assertEqual(p.steps.get(),"1000")
        self.assertEqual(p.peak.get(),"2.4")
        p.steps.set("4")
        p.design_n.set("64")
        p.length.set(".064")
        p.paths.insert("1.0",str(self.image))
        with server() as (login,_),patch.object(p.remote,"login",return_value=replace(login,device="cuda:0")):
            result=p.prepare()()
        p.finished(result)
        p.menu.current(3)
        p.preview()
        p.menu.current(0)
        p.preview()
        root.update()
        m=json.loads((self.root/"simulation.json").read_text(encoding="utf8"))
        self.assertEqual(m["optimization"]["export_step"],4)
        self.assertEqual(m["optimization"]["phase_candidates"],81)
        self.assertEqual(m["optimization"]["reverse_passes"],17)
        self.assertEqual(m["design_shape"],[64,64])
        I=np.stack([np.load(self.root/f"0{i}_intensity.npy") for i in (1,2,3)],axis=-1)
        with Image.open(self.root/"RGB.png") as im:
            np.testing.assert_array_equal(np.asarray(im),np.rint(255*np.clip(I/2.4,0,1)))
        p.profile.set("常规")
        p.apply_profile()
        self.assertFalse(p.rate_field.instate(["disabled"]))
