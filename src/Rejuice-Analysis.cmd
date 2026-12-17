@echo off
setlocal
cd /d "%~dp0"
if exist "%~dp0Rejuice.exe" (
  start "" "%~dp0Rejuice.exe" --analysis
  exit /b 0
)
where pythonw.exe >nul 2>&1
if errorlevel 1 goto missing
start "" pythonw.exe -B "%~dp0desktop.py" --analysis
exit /b 0
:missing
echo Python with Tk was not found. See README.md.
pause
exit /b 1
