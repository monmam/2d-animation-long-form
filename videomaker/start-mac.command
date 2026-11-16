#!/usr/bin/env bash
# Double-click on Mac: first run installs everything, then starts the server for the Chrome extension.
cd "$(dirname "$0")"
VENV="${VIDEOMAKER_VENV:-$HOME/videomaker_venv}"
if [ ! -x "$VENV/bin/python" ] || [ ! -f "$HOME/videomaker_models/kokoro-multi-lang-v1_0/model.onnx" ]; then
  echo "== First run: installing (needs ffmpeg + python3; ~300 MB voice model) =="
  ./vm.sh setup || { echo; echo "Setup failed. If ffmpeg is missing run: brew install ffmpeg"; read -n1 -p "Press any key..."; exit 1; }
fi
echo; echo "== Server running. Keep this window open. Close it to stop. =="
echo "Now click the Videomaker Auto icon in Chrome."; echo
./vm.sh serve
read -n1 -p "Server stopped. Press any key..."
