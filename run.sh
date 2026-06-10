#!/usr/bin/env bash
#
# One-command launcher for the Audio Transcriber web UI.
#   - activates the virtualenv
#   - starts the Flask server
#   - opens the browser
#
# Usage:
#   ./run.sh            # serves on http://127.0.0.1:5005
#   PORT=8080 ./run.sh  # custom port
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

# Open the browser shortly after the server boots (macOS 'open' / Linux 'xdg-open').
( sleep 1.5
  if command -v open >/dev/null 2>&1; then open "$URL"
  elif command -v xdg-open >/dev/null 2>&1; then xdg-open "$URL"
  fi ) >/dev/null 2>&1 &

PORT="$PORT" exec python app.py
