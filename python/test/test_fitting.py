"""Model approval, compact MAT round trips and phase conversion regression."""
import sys
import tempfile
import tkinter as tk
import unittest
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.io import loadmat,savemat

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from calibrate import approved, confirm_pair, in_memory_gt
from calibration import calibrate_lp
from converter import GTModel, load_lp, convert_array, convert_file, prediction_paths
from fitting import fit, LP_TYPES, GT_TYPES
from fit_review import FitReview
from review import MEASURED

RESULT = Path(__file__).with_name("result")


def samples(kind):
    return loadmat(RESULT/"legacy"/(kind+".mat"),squeeze_me=True,mat_dtype=True)


def measured(model,**opts):
    raw = samples("LP")
    return calibrate_lp(raw["distance_um"],raw["depth_um"],model,raw["all_periods_um"],
                        raw["amp0"],raw["all_bands_um"],allow_weak=[1],**opts)[0]


class ModelTests(unittest.TestCase):
    def test_both_approvals_required(self):
        with tempfile.TemporaryDirectory() as directory:
            calls = []
            def choose(kind,data):
                calls.append(kind)
                if kind=="GT":
                    return np.ones(len(data["raw_dose"]),bool),("logsoftplus","inverse")
                self.assertTrue(data["gt_id"])
                return None
            with self.assertRaisesRegex(ValueError,"未确认"):
                confirm_pair((samples("GT"),measured),directory,choose)
            self.assertEqual(calls,["GT","LP"])
            self.assertEqual(list(Path(directory).iterdir()),[])
            with self.assertRaisesRegex(ValueError,"确认"):
                confirm_pair((samples("GT"),measured),directory,None)

    def test_all_gt_families_roundtrip(self):
        x = np.linspace(0,255,35)
        data = dict(raw_dose=x,raw_depth=x/100)
        for name in GT_TYPES:
            fields,curves,_,errors,_ = fit("GT",data,x>=0,(name,"inverse"))
            self.assertFalse(errors,name)
            model = in_memory_gt(fields)
            np.testing.assert_allclose(model.dose_to_depth(x),curves[0].fn(x),atol=1e-9)
            np.testing.assert_allclose(model.depth_to_dose(model.dose_to_depth(x)),x,atol=1e-8)
            fields,curves,_,errors,_ = fit("GT",data,x>=0,("poly1",name))
            self.assertFalse(errors,name)
            np.testing.assert_allclose(in_memory_gt(fields).depth_to_dose(x/100),
                                       curves[1].fn(x/100),atol=1e-9)

    def test_lp_reload(self):
        gt = GTModel(RESULT/"GT.mat")
        data = measured(gt)
        self.assertEqual(data["gt_id"],gt.gt_id)
        for name in LP_TYPES:
            fields,c,_,errors,_ = fit("LP",data,data["valid_mask"],(name,))
            self.assertFalse(errors,name)
            buf = BytesIO()
            savemat(buf,fields)
            buf.seek(0)
            lp = load_lp(buf)
            f = np.linspace(0,.5,301)
            np.testing.assert_allclose(lp.mtf(f),c[0].fn(f))
            self.assertAlmostEqual(lp.mtf(0.),1.)
            self.assertEqual(lp.gt_id,gt.gt_id)
            bmp = convert_array(gt,np.arange(64).reshape(8,8)/10,"phase",lp_model=lp,pixel_um=.5)
            self.assertTrue(np.isfinite(lp.forward(bmp,.5)).all())

    def test_mask_range_and_mismatched_gt(self):
        raw = samples("GT")
        keep = raw["raw_dose"]>=52
        fields,_ = approved("GT",raw,lambda k,d:(keep,("logsoftplus","inverse")))
        gt = in_memory_gt(fields)
        self.assertEqual(gt.dose_limits[0],52.)
        self.assertAlmostEqual(gt.depth_to_dose(-1),52.)
        with self.assertRaisesRegex(ValueError,"GT 拟合模型不同"):
            convert_array(gt,np.ones((8,8)),"phase",lp_model=load_lp(RESULT/"LP.mat"))
        with self.assertRaisesRegex(ValueError,"回折"):
            approved("GT",raw,lambda k,d:(keep|~keep,("poly5","poly5")))
        p = measured(GTModel(RESULT/"GT.mat"))
        mask = p["valid_mask"].copy()
        mask[1] = False
        payload,points = approved("LP",p,lambda k,d:(mask,("lorentz",)))
        self.assertAlmostEqual(payload["lp_model"]["f_max"],1/3)
        self.assertEqual(len(points["mod"]),7)

    def test_manual_peaks(self):
        p = measured(GTModel(RESULT/"GT.mat"),prominence=[.005])
        self.assertEqual(p["peaks"].shape,(9,2))
        for (hi,lo),mod in zip(p["peaks"],p["all_mod"]):
            if hi>=0:
                self.assertAlmostEqual(mod,(p["dose_trace"][hi]-p["dose_trace"][lo])/(255*p["amp0"]))

    def test_compact_conversion(self):
        for k in ["GT","LP"]:
            p=RESULT/(k+".mat")
            self.assertLess(p.stat().st_size,4096)
            mat=loadmat(p,squeeze_me=True)
            self.assertIn(k.lower()+"_model",mat)
            self.assertNotIn("depth_um",mat)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"phase.bmp"
            bmp = convert_file(RESULT/"GT.mat",MEASURED/"results/phase.npy",path,
                               lp_file=RESULT/"LP.mat",predict=True)
            with Image.open(RESULT/"GT_LP.bmp") as im:
                np.testing.assert_array_equal(bmp,np.asarray(im))
            depth,height = map(np.load,prediction_paths(path))
            np.testing.assert_allclose(depth+height,GTModel(RESULT/"GT.mat").max_depth_um)

    def test_review_requires_fresh_check(self):
        try:
            root=tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        self.addCleanup(root.destroy)
        for k in ("GT","LP"):
            data = samples(k) if k=="GT" else measured(GTModel(RESULT/"GT.mat"))
            win=FitReview(root,k,data)
            other = "bernstein5" if k=="GT" else "lorentz"
            self.assertEqual(win.models,("logsoftplus","inverse") if k=="GT" else ("poly5",))
            self.assertEqual(len(win.scores.get_children()),len(GT_TYPES if k=="GT" else LP_TYPES))
            self.assertIn(win.models[0],win.detail.get("1.0","end"))
            root.update()
            self.assertTrue(win.submit.instate(["disabled"]))
            win.accept()
            self.assertIsNone(win.selection)
            for edit in (lambda: win.flip("4"),lambda: win.span[0].set(2),
                         lambda: win.names[0].set(other)):
                win.ok.set(True)
                win.toggle()
                self.assertTrue(win.submit.instate(["!disabled"]))
                edit()
                self.assertFalse(win.ok.get())
                self.assertTrue(win.submit.instate(["disabled"]))
            win.ok.set(True)
            win.toggle()
            win.submit.invoke()
            self.assertFalse(win.selection[0][4])
            self.assertEqual(win.selection[1][0],other)

    def test_shared_inverse_is_not_a_second_fit(self):
        raw = samples("GT")
        mask = np.ones(len(raw["raw_dose"]),bool)
        for name in ["softplus","logsoftplus","bernstein5"]:
            fields,curves,_,errors,_ = fit("GT",raw,mask,(name,"inverse"))
            self.assertFalse(errors)
            self.assertNotIn("gt_coeff",fields["gt_model"])
            g = in_memory_gt(fields)
            depths = np.linspace(*g.depth_limits,10001)
            np.testing.assert_allclose(g.depth_to_dose(depths),curves[1].fn(depths))
            np.testing.assert_allclose(g.dose_to_depth(g.depth_to_dose(depths)),depths,atol=1e-7)
        with self.assertRaisesRegex(ValueError,"回折"):
            fit("GT",raw,mask,("poly5","inverse"))

    def test_model_ranking_on_real_points(self):
        from model_selection import compare,description
        raw = samples("GT")
        mask = np.ones(len(raw["raw_dose"]),bool)
        rows,best,n = compare("GT",raw,mask)
        self.assertEqual((n,rows[0].name,best.name),(33,"logsoftplus","logsoftplus"))
        self.assertAlmostEqual(best.validation,.02644,places=4)
        self.assertTrue(np.isnan(next(r for r in rows if r.name=="poly5").validation))
        p = measured(GTModel(RESULT/"GT.mat"))
        rows,best,n = compare("LP",p,p["valid_mask"])
        self.assertEqual((n,best.name),(6,"poly5"))
        self.assertAlmostEqual(best.validation,.02082089,places=5)
        self.assertGreater(next(r for r in rows if r.name=="lorentz2").validation,best.validation)
        curve = fit("LP",p,p["valid_mask"],(best.name,))[1][0]
        self.assertIn("c0 = 1",description(curve))
        self.assertIn("c5",description(curve))
        mask[2:] = False
        self.assertIsNone(compare("GT",raw,mask)[1])

    def test_no_segmented_models_or_power_singularities(self):
        raw = samples("GT")
        gt = GTModel(RESULT/"GT.mat")
        lp = measured(gt)
        for name in ("linear","pchip","power1","power2"):
            self.assertNotIn(name,GT_TYPES+LP_TYPES)
            with self.assertRaises(ValueError):
                fit("GT",raw,np.ones(35,bool),(name,"inverse"))
            with self.assertRaises(ValueError):
                fit("LP",lp,lp["valid_mask"],(name,))
        with self.assertRaisesRegex(ValueError,"采样"):
            GTModel(RESULT/"legacy/GT.mat")
        with self.assertRaisesRegex(ValueError,"采样"):
            load_lp(RESULT/"legacy/LP.mat")
        for name in ("poly3","exp1","power1","pchip","linear"):
            buf = BytesIO()
            savemat(buf,dict(lp_model=dict(fit_type=name,mtf_coeff=[1,2,3,4],f_min=.02,f_max=.5)))
            buf.seek(0)
            with self.assertRaises(ValueError):
                load_lp(buf)

    def test_lp_single_expression_including_dc(self):
        p = measured(GTModel(RESULT/"GT.mat"))
        x = np.linspace(0,.5,5001)
        for name in LP_TYPES:
            _,curves,_,errors,_ = fit("LP",p,p["valid_mask"],(name,))
            self.assertFalse(errors)
            c = curves[0].coeff
            if name.startswith("poly"):
                expected = np.polyval(c,x)
            elif name.startswith("exp"):
                expected = sum(a*np.exp(b*x) for a,b in c.reshape(-1,2))
            elif name=="gaussian":
                expected = np.exp(-c[0]*x**2)
            else:
                expected = (1+c[0]*x**2)**(-c[1] if len(c)==2 else -1)
            self.assertAlmostEqual(expected[0],1.)
            self.assertGreater(expected.min(),0.)
            self.assertLessEqual(np.diff(expected).max(),1e-10)
            np.testing.assert_allclose(curves[0].fn(x),expected,atol=1e-12)

    def test_closed_form_inverse_and_derivative(self):
        raw = samples("GT")
        fields,curves,_,_,_ = fit("GT",raw,np.ones(35,bool),("logsoftplus","inverse"))
        model = in_memory_gt(fields)
        a,k,h,d,b = curves[0].coeff
        x = np.linspace(0,255,10001)
        s = np.log1p(np.exp(k*(x-h)))
        derivative = a*b*k/((1+b*s)*(1+np.exp(-k*(x-h))))
        self.assertTrue(np.all(derivative>0))
        depth = d+a*np.log1p(b*s)
        np.testing.assert_allclose(model.dose_to_depth(x),depth,atol=1e-14)
        np.testing.assert_allclose(model.depth_to_dose(depth),x,atol=1e-11)
        from fitting import invert_forward
        # Increasing cubic with a stationary point has no differentiable inverse there.
        with self.assertRaisesRegex(ValueError,"斜率为零"):
            invert_forward("poly3",np.array([1.,-3,3,0]),[0,2])
