@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" goto failed
".venv\Scripts\python.exe" dlwl_gt_converter\app.py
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
