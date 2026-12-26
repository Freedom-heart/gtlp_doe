"""Build the single-file x64 Windows desktop application from a clean venv."""
from pathlib import Path
import os
import sys

if __name__ == "__main__":
    if sys.platform != "win32" or sys.maxsize < 2**32:
        raise SystemExit("请使用 Windows x64 Python 运行打包程序。")
    from PyInstaller.__main__ import run
    os.chdir(Path(__file__).resolve().parent)
    run(["--clean", "--onefile", "--windowed", "--noupx", "--noconfirm",
         "--name", "GTLP-Studio", "--icon", "studio.ico", "--add-data", "studio.ico;.",
         "--distpath", "../windows", "--workpath", "../outputs/build",
         "--add-data", "../examples/0920/review.json;examples/0920",
         "--add-data", "../examples/patterns/0.5um/pattern.json;examples/patterns/0.5um",
         "--add-data", "optics.py;.", "--add-data", "torch_process.py;.",
         "--add-data", "gpu_worker.py;.", "--add-data", "losses.py;.", "app.py"])
