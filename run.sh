#!/usr/bin/env bash
#
# One command to run everything.
#
#   ./run.sh
#
# Starts the server on your local network and opens the Live Lecture teacher
# console. From the one server you get BOTH:
#   • Live lecture mode   ->  /live     (teacher)  and  /student  (the class)
#   • Batch transcriber   ->  /          (upload a recording)
#
# Students on the same Wi-Fi open the /student link (shown in the console + below).
#
# Handy overrides:
#   PORT=8080 ./run.sh                 # custom port
#   VAD_THOLD=0.80 ./run.sh            # ignore quieter sound (fewer false lines)
#   STREAM_MODEL=.../ggml-medium.en.bin ./run.sh   # more accurate live model
#
set -euo pipefail

cd "$(dirname "$0")"

export PORT="${PORT:-5005}"
export HOST="0.0.0.0"                                   # share on the local network
export STREAM_MODEL="${STREAM_MODEL:-$(pwd)/models/ggml-small.en.bin}"   # live English
export MODEL_PATH="${MODEL_PATH:-$(pwd)/models/ggml-large-v3.bin}"       # batch model
export OLLAMA_MODEL="${OLLAMA_MODEL:-gemma4}"

if [ ! -d ".venv" ]; then
  echo "No virtualenv found. Run ./install.sh first." >&2
  exit 1
fi
# shellcheck disable=SC1091
source .venv/bin/activate

# --- Pre-flight checks so problems are obvious before class ------------------
command -v whisper-stream >/dev/null \
  || { echo "❌ whisper-stream not found — run: brew install whisper-cpp"; exit 1; }
[ -f "$STREAM_MODEL" ] \
  || { echo "❌ Live speech model missing: $STREAM_MODEL  (run ./install.sh)"; exit 1; }

# --- Ensure Ollama (the translator) is running ------------------------------
# Start it ourselves if it isn't already up, and shut it back down on exit.
OLLAMA_STARTED=0
ollama_up() { curl -s "http://127.0.0.1:11434/api/tags" >/dev/null 2>&1; }
if ! command -v ollama >/dev/null 2>&1; then
  echo "⚠️  'ollama' not found — install from https://ollama.com (translations need it)."
elif ollama_up; then
  echo "✓ Ollama already running"
else
  echo "▶ Starting Ollama…"
  ollama serve > /tmp/ollama-serve.log 2>&1 &
  OLLAMA_PID=$!
  OLLAMA_STARTED=1
  for _ in $(seq 1 40); do          # wait up to ~20s for the API to come up
    if ollama_up; then break; fi
    sleep 0.5
  done
  if ollama_up; then echo "✓ Ollama is up"
  else echo "⚠️  Ollama didn't start in time — check /tmp/ollama-serve.log"; fi
fi

cleanup() {
  if [ "${OLLAMA_STARTED:-0}" = "1" ]; then
    echo "  Stopping Ollama (we started it)…"
    kill "$OLLAMA_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

IP="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || echo 127.0.0.1)"
echo ""
echo "  🎙️  Audio Transcriber is starting..."
echo "  ┌─────────────────────────────────────────────────────────┐"
echo "  │  Teacher console : http://${IP}:${PORT}/live"
echo "  │  Student link    : http://${IP}:${PORT}/student"
echo "  │  Batch upload    : http://${IP}:${PORT}/"
echo "  └─────────────────────────────────────────────────────────┘"
echo ""

# Open the teacher console once the server is up.
( sleep 1.5
  if command -v open >/dev/null 2>&1; then open "http://${IP}:${PORT}/live"
  elif command -v xdg-open >/dev/null 2>&1; then xdg-open "http://${IP}:${PORT}/live"
  fi ) >/dev/null 2>&1 &

# Not `exec`, so the cleanup trap runs (and stops Ollama) when the app exits.
python app.py
