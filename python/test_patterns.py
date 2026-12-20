"""Regression tests for the two provided rasters and generated instrument exports."""
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from audit_0920 import audit
from calibrate import calibrate_pair
from demo import instrument_pair
from converter import GTModel, convert_file, prediction_paths
from patterns import Pattern
from review import EXAMPLES, MEASURED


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
                gt, lp = calibrate_pair(Pattern.load(path),root/"gt.csv",root/"lp.csv",root)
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

    def test_0920_frequency_mismatch(self):
        with tempfile.TemporaryDirectory() as folder:
            rows = audit(Path(folder)/"audit.csv")
        self.assertEqual(len(rows),9)
        self.assertEqual(rows[0][-2],"")
        for row, period in zip(rows[1:4],(2,3,4)):
            self.assertLess(row[4],.1)
            self.assertGreater(row[6],.55)
            self.assertAlmostEqual(row[7],period,delta=.06)
        self.assertEqual(GTModel(MEASURED/"results/GT_0920.mat").pixel_um,1.)
