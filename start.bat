@echo off
cd /d "%~dp0"
title Sochen
if not exist ".venv\Scripts\sochen.exe" (
  call "%~dp0install.bat"
  exit /b
)
".venv\Scripts\sochen.exe" %*
if errorlevel 1 pause
