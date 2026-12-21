"""Run with python -B -m unittest discover -s python/test."""
import sys
from contextlib import closing
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image
from scipy.io import savemat

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from calibration import (auto_line, calibrate_gt, calibrate_lp, depth_trace,
                         gt_map, lp_trace, profile, read_measurement)
from converter import GTModel, convert_array, convert_file, load_lp
from demo import simulate
from fitting import fit


class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.folder = Path(temp.name)/"sim"
        simulate(cls.folder)
        data, spacing = read_measurement(cls.folder/"gt.txt")
        cls.z = gt_map(data, True)
        cls.spacing = spacing
        cls.gt_file = cls.folder/"gt.mat"
        cls.lp_file = cls.folder/"lp.mat"
        x, h = profile(cls.z, auto_line(cls.z), spacing["X"], spacing["Y"])
        cls.gt_data, _ = calibrate_gt(x, depth_trace(x, h))
        savemat(cls.gt_file,fit("GT",cls.gt_data,np.ones(35,bool),("bernstein5","inverse"))[0])
        cls.gt = GTModel(cls.gt_file)
        cls.x, cls.h = lp_trace(read_measurement(cls.folder/"lp.csv")[0])
        cls.periods = np.array([2, 3, 4, 5, 6, 8, 10, 16, 60])
        cls.lp_data, cls.bands = calibrate_lp(cls.x, depth_trace(cls.x, cls.h), cls.gt, cls.periods)
        savemat(cls.lp_file,fit("LP",cls.lp_data,cls.lp_data["valid_mask"],("exp1",))[0])

    def model(self, fit, coeff, f_max=.5):
        path = self.folder/"model.mat"
        savemat(path, dict(lp_model=dict(fit_type=fit, mtf_coeff=coeff, f_max=f_max)))
        return load_lp(path)

    def test_gt_orientation_and_tilt(self):
        self.assertEqual(self.spacing, {"X": .5, "Y": .5})
        for z in [self.z, self.z[:, ::-1], self.z.T]:
            x, h = profile(z, auto_line(z), .5, .5)
            data, _ = calibrate_gt(x, depth_trace(x, h))
            self.assertEqual(len(data["dep_list"]), 35)
            np.testing.assert_allclose(data["dep_list"], data["dose"]/127.5, atol=.008)

    def test_lp_separation_and_reversed_scan(self):
        predicted = np.exp(-2/self.periods)
        np.testing.assert_allclose(self.lp_data["mod"], predicted, atol=.01)
        self.assertTrue(np.all(self.lp_data["fit_r2"] > .99))
        data, _ = calibrate_lp(self.x, depth_trace(self.x, self.h[::-1]), self.gt, self.periods[::-1])
        np.testing.assert_allclose(data["mod"], predicted[::-1], atol=.01)

    def test_manual_windows(self):
        x, h = profile(self.z, [[0, 8], [self.z.shape[1]-1, 8]], .5, .5)
        data, _ = calibrate_gt(x, depth_trace(x, h, [5, 4060]), markers=[55, 4015])
        self.assertAlmostEqual(data["dep_list"][-1], 2., places=2)
        x, h = lp_trace(self.h, .1)
        data, _ = calibrate_lp(x, depth_trace(x, h), self.gt, self.periods, bands=self.bands)
        np.testing.assert_allclose(data["mod"], self.lp_data["mod"], atol=.005)

    def test_full_conversion(self):
        source = self.folder/"phase.npy"
        out = self.folder/"dose.bmp"
        plain = convert_file(self.gt_file, source, out)
        baseline = convert_file(self.gt_file, source, out, lp_file=self.lp_file,
                                pixel_um=.25, max_gain=1)
        np.testing.assert_array_equal(baseline, plain)
        report = {}
        corrected = convert_file(self.gt_file, source, out, lp_file=self.lp_file, pixel_um=.25, report=report)
        with closing(Image.open(out)) as image:
            self.assertEqual(image.format, "BMP")
            np.testing.assert_array_equal(corrected, np.asarray(image))
        self.assertEqual(report["dose_clipped"], 0)
        before, after = [abs(np.fft.fft2(a)) for a in [plain, corrected]]
        self.assertAlmostEqual(after[0, 32]/before[0, 32], np.exp(-load_lp(self.lp_file).coeff[1]/2), delta=.04)
        self.assertAlmostEqual(after[4, 0]/before[4, 0], np.exp(-load_lp(self.lp_file).coeff[1]/16), delta=.04)
        self.assertLess(abs(plain.mean()-corrected.mean()), .1)

    def test_adaptive_scores_only_quantized_images_against_full_fft(self):
        # Independent 2-D reconstruction, including odd widths and the Nyquist column.
        rng = np.random.default_rng(2026)
        for shape, cutoff in [((35, 47), .32), ((33, 48), .55), ((300, 20), .25)]:
            model = self.model("poly2", [0., -1.7, 1.04], cutoff)
            dose = rng.uniform(8., 250., size=shape)
            report, ticks = {}, []
            result = model.render(dose, 1., report=report, progress=lambda *args: ticks.append(args))
            caps = (1.5, 2., 2.5, 3., 3.5, 4.)
            self.assertEqual(ticks, [(i, 6, cap) for i, cap in enumerate(caps, 1)])
            f = np.hypot(np.fft.fftfreq(shape[0])[:, None], np.fft.fftfreq(shape[1]))
            band = f <= cutoff
            h = np.clip(1.04-1.7*f, 0, 1)
            h[0, 0] = 1
            target = np.fft.ifft2(np.fft.fft2(dose)*band).real
            candidates = []
            for cap, trial in zip(caps, report["scan"]):
                gain = np.ones(shape)
                gain[band] = np.minimum(1./h[band], cap)
                raw = np.fft.ifft2(np.fft.fft2(dose)*gain).real
                clipped = np.count_nonzero((raw < 0) | (raw > 255))
                self.assertGreater(clipped, 0)
                expected = np.clip(raw, 0, 255).astype(np.uint8)
                simulated = np.fft.ifft2(np.fft.fft2(expected)*h*band).real
                rmse = np.sqrt(np.mean((simulated-target)**2))
                self.assertEqual(trial["max_gain"], cap)
                self.assertAlmostEqual(trial["rmse"], rmse, places=10)
                self.assertEqual(trial["dose_clipped"], clipped)
                self.assertAlmostEqual(trial["clip_ratio"], clipped/dose.size)
                candidates.append((rmse, clipped, cap, expected))
            winner = min(candidates)
            self.assertEqual(report["max_gain"], winner[2])
            np.testing.assert_array_equal(result, winner[3])

    def test_export_matches_winning_manual_cap(self):
        source = self.folder/"phase.npy"
        out = self.folder/"auto.bmp"
        report = {}
        convert_file(self.gt_file, source, out, lp_file=self.lp_file, pixel_um=.25, report=report)
        self.assertEqual(len(report["scan"]), 6)
        fixed = {}
        other = self.folder/"manual.bmp"
        convert_file(self.gt_file, source, other, lp_file=self.lp_file, pixel_um=.25,
                     max_gain=str(report["max_gain"]), report=fixed)
        self.assertEqual(out.read_bytes(), other.read_bytes())
        self.assertEqual(len(fixed["scan"]), 1)
        self.assertEqual(report["rmse"], fixed["rmse"])

    def test_scan_tie_and_no_lp(self):
        report = {}
        lp = self.model("exp1", [1., -2])
        dose = np.full((12, 16), 125.25)
        image = lp.render(dose, .5, report=report)
        self.assertEqual(report["max_gain"], 1.5)
        self.assertAlmostEqual(report["rmse"], .25)
        np.testing.assert_array_equal(image, 125)
        for bad in (0., "x", "nan", "inf"):
            with self.assertRaisesRegex(ValueError, "增益上限"):
                lp.render(dose, .5, max_gain=bad)
        plain = convert_array(self.gt, dose/128., "depth_um", report=report)
        np.testing.assert_array_equal(plain, self.gt.depth_to_dose(dose/128.).astype(np.uint8))
        self.assertNotIn("scan", report)

    def test_matlab_fit_types(self):
        f = np.array([.125, .25, .5])
        for kind, coeff, expected in [
            ("exp1", [1, -2], np.exp(-2*f)),
            ("exp2", [.4, -2, .6, -4], .4*np.exp(-2*f)+.6*np.exp(-4*f)),
            ("poly2", [1, -2, 1], (1-f)**2),
            ("poly3", [-1, 0, 0, 1], 1-f**3),
            ("poly5", [-1, 0, 0, 0, 0, 1], 1-f**5),
        ]:
            np.testing.assert_allclose(self.model(kind, coeff).mtf(f), expected)

    def test_frequency_units_cap_dc_and_cutoff(self):
        model = self.model("exp1", [.1, 0], .3)
        y, x = np.indices((35, 80))
        low = 5*np.cos(2*np.pi*(x/8+y/7))
        high = 7*np.sin(2*np.pi*x/2.5)
        z = 100 + low + high
        np.testing.assert_allclose(model.correct(z, 1., 3.), 100 + 3*low + high, atol=1e-9)
        np.testing.assert_allclose(model.correct(z, .5), z, atol=1e-9)
        np.testing.assert_allclose(model.correct(z, 1., 1.), z)

    def test_matlab_gt_and_modes(self):
        p = self.folder/"poly.mat"
        savemat(p, dict(gt_model=dict(dose_x=[0, 255], dose_coeff=[2/255, 0],
                                      gt_x=[0, 2], gt_coeff=[127.5, 0])))
        gt = GTModel(p)
        gray = np.array([[0, 64], [128, 255]])
        phase = gray/255*2*np.pi
        h = gray/255*.65/.62
        for mode, a in [("gray_phase", gray), ("phase", phase), ("height_um", h),
                        ("height_m", h/1e6), ("depth_um", 2-h)]:
            np.testing.assert_array_equal(convert_array(gt, a, mode), (127.5*(2-h)).astype("uint8"))

    def test_reject_bad_data(self):
        with self.assertRaisesRegex(ValueError, "像素"):
            convert_file(self.gt_file, self.folder/"phase.npy", self.folder/"x.bmp", lp_file=self.lp_file)
        with self.assertRaisesRegex(ValueError, "MTF"):
            self.model("poly2", [0, 0, -1]).correct(np.ones((8, 8)), .5)
        with self.assertRaises(ValueError):
            self.model("exp1", [1])
        with self.assertRaises(ValueError):
            lp_trace(self.z)
        with self.assertRaises(ValueError):
            gt_map(self.h)
        with self.assertRaises(ValueError):
            calibrate_lp(self.x, depth_trace(self.x, self.h), self.gt, self.periods[::-1])
        with self.assertRaises(ValueError):
            lp_trace(self.h)

    def test_clipping_report(self):
        lp = self.model("exp1", [.1, 0])
        depth = np.tile([-.1, 3.], (8, 4))
        report = {}
        result = convert_array(self.gt, depth, "depth_um", lp_model=lp, pixel_um=1., report=report)
        self.assertEqual((report["depth_clipped"], report["dose_clipped"]), (64, 64))
        np.testing.assert_array_equal(result, np.tile([0, 255], (8, 4)))


if __name__ == "__main__":
    unittest.main()
