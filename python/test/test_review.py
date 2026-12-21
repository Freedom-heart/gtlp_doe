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
from restore_gt import LP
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
