#!/usr/bin/env bash
# One-command launcher. First run creates a venv and installs everything.
#   ./vm.sh setup            install deps (+ optional voice model download)
#   ./vm.sh init  story      new project folder  ./story/project.json
#   ./vm.sh all   story      voice + render + mix -> ./story/final.mp4
#   ./vm.sh <any make.py command> ...
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
VENV="${VIDEOMAKER_VENV:-$HOME/videomaker_venv}"
MODELS="${VIDEOMAKER_MODELS:-$HOME/videomaker_models}"

setup() {
  command -v ffmpeg >/dev/null || { echo "Install ffmpeg first:  brew install ffmpeg"; exit 1; }
  [ -d "$VENV" ] || python3 -m venv "$VENV"
  "$VENV/bin/pip" install -q skia-python sherpa-onnx soundfile scipy numpy
  if [ ! -f "$MODELS/kokoro-multi-lang-v1_0/model.onnx" ]; then
    mkdir -p "$MODELS"; cd "$MODELS"
    echo "Downloading Kokoro voice model (~300 MB)..."
    curl -sSL -O https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_0.tar.bz2
    tar xjf kokoro-multi-lang-v1_0.tar.bz2 && rm kokoro-multi-lang-v1_0.tar.bz2
  fi
  "$VENV/bin/python" "$HERE/make.py" check
}

if [ "$1" = "setup" ]; then setup; exit 0; fi
[ -x "$VENV/bin/python" ] || { echo "Run ./vm.sh setup first"; exit 1; }
cd "$HERE"
if [ "$1" = "serve" ]; then VIDEOMAKER_PY="$VENV/bin/python" exec "$VENV/bin/python" server.py; fi
exec "$VENV/bin/python" make.py "$@"
