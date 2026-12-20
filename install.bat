@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
python -m venv .venv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r dlwl_gt_converter\requirements.txt
if errorlevel 1 goto failed
echo Done.
popd
pause
exit /b 0
:failed
echo Please check the error above. Install Python 3.11-3.13 with Tk and PATH, then run install.bat.
popd
pause
exit /b 1
