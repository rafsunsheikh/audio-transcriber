"""Lightweight Flask UI for the local audio transcriber.

Upload an audio file in the browser, pick a language (or auto-detect), optionally
request an English translation, and get the transcript back — all processed
on-device via whisper.cpp.

Run with:  ./run.sh   (or:  python app.py)
"""

from __future__ import annotations

import os
from pathlib import Path

from flask import (Flask, jsonify, render_template, request,
                   send_from_directory)

import transcribe as tr

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024  # 500 MB upload cap

ALLOWED = {".m4a", ".mp3", ".wav", ".aac", ".flac", ".ogg", ".opus",
           ".mp4", ".mov", ".webm", ".mkv"}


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

    saved = tr.UPLOADS_DIR / f.filename
    f.save(saved)

    try:
        result = tr.transcribe(saved, language=language, translate=translate)
    except tr.TranscriptionError as e:
        return jsonify({"error": str(e)}), 500

    # Expose only the basename for download links.
    for k, v in list(result.get("outputs", {}).items()):
        result["outputs"][k] = Path(v).name
    return jsonify(result)


@app.route("/download/<path:name>")
def download(name):
    return send_from_directory(tr.TRANSCRIPTS_DIR, name, as_attachment=True)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5005"))
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
