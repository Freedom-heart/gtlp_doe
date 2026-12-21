"""Check that the saved curves explain the same measurements as the models."""
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from scipy.io import loadmat

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from calibrate import calibrate_pair
from calibration import depth_trace, lp_trace, read_measurement
from curves import plot
from patterns import Pattern
from restore_gt import GT, LP
from review import EXAMPLES

RESULT = Path(__file__).with_name("result")/"legacy"


class ReviewTest(unittest.TestCase):
    def test_gt_samples_match_levelled_windows(self):
        gt = loadmat(RESULT/"GT.mat", squeeze_me=True)
        self.assertEqual(len(gt["distance_um"]),30373)
        self.assertEqual(len(gt["windows_um"]),35)
        edges = np.searchsorted(gt["distance_um"],gt["windows_um"])
        samples = np.array([np.median(gt["depth_um"][a:b]) for a,b in edges])
        if gt["descending"]:
            samples = samples[::-1]
        np.testing.assert_allclose(samples-samples[0],gt["raw_depth"])
        self.assertEqual(gt["raw_dose"].size,35)
        self.assertEqual(gt["dep_list"].size,32)
        self.assertGreater(np.diff(gt["dep_list"]).min(),0)

    def test_lp_matches_raw_trace_and_all_nine_windows(self):
        lp = loadmat(RESULT/"LP.mat", squeeze_me=True, mat_dtype=True)
        x,h = lp_trace(read_measurement(LP)[0])
        np.testing.assert_allclose(lp["distance_um"],x)
        np.testing.assert_allclose(lp["depth_um"],depth_trace(x,h,[35,790]))
        np.testing.assert_array_equal(lp["valid_mask"], [False]+[True]*8)
        np.testing.assert_array_equal(lp["windows_um"],lp["all_bands_um"])
        np.testing.assert_array_equal(lp["windows_um"][lp["valid_mask"]],lp["bands_um"])
        for band in range(9):
            view = plot("LP",lp,True,band=band)
            self.assertIsNotNone(view.getbbox())

    def test_existing_png_protected(self):
        directory = EXAMPLES/"patterns/2um/measurements"
        with tempfile.TemporaryDirectory() as temp:
            png = Path(temp)/"LP_review.png"
            png.write_bytes(b"existing review")
            with self.assertRaises(FileExistsError):
                calibrate_pair(Pattern.preset(2),directory/"gt.csv",directory/"lp.csv",temp)
            self.assertEqual(png.read_bytes(),b"existing review")
            self.assertFalse((Path(temp)/"GT.mat").exists())

    def test_real_lp_without_file_fingerprint(self):
        from calibration import lp_depth,layout_bands,calibrate_lp
        from converter import GTModel
        x,h = lp_trace(read_measurement(LP)[0])
        plan = Pattern.preset(.5)
        with self.assertRaisesRegex(ValueError,"698.50"):
            layout_bands(x,depth_trace(x,h),plan)
        depth,refs = lp_depth(x,h,plan)
        self.assertTrue(17<refs[0]<57 and 760<refs[1]<827)
        gt = GTModel(RESULT.parent/"GT.mat")
        lp,_ = calibrate_lp(x,depth,gt,design=plan,allow_weak=[1])
        np.testing.assert_array_equal(lp["valid_mask"],[False]+[True]*8)
        forced = [35,790]
        np.testing.assert_array_equal(lp_depth(x,h,plan,forced)[0],depth_trace(x,h,forced))
        with self.assertRaisesRegex(ValueError,"条带"):
            layout_bands(x,depth,Pattern.preset(2))

    def test_automatic_gt_with_lp_tail(self):
        from calibration import gt_depth,calibrate_gt,instrument_spacing
        data = loadmat(RESULT/"GT.mat",squeeze_me=True)
        x = data["distance_um"]
        z = -data["depth_um"]-.0005*x
        spacing = instrument_spacing(np.column_stack([x,z]),dict(X=.125601,Y=.125))
        self.assertEqual(spacing,dict(X=.125,Y=.125601))
        plan = Pattern.preset(.5)
        d,refs = gt_depth(x,z,plan)
        self.assertTrue(refs[0]<35 and 3656<refs[1]<3696)
        gt,_ = calibrate_gt(x,d,design=plan)
        self.assertAlmostEqual(gt["dep_list"][-1],3.0338,delta=.005)

    @unittest.skipUnless(GT.is_file(),"运行 python test/restore_gt.py 还原 0920 原始 GT 后可验证整套流程")
    def test_raw_pair_with_and_without_reviewed_windows(self):
        from calibrate import confirm_pair,extract,prepare_pair
        from converter import GTModel,convert_file,load_lp
        from model_selection import compare
        from review import MEASURED

        def fixture(kind,data):
            mask = np.ones(len(data["raw_depth"]),bool) if kind=="GT" else data["valid_mask"]
            _,best,_ = compare(kind,data,mask)
            self.assertIsNotNone(best)
            return mask,(best.name,"inverse") if kind=="GT" else (best.name,)

        with tempfile.TemporaryDirectory() as tmp:
            preset = Pattern.preset(.5)
            config = Pattern.load(EXAMPLES/"patterns/0.5um/pattern.json")
            for mode,plan in [("preset",preset),("json",config),("automatic",preset)]:
                with self.subTest(mode=mode):
                    path = Path(tmp)/mode
                    auto = mode=="automatic"
                    samples = extract(plan,GT,LP,{},{}) if auto else prepare_pair(plan,GT,LP,path)
                    g,p = confirm_pair(samples,path,fixture)
                    np.testing.assert_array_equal(p["valid_mask"],[False]+[True]*8)
                    self.assertAlmostEqual(g["dep_max"],3.0338,delta=.005)
                    model = GTModel(path/"GT.mat")
                    lp = load_lp(path/"LP.mat")
                    self.assertEqual(model.gt_id,lp.gt_id)
                    self.assertEqual(lp.f_max,.5)
                    stats = {}
                    bmp = convert_file(path/"GT.mat",MEASURED/"results/phase.npy",path/"GT_LP.bmp",
                                       lp_file=path/"LP.mat",report=stats)
                    self.assertEqual(bmp.shape,(256,256))
                    self.assertTrue(np.isfinite(stats["rmse"]))
                    if mode=="preset":
                        reference = bmp
                    elif mode=="json":
                        np.testing.assert_array_equal(reference,bmp)
