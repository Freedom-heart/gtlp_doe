"""Desktop smoke test with real Tk widgets and simulated file selection."""
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from app import App
from demo import simulate


class DesktopTest(unittest.TestCase):
    def test_wizard_and_conversion(self):
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.addCleanup(root.destroy)
        app = App(root)
        root.update()
        with tempfile.TemporaryDirectory() as tmp, patch("app.messagebox.showerror") as error, \
                patch("app.messagebox.showinfo") as info:
            folder = Path(tmp)/"demo"
            simulate(folder)
            for kind, name in [("GT", "gt.txt"), ("LP", "lp.csv")]:
                wizard = app.calibrate(kind)
                with patch("app.filedialog.askopenfilename", return_value=str(folder/name)):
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
                with patch("app.filedialog.asksaveasfilename", return_value=path):
                    wizard.save_btn.invoke()
                self.assertTrue(Path(path).exists())
            with patch("app.filedialog.askopenfilename", return_value=str(folder/"phase.npy")):
                app.browse(app.source)
            app.button.invoke()
            self.assertIn("曝光像素", error.call_args.args[1])
            error.reset_mock()
            app.pixel.set(".25")
            app.button.invoke()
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
            app.button.invoke()
            error.assert_not_called()
            self.assertIn("选定上限 2.5 倍", app.status.get())
            self.assertEqual(info.call_args.args[1].count("%"), 1)
