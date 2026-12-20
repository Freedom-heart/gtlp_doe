@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
where git >nul 2>nul
if errorlevel 1 goto missing
for /f "delims=" %%G in ('git --exec-path') do set "GITEXEC=%%G"
set "GITBASH=%GITEXEC%\..\..\..\bin\bash.exe"
if not exist "%GITBASH%" goto missing
set "PATH=%GITEXEC%\..\..\..\usr\bin;%PATH%"
"%GITBASH%" --noprofile --norc "./upload.sh"
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" echo Upload not confirmed. Please check the messages above.
goto finish
:missing
echo Please install Git for Windows or open Git Bash here and run: bash upload.sh
set "RESULT=1"
:finish
popd
pause
exit /b %RESULT%
