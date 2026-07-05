"""Flask app: offline batch transcriber + real-time live lecture interpreter.

Two modes share one server:

* **Batch** (``/``)  -- upload a recording, get transcript + English translation.
  Everything on-device via whisper.cpp. (The original tool.)

* **Live** (``/live`` for you, ``/student`` for the class) -- your Mac listens to
  your lecture, transcribes English in real time, translates to Chinese &
  Vietnamese with a local LLM, and pushes captions to students' phones over the
  LAN. Each phone shows the caption and speaks it through their headphones.

Run with:  ./run.sh        (batch only, localhost)
           ./live.sh       (live mode, shares on the LAN)
"""

from __future__ import annotations

import json
import os
import queue
import socket
from pathlib import Path

import segno
from flask import (Flask, Response, jsonify, render_template, request,
                   send_from_directory, send_file, abort)

import transcribe as tr
import live as lv

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 500 * 1024 * 1024  # 500 MB upload cap

ALLOWED = {".m4a", ".mp3", ".wav", ".aac", ".flac", ".ogg", ".opus",
           ".mp4", ".mov", ".webm", ".mkv"}

# One shared broadcast hub + pipeline for the whole server.
HUB = lv.Hub()
PIPELINE = lv.LivePipeline(HUB)

# Cache of on-demand server-side TTS clips (fallback for phones without a voice).
TTS_DIR = tr.BASE_DIR / "uploads" / "tts"
TTS_DIR.mkdir(parents=True, exist_ok=True)


# --- Helpers -----------------------------------------------------------------

def get_lan_ip() -> str:
    """Best-effort local network IP (works offline; no packets are sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.168.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def server_port() -> int:
    return int(os.environ.get("PORT", "5005"))


# ============================================================================
# Batch transcription (original tool)
# ============================================================================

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

    for k, v in list(result.get("outputs", {}).items()):
        result["outputs"][k] = Path(v).name
    return jsonify(result)


@app.route("/download/<path:name>")
def download(name):
    return send_from_directory(tr.TRANSCRIPTS_DIR, name, as_attachment=True)


# ============================================================================
# Live lecture mode
# ============================================================================

@app.route("/live")
def live_console():
    """Teacher's control console: start/stop, status, and the student URL + QR."""
    ip = get_lan_ip()
    student_url = f"http://{ip}:{server_port()}/student"
    qr = segno.make(student_url, error="m")
    qr_svg = qr.svg_inline(scale=6, border=2)
    return render_template("live.html", student_url=student_url, ip=ip,
                           port=server_port(), qr_svg=qr_svg,
                           languages=lv.LANGUAGES)


@app.route("/student")
def student():
    """What students open on their phones: pick a language, read + hear captions."""
    return render_template("student.html", languages=lv.LANGUAGES)


@app.route("/live/start", methods=["POST"])
def live_start():
    try:
        PIPELINE.start()
    except RuntimeError as e:
        return jsonify({"ok": False, "error": str(e)}), 500
    return jsonify({"ok": True, "status": PIPELINE.status()})


@app.route("/live/stop", methods=["POST"])
def live_stop():
    PIPELINE.stop()
    return jsonify({"ok": True, "status": PIPELINE.status()})


@app.route("/live/status")
def live_status():
    return jsonify(PIPELINE.status())


@app.route("/stream")
def stream():
    """Server-Sent Events: pushes caption events to every connected browser.

    One-directional (server -> client), auto-reconnecting, plain HTTP -- exactly
    what a room full of receive-only student devices needs.
    """
    def gen():
        q = HUB.subscribe()
        try:
            # Replay recent finalized lines so a late joiner has context.
            for ev in HUB.history()[-8:]:
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
            yield ": connected\n\n"
            while True:
                try:
                    ev = q.get(timeout=15)
                    yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
                except queue.Empty:
                    yield ": keepalive\n\n"  # keep proxies/phones from timing out
        finally:
            HUB.unsubscribe(q)

    resp = Response(gen(), mimetype="text/event-stream")
    resp.headers["Cache-Control"] = "no-cache"
    resp.headers["X-Accel-Buffering"] = "no"
    resp.headers["Connection"] = "keep-alive"
    return resp


@app.route("/say")
def say():
    """Server-side TTS fallback for phones lacking a Chinese/Vietnamese voice."""
    text = (request.args.get("text") or "").strip()
    lang = request.args.get("lang", "")
    if not text or lang not in lv.LANGUAGES:
        abort(400)
    # Deterministic cache key so repeats don't re-render.
    key = f"{lang}_{abs(hash(text))}"
    out = TTS_DIR / f"{key}.wav"
    if not out.exists():
        try:
            lv.say_to_wav(text[:400], lang, out)
        except Exception:
            abort(500)
    return send_file(out, mimetype="audio/wav")


if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = server_port()
    if host != "127.0.0.1":
        ip = get_lan_ip()
        print("\n  Live lecture mode is sharing on your network:")
        print(f"    Teacher console : http://{ip}:{port}/live")
        print(f"    Student link    : http://{ip}:{port}/student\n")
    app.run(host=host, port=port, debug=False, threaded=True)
