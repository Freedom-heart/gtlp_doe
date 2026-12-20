import sys
from pathlib import Path
import tempfile
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from calibration import read_measurement, gt_map, lp_trace


class InstrumentTests(unittest.TestCase):
    def test_lext_csv(self):
        header = ("System Name = ,,\nX resolution (Xcv) = ,0.125601,\n"
                  "Y resolution (Ycv) = ,0.125000,\nDataLine,Pos = 0,Pos = 1,\n")
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)/"gt.csv"
            p.write_text(header + "".join(f"{i/8},{i},{i+3},\n" for i in range(20)), encoding="utf-8-sig")
            data, step = read_measurement(p)
            self.assertEqual(step, {"X": .125601, "Y": .125})
            self.assertEqual(gt_map(data, True).shape, (2,20))
            np.testing.assert_array_equal(data[:, -1], np.arange(20)+3)
            p.write_text(header + "".join(f"{i/8},{i},\n" for i in range(20)), encoding="utf-8-sig")
            x, h = lp_trace(read_measurement(p)[0])
            np.testing.assert_array_equal(h, np.arange(20))
            np.testing.assert_array_equal(x, np.arange(20)/8)
