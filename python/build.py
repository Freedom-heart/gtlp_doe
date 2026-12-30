"""Build the single-file x64 Windows desktop application from a clean venv."""
from pathlib import Path
import os
import sys

if __name__ == "__main__":
    if sys.platform != "win32" or sys.maxsize < 2**32:
        raise SystemExit("请使用 Windows x64 Python 运行打包程序。")
    from PyInstaller.__main__ import run
    source = Path(__file__).resolve().parent
    os.chdir(source)
    # A venv created with Miniconda lives outside the directory containing
    # Tk, libffi and OpenSSL. Include that interpreter's DLLs when applicable.
    bindir = Path(sys.base_prefix)/"Library"/"bin"
    binaries = []
    if bindir.is_dir():
        os.environ["PATH"] = str(bindir)+os.pathsep+os.environ.get("PATH","")
        for name in ("tcl86t.dll","tk86t.dll","ffi.dll","libbz2.dll","libexpat.dll",
                     "libssl-3-x64.dll","libcrypto-3-x64.dll","liblzma.dll","zlib.dll"):
            if (bindir/name).is_file():
                binaries += ["--add-binary",str(bindir/name)+";."]
    run(["--clean", "--onefile", "--windowed", "--noupx", "--noconfirm",
         "--copy-metadata", "paramiko", "--hidden-import", "terminal_transport", *binaries,
         "--name", "GTLP-Studio", "--icon", str(source/"studio.ico"),
         "--distpath", os.environ.get("GTLP_DIST",str(source.parent/"windows")), "--workpath", str(source.parent/"outputs/build"),
         "--specpath", str(source.parent/"outputs"),
         "--add-data", str(source.parent/"examples/0920/review.json")+";examples/0920",
         "--add-data", str(source.parent/"examples/patterns/0.5um/pattern.json")+";examples/patterns/0.5um",
         *[arg for name in ("GT.mat","LP.mat","t1.png","t2.png","t3.png")
           for arg in ("--add-data",str(source/"demo_3lam"/name)+";demo_3lam")],
         *[arg for name in ("studio.ico","optics.py","torch_process.py","gpu_worker.py","losses.py","rgb_solver.py","helix.py","pyramid.py")
           for arg in ("--add-data",str(source/name)+";.")],
         str(source/"app.py")])
