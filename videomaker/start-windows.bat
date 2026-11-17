@echo off
rem Double-click on Windows: first run installs everything, then starts the server for the Chrome extension.
cd /d "%~dp0"
set "VENV=%USERPROFILE%\videomaker_venv"
set "MODELS=C:\videomaker\models"
where ffmpeg >nul 2>nul || (echo ffmpeg not found. Install it: winget install ffmpeg ^& then reopen this file & pause & exit /b 1)
if not exist "%VENV%\Scripts\python.exe" (
  echo == First run: creating environment ==
  py -3 -m venv "%VENV%" || python -m venv "%VENV%" || (echo Python 3 not found. Install from python.org & pause & exit /b 1)
)
"%VENV%\Scripts\python.exe" -c "import numpy, scipy, skia, sherpa_onnx, soundfile" >nul 2>&1
if errorlevel 1 (
  "%VENV%\Scripts\python.exe" -m pip install -q skia-python sherpa-onnx soundfile scipy numpy || (echo pip install failed & pause & exit /b 1)
)
if not exist "%MODELS%\kokoro-multi-lang-v1_0\model.onnx" (
  echo == Downloading voice model, about 300 MB ==
  mkdir "%MODELS%" 2>nul
  pushd "%MODELS%"
  curl -fL -o k.tar.bz2 https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_0.tar.bz2 && "%VENV%\Scripts\python.exe" -m tarfile -e k.tar.bz2 && del k.tar.bz2
  if errorlevel 1 (echo Voice model setup failed & pause & exit /b 1)
  popd
)
echo.
echo == Server running. Keep this window open. Close it to stop. ==
echo Now click the Videomaker Auto icon in Chrome.
set "VIDEOMAKER_PY=%VENV%\Scripts\python.exe"
"%VENV%\Scripts\python.exe" server.py
pause
