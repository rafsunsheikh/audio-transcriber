#!/usr/bin/env bash
#
# Launch the Audio Transcriber web UI on localhost and open the browser.
#
#   ./run.sh              # serves on http://127.0.0.1:5005
#   PORT=8080 ./run.sh    # custom port
#
# The "High quality (offline)" option in the page uses the separate .venv-asr
# environment (faster-whisper + pyannote); see README for its one-time setup.
#
set -euo pipefail

cd "$(dirname "$0")"
PORT="${PORT:-5005}"
MODEL="${MODEL:-large-v3}"
export MODEL_PATH="${MODEL_PATH:-$(pwd)/models/ggml-${MODEL}.bin}"

if [ ! -d ".venv" ]; then
  echo "No virtualenv found. Run ./install.sh first." >&2
  exit 1
fi
# shellcheck disable=SC1091
source .venv/bin/activate

URL="http://127.0.0.1:${PORT}"
echo "Starting Audio Transcriber at ${URL}"

( sleep 1.5
  if command -v open >/dev/null 2>&1; then open "$URL"
  elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$URL"
  fi ) >/dev/null 2>&1 &

PORT="$PORT" exec python app.py
