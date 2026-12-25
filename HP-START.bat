@echo off
rem The full program, in light mode. No graphics card and no language model needed.
cd /d "%~dp0"
if not exist "start.bat" (
  echo Extract ALL files from the ZIP before starting.
  pause
  exit /b 1
)
call "%~dp0start.bat" %*
