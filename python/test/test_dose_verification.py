import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from long_range_1227 import GT, LP, Process, projected_process, setup
from simulation_ui import block_match, read_dose, simulate


class DoseCheck(unittest.TestCase):
    def test_projection(self):
        a = np.random.default_rng(2).uniform(0,255,(32,32)).astype('f')
        exposed = a.repeat(2,0).repeat(2,1)
        filtered = Process(GT,LP,(64,64),.5).filter(exposed)
        np.testing.assert_allclose(projected_process(32).filter(a),
                                   filtered.reshape(32,2,32,2).mean((1,3)),atol=.0001)

    def test_repeat(self):
        planes, targets = setup("single")
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            a = np.arange(1024,dtype=np.uint8).reshape(32,32)
            b = a.repeat(2,0).repeat(2,1)
            Image.fromarray(b).save(root/"b.bmp")
            np.save(root/"a.npy",a)
            results = []
            for name,repeat in [("a.npy",2),("b.bmp",1)]:
                out = root/name[0]
                simulate(root/name,GT,LP,out,planes[:1],pitch=.5,length=.032,
                         targets=targets[:1],verify=True,repeat=repeat,arrays=False)
                self.assertFalse((out/"height_um.npy").exists())
                results.append(json.loads((out/"simulation.json").read_text(encoding="utf8")))
            self.assertEqual(results[0]["planes"],results[1]["planes"])
            for key in ("blocks_equal","exposure_sha256","mean_mse"):
                self.assertEqual(results[0]["verification"][key],results[1]["verification"][key])
            self.assertEqual(block_match(b),1)
            b[0,0] = 1
            self.assertLess(block_match(b),1)
            np.save(root/"a.npy",a.astype(float))
            with self.assertRaises(ValueError):
                read_dose(root/"a.npy")
