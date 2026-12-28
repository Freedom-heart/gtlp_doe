"""Desktop smoke test with real Tk widgets and simulated file selection."""
import sys
from contextlib import closing
from pathlib import Path
import time
import tempfile
from PIL import Image
from scipy.io import loadmat
import numpy as np
import tkinter as tk
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from review import EXAMPLES, MEASURED
from app import App
from test_patterns import approve_example
from demo import simulate


class DesktopTest(unittest.TestCase):
    def setUp(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(root.destroy)
        patcher = patch("calibration_ui.choose_model",side_effect=lambda parent,k,d:approve_example(k,d))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.root = root
        self.app = App(root)
        self.pattern, self.cal, self.convert,self.sim = self.app.pages
        root.update()

    @patch("app.messagebox.showinfo")
    @patch("app.messagebox.showerror")
    def test_fourth_tool(self,error,info):
        self.pattern.recipe.half_two()
        self.cal.recipe.half_two()
        self.assertEqual(self.pattern.recipe.design().identity,self.cal.recipe.design().identity)
        self.click_nav(3)
        p = self.sim
        data = Path(__file__).with_name("result")
        with tempfile.TemporaryDirectory() as folder:
            p.bmp.set(str(data/"GT_LP.bmp"))
            p.gt.set(str(data/"GT.mat"))
            p.lp.set(str(data/"LP.mat"))
            p.out.set(folder)
            p.z.set("1 10")
            p.inverse.set(True)
            p.toggle()
            p.steps.set("2")
            p.paths.insert("end",(str(data/"optics/ring.png")+"\n")*2)
            self.submit(p)
            error.assert_not_called()
            self.assertEqual(len(p.items),2)
            p.menu.current(1)
            p.preview()
            self.assertTrue(all(hasattr(v,"photo") for v in p.views))
            self.assertTrue((Path(folder)/"optimized.bmp").is_file())

    @patch("app.messagebox.showinfo")
    @patch("app.messagebox.showerror")
    def test_ideal_point(self,error,info):
        self.click_nav(3)
        p = self.sim
        p.ideal.set(True)
        p.change_mode()
        p.point_example()
        p.product.set(True)
        p.z.set("1 2")
        p.size.set("64")
        p.length.set("")
        p.pitch.set("1")
        p.steps.set("3")
        p.interval.set("2")
        p.mode.set("自定义")
        p.expression.set("rrmsd + 0.25*(goal-energy)**2")
        p.energy.set("40")
        p.goal.set("35")
        p.remote.command.set("ssh -p 2222 name@node@gpu.example.com")
        p.remote.parse()
        self.assertEqual(p.remote.user.get(),"name@node")
        target = Path(__file__).with_name("result")/"optics/ring.png"
        p.paths.insert("end",(str(target)+"\n")*6)
        with tempfile.TemporaryDirectory() as tmp:
            p.out.set(tmp)
            self.submit(p)
            error.assert_not_called()
            self.assertEqual(len(p.items),6)
            self.assertEqual(p.active,4)
            self.assertEqual(p.details["optimization"]["target_mean"],.4)
            self.assertAlmostEqual(p.details["optimization"]["verified_loss"],
                                   min(p.monitor.values_list))
            self.assertEqual([i for i,_ in p.monitor.frames],[0,2,3])
            p.section(3)
            self.root.update()
            p.monitor.scrub("0")
            self.assertFalse(p.monitor.follow.get())
            self.assertEqual(p.monitor.selected,0)
            p.monitor.follow.set(True)
            p.monitor.latest()
            self.assertEqual(p.monitor.selected,3)
            self.assertTrue((Path(tmp)/"loss.csv").is_file())
            phase = np.load(Path(tmp)/"phase_650nm.npy")
            self.assertEqual(phase.shape,(64,64))
            self.assertGreater(float(phase.std()),0.)
            self.assertFalse((Path(tmp)/"optimized.bmp").exists())
        p.ideal.set(False)
        p.change_mode()

    def test_ssh_stage_dialog(self):
        import secrets
        from test_ssh import server,worker_available
        if not worker_available:
            self.skipTest("Linux worker and PyTorch required")
        self.click_nav(3)
        p = self.sim
        p.inverse.set(True)
        p.toggle()
        p.section(2)
        remote = p.remote
        remote.enabled.set(True)
        remote.toggle()
        second = secrets.token_hex(12)
        with server(second) as (login,events), patch("ssh_ui.simpledialog.askstring",return_value=second) as ask, \
                patch("ssh_ui.messagebox.showerror") as error:
            remote.command.set(f"ssh -p {login.port} {login.user}@{login.host}")
            remote.parse()
            remote.pin.set(login.fingerprint)
            remote.python.set(sys.executable)
            remote.device.set("cpu")
            remote.password.set(login.password)
            remote.check(False)
            deadline = time.monotonic()+40
            while remote.checking and time.monotonic()<deadline:
                self.root.update()
                time.sleep(.02)
            self.assertFalse(remote.checking)
            ask.assert_called_once()
            self.assertTrue(ask.call_args.kwargs["show"])
            error.assert_not_called()
            self.assertIn("FFT",remote.status.cget("text"))
            self.assertEqual(events,[login.user]*2)
            remote.host.set("other.example.com")
            self.assertEqual(remote.password.get(),"")
            self.assertEqual(remote.pin.get(),"")

    def click_nav(self, index):
        self.app.nav[index].event_generate("<Button-1>", x=100, y=45)
        self.root.update()
        self.assertEqual(self.app.active, index)
        self.assertTrue(self.app.pages[index].winfo_ismapped())

    def submit(self, page):
        page.button.invoke()
        deadline = time.monotonic()+45
        while page.busy and time.monotonic() < deadline:
            self.root.update()
            time.sleep(.01)
        self.assertFalse(page.busy, "任务超时")

    @patch("app.messagebox.showinfo")
    @patch("app.messagebox.showerror")
    def test_independent_pages(self, error, info):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/"中文 空格"
            self.click_nav(2)
            ref = MEASURED/"results"
            page = self.convert
            page.model(page.gt, str(ref/"GT_0920.mat"))
            page.model(page.lp, str(ref/"LP_0920.mat"))
            page.input(str(ref/"phase.npy"))
            page.output.set(str(folder/"加工.bmp"))
            self.submit(page)
            error.assert_not_called()
            self.assertEqual(page.pixel.get(), "0.5")
            with closing(Image.open(page.output.get())) as actual, Image.open(ref/"GT_LP.bmp") as expected:
                np.testing.assert_array_equal(np.asarray(actual),np.asarray(expected))
            self.click_nav(1)
            self.assertTrue(self.cal.button.winfo_ismapped())
            self.assertGreater(self.cal.form.winfo_height(),400)
            data = EXAMPLES/"patterns/2um/measurements"
            self.cal.recipe.preset(2)
            self.cal.gt.set(str(data/"gt.csv"))
            self.cal.lp.set(str(data/"lp.csv"))
            self.cal.output.set(str(folder))
            self.submit(self.cal)
            error.assert_not_called()
            self.assertIn("9/9",self.cal.status.get())
            self.assertTrue(all((folder/file).is_file() for file in ("GT.mat", "LP.mat")))
            self.root.update()
            self.assertEqual(self.cal.tabs.select(), str(self.cal.review))
            self.assertEqual(len(self.cal.charts),2)
            for key,chart in self.cal.charts.items():
                self.assertTrue(chart.winfo_ismapped())
                self.assertTrue(hasattr(chart,"photo"),key)
                chart.event_generate("<Button-1>",x=85,y=80)
                self.root.update()
                win = next(w for w in self.cal.winfo_children() if isinstance(w,tk.Toplevel))
                self.assertTrue(win.winfo_ismapped())
                win.destroy()
            for kind in ("GT","LP"):
                with closing(Image.open(folder/(kind+"_review.png"))) as chart:
                    self.assertEqual(chart.size,(1800,720))
                mat = loadmat(folder/(kind+".mat"),squeeze_me=True)
                self.assertIn(kind.lower()+"_model",mat)
                self.assertNotIn("depth_um",mat)
            self.click_nav(0)
            self.pattern.output.set(str(folder))
            self.submit(self.pattern)
            error.assert_not_called()
            self.assertTrue((folder/"GTLP.bmp").exists())
            self.assertEqual(self.cal.recipe.design().pixel_um,2)
            self.assertEqual(page.gt.get(),str(ref/"GT_0920.mat"))
            self.assertEqual(info.call_count,2)  # Calibration opens the charts directly.
            self.submit(self.pattern)
            self.assertIn("已有", error.call_args.args[1])

    def test_wizard_and_conversion(self):
        root, app = self.root, self.convert
        self.app.show(1)
        self.cal.legacy.set(True)
        with tempfile.TemporaryDirectory() as tmp, patch("app.messagebox.showerror") as error, \
                patch("app.messagebox.showinfo") as info:
            folder = Path(tmp)/"demo"
            simulate(folder)
            for kind, name in [("GT", "gt.txt"), ("LP", "lp.csv")]:
                with patch("tkinter.filedialog.askopenfilename", return_value=str(folder/"GT.mat")):
                    wizard = self.cal.manual(kind)
                with patch("tkinter.filedialog.askopenfilename", return_value=str(folder/name)):
                    wizard.choose()
                root.update()
                self.assertIsNotNone(wizard.result, wizard.hint.get())
                if kind == "GT":
                    wizard.pick("line")
                    for x in (1, 778):
                        wizard.map_view.event_generate("<Button-1>", x=x, y=50)
                    self.assertIsNotNone(wizard.result, wizard.hint.get())
                else:
                    wizard.pick("refs")
                    for x in (80, 740):
                        wizard.trace.event_generate("<Button-1>", x=x, y=120)
                    self.assertIsNotNone(wizard.result, wizard.hint.get())
                path = str(folder/(kind + ".mat"))
                with patch("tkinter.filedialog.asksaveasfilename", return_value=path):
                    wizard.save_btn.invoke()
                self.assertTrue(Path(path).exists())
                self.assertTrue((folder/(kind+"_review.png")).exists())
                self.assertIn(kind.lower()+"_model",loadmat(path))
                self.assertEqual(self.cal.tabs.select(),str(self.cal.review))
                self.assertEqual(len(self.cal.charts),1)
                self.cal.tabs.select(self.cal.form)
                root.update()
            self.click_nav(2)
            app.model(app.gt, str(folder/"GT.mat"))
            app.model(app.lp, str(folder/"LP.mat"))
            app.input(str(folder/"phase.npy"))
            self.submit(app)
            self.assertIn("曝光像素", error.call_args.args[1])
            error.reset_mock()
            app.pixel.set(".25")
            self.submit(app)
            error.assert_not_called()
            info.assert_called_once()
            self.assertIn("GT + LP", app.status.get())
            self.assertTrue((folder/"phase_dose.bmp").exists())
            table = info.call_args.args[1]
            self.assertIn("剂量 RMSE", table)
            self.assertEqual(table.count("%"), 6)
            self.assertEqual(table.count("← 选中"), 1)
            app.gain.set("2.5")
            app.output.set(str(folder/"fixed.bmp"))
            self.submit(app)
            error.assert_not_called()
            self.assertIn("选定上限 2.5 倍", app.status.get())
            self.assertEqual(info.call_args.args[1].count("%"), 1)
