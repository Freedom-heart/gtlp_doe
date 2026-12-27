"""Fast checks of the published 1227 models, saved BMPs and channel order."""
import csv
import unittest

import numpy as np

from calibrate_1227 import DATA, LP, LP_HASH, verify
from patterns import Pattern
from converter import GTModel, load_lp
from surnames_1227 import CASES, audit, planes_for


class Measured1227(unittest.TestCase):
    def test_models_and_frequencies(self):
        verify(LP, LP_HASH)
        design = Pattern.load(DATA/"pattern.json")
        gt = GTModel(DATA/"calibration/GT.mat")
        lp = load_lp(DATA/"calibration/LP.mat")
        self.assertEqual(gt.pattern_id, design.identity)
        self.assertEqual(lp.gt_id, gt.gt_id)
        self.assertEqual(lp.pattern_id, design.identity)
        self.assertEqual(lp.f_max, .5)
        freq = np.linspace(0, lp.f_max, 1025)
        response = lp.fitted(freq)
        self.assertTrue(np.all(np.diff(response)<=0))
        self.assertTrue(np.all(response>0))
        self.assertAlmostEqual(response[0],1.)
        with (DATA/"calibration/bands.csv").open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        np.testing.assert_allclose([float(r["frequency_per_um"]) for r in rows],
                                   1/np.asarray(design.periods_um))
        self.assertTrue(all(float(r["reviewed_r2"])>.8 for r in rows))

    def test_bmp_replay_and_identity(self):
        files = sorted((DATA/"targets").glob("*.png"))
        for name, distances, ids in CASES:
            with self.subTest(name=name):
                planes = planes_for("650 520 450", distances, None, product=True)
                targets = [files[i-1] for i in ids]
                rows = audit(DATA/name, planes, targets)
                self.assertEqual(len(rows), 3 if name=="single" else 6)
                for _, path, wave, distance, start, mse, corr, other, *_ in rows:
                    index = (650,520,450).index(wave) + (3 if distance==3 else 0)
                    self.assertIn("赵钱孙李周吴"[index],path)
                    self.assertLess(mse,start)
                    self.assertGreater(corr,other)
