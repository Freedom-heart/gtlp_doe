@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
    echo 未找到运行环境，请先双击 install.bat 安装依赖。
    popd
    pause
    exit /b 1
)
set "TASK=dlwl_gt_converter\app.py"
if /i "%~1"=="demo" set "TASK=run_examples.py"
if /i "%~1"=="raw" set "TASK=run_examples.py --raw"
"%PY%" %TASK%
set "RESULT=%ERRORLEVEL%"
popd
if not "%RESULT%"=="0" echo 运行失败，请检查上方提示。
if "%~1"=="" if "%RESULT%"=="0" exit /b 0
pause
exit /b %RESULT%
