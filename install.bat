@echo off
setlocal
cd /d "%~dp0"
title Sochen
echo.
echo  Installing Sochen. The first time takes a few minutes.
echo.
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
where uv >nul 2>nul
if errorlevel 1 (
  echo  Step 1 of 2: getting uv, the tool that installs Python...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
)
where uv >nul 2>nul
if errorlevel 1 (
  echo.
  echo  uv could not be installed. Check the internet connection and run this file again.
  pause
  exit /b 1
)
set "EXTRA="
where nvidia-smi >nul 2>nul
if not errorlevel 1 set "EXTRA=--extra gpu"
echo  Step 2 of 2: installing the program...
uv sync --python 3.12 %EXTRA%
if errorlevel 1 (
  echo.
  echo  The installation stopped. The reason is written above. Run this file again to continue.
  pause
  exit /b 1
)
call "%~dp0start.bat"
