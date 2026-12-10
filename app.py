"""Flask app: fully offline audio transcriber.

Two engines share one upload page:

* **Standard** (whisper.cpp / whisper-cli) — upload a recording, get a transcript
  and an optional English translation. Fast, simple, on-device.
* **High quality** (offline) — faster-whisper large-v3 + pyannote speaker
  diarization, run in a dedicated ``.venv-asr``. Produces speaker-labelled
  transcripts. Enable with the "High quality" checkbox on the page.

Everything runs on-device; no audio leaves your machine.

Run with:  ./run.sh
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from flask import (Flask, jsonify, render_template, request, send_from_directory)

import transcribe as tr

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024  # 500 MB upload cap

ALLOWED = {".m4a", ".mp3", ".wav", ".aac", ".flac", ".ogg", ".opus",
           ".mp4", ".mov", ".webm", ".mkv"}

# High-quality offline pipeline (faster-whisper + pyannote) lives in its own venv.
ASR_PY = tr.BASE_DIR / ".venv-asr" / "bin" / "python"
HQ_SCRIPT = tr.BASE_DIR / "transcribe_hq.py"
HQ_TIMEOUT = int(os.environ.get("HQ_TIMEOUT", "2400"))  # seconds (large files are slow)


def run_hq(saved: Path, language: str, diarize: bool, denoise: str) -> dict:
    """Shell out to the HQ pipeline in .venv-asr and return its JSON result."""
    if not ASR_PY.exists():
        raise RuntimeError("Offline HQ engine not installed (.venv-asr missing).")
    cmd = [str(ASR_PY), str(HQ_SCRIPT), str(saved), "--lang", language,
           "--denoise", denoise, "--json"]
    if diarize:
        cmd += ["--diarize"]
    env = {**os.environ, "HF_HUB_DISABLE_XET": "1", "HF_HUB_ENABLE_HF_TRANSFER": "0"}
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env,
                          cwd=str(tr.BASE_DIR), timeout=HQ_TIMEOUT)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or "").strip()[-800:] or "HQ pipeline failed")
    for line in proc.stdout.splitlines():
        if line.startswith("HQ_JSON:"):
            return json.loads(line[len("HQ_JSON:"):])
    raise RuntimeError("HQ pipeline produced no result line")


@app.route("/")
def index():
    return render_template("index.html", env=tr.check_environment())


@app.route("/health")
def health():
    return jsonify(tr.check_environment())


@app.route("/transcribe", methods=["POST"])
def transcribe_route():
    if "audio" not in request.files or request.files["audio"].filename == "":
        return jsonify({"error": "No file uploaded."}), 400

    f = request.files["audio"]
    ext = Path(f.filename).suffix.lower()
    if ext not in ALLOWED:
        return jsonify({"error": f"Unsupported file type: {ext}"}), 400

    language = request.form.get("language", "auto").strip() or "auto"
    translate = request.form.get("translate") == "on"
    high_quality = request.form.get("hq") == "on"
    diarize = request.form.get("diarize") == "on"

    # Never trust the browser's file name: keep only a safe base name so an upload
    # such as "../../x.wav" cannot be written outside the uploads folder.
    saved = tr.UPLOADS_DIR / (tr._safe_stem(f.filename) + ext)
    f.save(saved)

    # High-quality offline path: faster-whisper large-v3 + optional diarization.
    if high_quality:
        denoise = request.form.get("denoise", "ffmpeg")
        try:
            hq = run_hq(saved, language, diarize, denoise)
        except subprocess.TimeoutExpired:
            return jsonify({"error": "HQ transcription timed out; try a shorter file "
                                     "or raise HQ_TIMEOUT."}), 504
        except RuntimeError as e:
            return jsonify({"error": str(e)}), 500
        return jsonify({
            "language": hq.get("language"),
            "transcript": hq.get("text", ""),
            "hq": True, "diarized": hq.get("diarized"), "turns": hq.get("turns"),
            "outputs": {"transcript_txt": Path(hq["outputs"]["txt"]).name,
                        "transcript_srt": Path(hq["outputs"]["srt"]).name},
        })

    try:
        result = tr.transcribe(saved, language=language, translate=translate)
    except tr.TranscriptionError as e:
        return jsonify({"error": str(e)}), 500

    for k, v in list(result.get("outputs", {}).items()):
        result["outputs"][k] = Path(v).name
    return jsonify(result)


@app.route("/download/<path:name>")
def download(name):
    return send_from_directory(tr.TRANSCRIPTS_DIR, name, as_attachment=True)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5005"))
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
