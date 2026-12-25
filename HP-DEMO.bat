@echo off
setlocal
cd /d "%~dp0"
title Sochen Lite - local microphone
set "PYTHONUTF8=1"
set "PYTHONNOUSERSITE=1"
set "PYTHONPATH="
set "HF_HUB_OFFLINE=1"
set "OMP_NUM_THREADS=2"
set "OPENBLAS_NUM_THREADS=1"
set "HOMEHP=%LOCALAPPDATA%\SochenHP"
set "ENVHP=%HOMEHP%\python-v1"
set "PYHP=%ENVHP%\Scripts\python.exe"
set "UVHP=%HOMEHP%\tools\uv.exe"
if not exist "hp\requirements.txt" (
  echo Extract ALL files from the ZIP before starting.
  goto fail
)
if not exist "%HOMEHP%" mkdir "%HOMEHP%"
if not exist "%PYHP%" goto install
fc /b "hp\requirements.txt" "%ENVHP%\installed.txt" >nul 2>&1
if not errorlevel 1 goto voice
:install
echo First run - installing Python 3.12 and local voice tools. Internet is needed.
if exist "%UVHP%" goto python
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; $zip=Join-Path $env:HOMEHP 'uv.zip'; Invoke-WebRequest -UseBasicParsing 'https://github.com/astral-sh/uv/releases/download/0.9.18/uv-x86_64-pc-windows-msvc.zip' -OutFile $zip; if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne '28cbe5d30907a774bfe27a517a39b494ec6f7d3816bda8bbf6f9645490449182') { throw 'uv checksum failed' }; Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $env:HOMEHP 'tools') -Force; Remove-Item -LiteralPath $zip"
if errorlevel 1 goto fail
:python
if exist "%PYHP%" goto packages
"%UVHP%" venv --managed-python --python 3.12 "%ENVHP%"
if errorlevel 1 goto fail
:packages
"%UVHP%" pip install --python "%PYHP%" --no-cache --require-hashes --only-binary :all: -r "hp\requirements.txt"
if errorlevel 1 goto fail
copy /y "hp\requirements.txt" "%ENVHP%\installed.txt" >nul
:voice
echo Starting local voice. Leave this window open. To stop, press Ctrl+C.
"%PYHP%" -u -m sochen.lite %*
if errorlevel 1 goto fail
exit /b 0
:fail
echo Setup or startup failed. See the message above and README-DEMO.txt.
echo Check the connection and disk space, then run HP-DEMO.bat again.
pause
exit /b 1
