"""One floating forward per step, including on the SSH worker."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import numpy as np
from PIL import Image

from planes_demo import CASES, DATA
from simulation_ui import planes_for, simulate
from optics import objective, Process


class PlaneTests(unittest.TestCase):
    def setUp(self):
        self.gray = np.random.default_rng(7).integers(80, 180, (25, 32), dtype=np.uint8)
        self.proc = Process(DATA/"GT.mat", DATA/"LP.mat", self.gray.shape, .5)
        self.files = sorted((DATA/"point").glob("*.png"))

    def cases(self):
        for name, waves, distances, cross, ids in CASES:
            planes = planes_for(waves, distances, None, "100", cross)
            paths = [self.files[i-1] for i in ids]
            self.assertEqual([p.name.split("_", 1)[1] for p in paths],
                             [f"{p.nm:g}nm_{p.mm:g}mm.png" for p in planes])
            targets = []
            for path in paths:
                with Image.open(path) as im:
                    arr = np.array(im.convert("L").resize((32,25), Image.Resampling.LANCZOS), float)
                targets.append(.5*arr/arr.mean())
            yield name, planes, paths, targets

    def test_export(self):
        for name, planes, paths, targets in self.cases():
            with self.subTest(name=name), TemporaryDirectory() as tmp:
                root = Path(tmp)
                bmp = root/"input.bmp"
                Image.fromarray(self.gray).save(bmp)
                with patch("optics.objective", wraps=objective) as forward:
                    simulate(bmp, DATA/"GT.mat", DATA/"LP.mat", root, planes, .5,
                             targets=paths, steps=4, rate=.37)
                self.assertEqual(forward.call_count, 5)
                self.assertTrue(all(call.args[1].dtype.kind=="f" for call in forward.call_args_list))
                meta = json.loads((root/"simulation.json").read_text(encoding="utf8"))
                report = meta["optimization"]
                self.assertEqual(meta["float_mse"], report["loss_history"])
                self.assertNotIn("rounded_mse", meta)
                self.assertEqual(len(meta["planes"]), len(paths))
                with (root/"optimized.bmp").open("rb") as stream, Image.open(stream) as im:
                    self.assertEqual(im.mode, "L")
                    pixels = np.array(im)
                for i,(plane,target) in enumerate(zip(planes,targets)):
                    mse,_ = objective(self.proc,pixels,[plane],[target],[None],False)
                    self.assertAlmostEqual(mse,meta["planes"][i]["mse"])
                verified = np.mean([p["mse"] for p in meta["planes"]])
                self.assertAlmostEqual(verified, report["verified_loss"])
                self.assertAlmostEqual(verified-meta["float_mse"][-1],report["quantization_delta"])
                self.assertLess(verified,meta["float_mse"][0])

    def test_worker(self):
        try:
            import torch
        except ImportError:
            self.skipTest("optional torch")
        from gpu_worker import solve
        from remote import package
        from torch_process import DirectWrite
        torch.set_num_threads(1)
        for name, planes, _, targets in self.cases():
            with self.subTest(name=name), TemporaryDirectory() as tmp:
                root = Path(tmp)
                with (root/"job.zip").open("w+b") as fp:
                    package(fp,self.proc,self.gray,planes,targets,4,.37,interval=1)
                    with ZipFile(fp) as archive:
                        archive.extractall(root)
                scores = []
                with patch.object(DirectWrite, "forward", autospec=True,
                                  side_effect=DirectWrite.forward) as forward:
                    final = solve(root,torch.device("cpu"),lambda i,v,f:scores.append(v))
                self.assertEqual(forward.call_count,5)
                self.assertEqual(len(scores),5)
                self.assertTrue(np.any(final!=np.rint(final)))
                value,_ = objective(self.proc,final,planes,targets,[None]*len(planes),False)
                self.assertAlmostEqual(value,scores[-1],places=5)
                self.assertLess(value,scores[0])
