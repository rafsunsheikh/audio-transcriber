#!/usr/bin/env bash
#
# One-command installer for the Audio Transcriber.
#   - installs system deps (whisper-cpp, ffmpeg) via Homebrew
#   - creates a Python virtualenv and installs Flask
#   - downloads the Whisper model (default: large-v3, ~2.9 GB)
#
# Usage:
#   ./install.sh                 # large-v3 (best accuracy)
#   MODEL=small ./install.sh     # smaller/faster: tiny | base | small | medium | large-v3
#
set -euo pipefail

cd "$(dirname "$0")"
MODEL="${MODEL:-large-v3}"
MODEL_FILE="models/ggml-${MODEL}.bin"
MODEL_URL="https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-${MODEL}.bin"

bold() { printf "\033[1m%s\033[0m\n" "$1"; }

bold "==> 1/4  Checking Homebrew"
if ! command -v brew >/dev/null 2>&1; then
  echo "Homebrew not found. Install it from https://brew.sh and re-run." >&2
  exit 1
fi

bold "==> 2/4  Installing system dependencies (whisper-cpp, ffmpeg)"
for pkg in whisper-cpp ffmpeg; do
  if brew list "$pkg" >/dev/null 2>&1; then
    echo "    $pkg already installed"
  else
    brew install "$pkg"
  fi
done

bold "==> 3/4  Setting up Python virtualenv"
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
pip install --quiet --upgrade pip
pip install --quiet -r requirements.txt
echo "    venv ready (.venv)"

bold "==> 4/4  Fetching Whisper model: ${MODEL}"
mkdir -p models uploads transcripts
if [ -f "$MODEL_FILE" ]; then
  echo "    $MODEL_FILE already present — skipping download"
else
  echo "    Downloading $MODEL_FILE (this is large; please wait)..."
  curl -L --fail --progress-bar -o "$MODEL_FILE" "$MODEL_URL"
fi

# Live lecture mode uses a small English model for low-latency streaming.
LIVE_MODEL="models/ggml-small.en.bin"
if [ ! -f "$LIVE_MODEL" ]; then
  echo "    Downloading $LIVE_MODEL (~465 MB, for live lecture mode)..."
  curl -L --fail --progress-bar -o "$LIVE_MODEL" \
    "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.en.bin"
fi

bold "✅ Install complete."
echo "Start everything with:  ./run.sh"
echo "  (live lecture console + batch transcriber — see LIVE.md)"
