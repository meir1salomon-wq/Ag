@echo off
rem The full program. The language model runs on the processor, no graphics card needed.
cd /d "%~dp0"
if not exist "start.bat" (
  echo Extract ALL files from the ZIP before starting.
  pause
  exit /b 1
)
call "%~dp0start.bat" %*
