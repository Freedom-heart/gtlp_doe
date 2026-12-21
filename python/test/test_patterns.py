"""Regression tests for the two provided rasters and generated instrument exports."""
import sys
from contextlib import closing
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from audit_0920 import audit
from calibrate import calibrate_pair
from demo import instrument_pair
from converter import GTModel, convert_file, prediction_paths, load_lp
from patterns import Pattern
from review import EXAMPLES, MEASURED, reviewed_design


def approve_example(kind,data):
    if kind=="GT":
        return np.ones(len(data["raw_dose"]),bool),("bernstein5","inverse")
    return data["valid_mask"],("lorentz2",)


class PatternTests(unittest.TestCase):
    def test_original_masks(self):
        for width in (.5,1):
            directory = EXAMPLES/"patterns"/f"{width}um"
            with Image.open(next(directory.glob("26*.bmp"))) as reference:
                np.testing.assert_allclose(Pattern.preset(width).raster(), np.asarray(reference),
                                           atol=1,rtol=0)
            self.assertEqual(Pattern.preset(width).identity, Pattern.load(directory/"pattern.json").identity)

    def test_undersampling_and_layout(self):
        with self.assertRaisesRegex(ValueError,"不足两个像素"):
            Pattern.preset(1,1,1)
        for width in (.5,1,2):
            plan = Pattern.preset(width)
            self.assertEqual(plan.periods_um[0], 2*width)
            self.assertEqual(len(list(plan.bands())),9)

    def test_pattern_to_csv_to_height(self):
        for design in [Pattern.preset(v) for v in (.5,1,2)] + [Pattern.preset(1,.25,1.5)]:
            with self.subTest(pixel=design.pixel_um), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                path = design.generate(root)
                instrument_pair(root, design)
                gt, lp = calibrate_pair(Pattern.load(path),root/"gt.csv",root/"lp.csv",root, choose=approve_example)
                np.testing.assert_allclose(gt["dep_list"],gt["dose"]/127.5)
                np.testing.assert_allclose(lp["f0"],1/np.asarray(design.periods_um))
                self.assertEqual(lp["pattern_id"],gt["pattern_id"])
                self.assertTrue((lp["fit_r2"] > .8).all())
                source, bmp = root/"height.npy",root/"exposure.bmp"
                np.save(source,np.ones((64,64)))
                convert_file(root/"GT.mat",source,bmp,"height_um",root/"LP.mat",predict=True)
                depth, height = map(np.load,prediction_paths(bmp))
                np.testing.assert_allclose(height+depth,2.)
                np.testing.assert_allclose(height,1.,atol=.01)
                with self.assertRaisesRegex(ValueError,"曝光像素"):
                    convert_file(root/"GT.mat",source,bmp,"height_um",root/"LP.mat",pixel_um=3)

    def test_0920_corrected_periods(self):
        with tempfile.TemporaryDirectory() as folder:
            rows = audit(Path(folder)/"audit.csv")
        self.assertEqual(len(rows),9)
        self.assertEqual(rows[0][-2],"")
        for row, period in zip(rows[1:4],(2,3,4)):
            self.assertLess(row[4],.1)
            self.assertGreater(row[6],.55)
            self.assertAlmostEqual(row[7],period,delta=.06)
        design = Pattern.preset(.5)
        self.assertEqual(reviewed_design(design).identity, design.identity)
        with self.assertRaisesRegex(ValueError, "0.5 μm"):
            reviewed_design(Pattern.preset(1))
        self.assertEqual([row[5] for row in rows], list(design.periods_um))
        self.assertAlmostEqual(rows[0][6], .0427, places=4)

    def test_0920_model_and_compensation(self):
        folder = MEASURED/"results"
        gt_path, lp_path = folder/"GT_0920.mat", folder/"LP_0920.mat"
        gt, lp = GTModel(gt_path), load_lp(lp_path)
        self.assertEqual(gt.pixel_um, .5)
        self.assertEqual(lp.pixel_um, .5)
        self.assertEqual(lp.pattern_id, Pattern.preset(.5).identity)
        self.assertEqual(gt.pattern_id, lp.pattern_id)
        self.assertEqual(lp.f_max, .5)
        self.assertEqual(gt.mode,"logsoftplus / inverse")
        self.assertEqual(lp.kind,"poly5")
        self.assertEqual(lp.gt_id,gt.gt_id)
        points = np.loadtxt(Path(__file__).parent/"result/LP_points.csv",delimiter=",",
                            skiprows=1,usecols=(0,3))
        np.testing.assert_array_equal(points[:,1],[0]+[1]*8)
        np.testing.assert_array_equal(points[:,0],[1,2,3,4,6,8,10,16,60])
        with tempfile.TemporaryDirectory() as folder_name:
            bmp = Path(folder_name)/"test.bmp"
            report = {}
            convert_file(gt_path,folder/"phase.npy",bmp,lp_file=lp_path,report=report,predict=True)
            self.assertEqual(report["max_gain"],3.5)
            self.assertAlmostEqual(report["rmse"],.50080940,places=6)
            with Image.open(folder/"GT_LP.bmp") as expected, closing(Image.open(bmp)) as actual:
                np.testing.assert_array_equal(np.asarray(actual),np.asarray(expected))
            for actual,expected in zip(prediction_paths(bmp),prediction_paths(folder/"GT_LP.bmp")):
                np.testing.assert_allclose(np.load(actual),np.load(expected))
            with self.assertRaisesRegex(ValueError, "曝光像素"):
                convert_file(gt_path,folder/"phase.npy",bmp,lp_file=lp_path,pixel_um=1.)
