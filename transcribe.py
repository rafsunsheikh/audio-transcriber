"""Core transcription pipeline: ffmpeg pre-processing + whisper.cpp inference.

This is a thin, well-documented wrapper around the exact command-line workflow
the project was built on:

    1. ffmpeg            -> decode any audio to 16 kHz mono PCM WAV
    2. whisper-cli       -> transcribe (source language) and/or translate (English)

The two whisper flags that matter most:
    --language <code>    force the source language (skip flaky auto-detect)
    -mc 0                --max-context 0; stops the decoder feeding its own
                         output back in, which prevents runaway repetition loops.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

# --- Paths & configuration ---------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent
MODELS_DIR = BASE_DIR / "models"
UPLOADS_DIR = BASE_DIR / "uploads"
TRANSCRIPTS_DIR = BASE_DIR / "transcripts"

# Model file can be overridden with the MODEL_PATH env var.
MODEL_PATH = Path(os.environ.get("MODEL_PATH", MODELS_DIR / "ggml-large-v3.bin"))

# Optional Silero VAD model. When present, whisper splits the audio on natural
# pauses instead of fixed 30 s windows -- this captures far more speech on long
# recordings and phone calls (fewer dropped/compressed segments).
VAD_MODEL_PATH = Path(os.environ.get(
    "VAD_MODEL_PATH", MODELS_DIR / "ggml-silero-v5.1.2.bin"))

# Allow overriding the binaries (useful on non-Homebrew systems).
WHISPER_BIN = os.environ.get("WHISPER_BIN", "whisper-cli")
FFMPEG_BIN = os.environ.get("FFMPEG_BIN", "ffmpeg")

for d in (UPLOADS_DIR, TRANSCRIPTS_DIR):
    d.mkdir(exist_ok=True)


class TranscriptionError(RuntimeError):
    """Raised when a pipeline step fails."""


# --- Helpers -----------------------------------------------------------------

def _safe_stem(filename: str) -> str:
    """Turn an arbitrary upload name into a safe output basename."""
    stem = Path(filename).stem
    stem = re.sub(r"[^\w.\- ]+", "_", stem).strip() or "audio"
    return stem


def check_environment() -> dict:
    """Return availability of the external dependencies + model."""
    return {
        "ffmpeg": shutil.which(FFMPEG_BIN) is not None,
        "whisper_cli": shutil.which(WHISPER_BIN) is not None,
        "model": MODEL_PATH.exists(),
        "model_path": str(MODEL_PATH),
    }


def _run(cmd: list[str]) -> str:
    """Run a subprocess, raising TranscriptionError on failure."""
    # whisper-cli/ffmpeg can emit non-UTF-8 bytes on their console (progress
    # output, partial multibyte chars); decode leniently so we never crash while
    # merely *reading* their logs. The actual transcript files are written by the
    # tools themselves, not parsed from this stream.
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise TranscriptionError(
            f"Command failed ({' '.join(cmd[:2])} ...):\n{proc.stderr.strip()[-2000:]}"
        )
    return proc.stdout + proc.stderr


def to_wav(src: Path) -> Path:
    """Decode any audio file to 16 kHz mono PCM WAV (whisper.cpp's input format)."""
    wav = UPLOADS_DIR / f"{src.stem}.wav"
    _run([FFMPEG_BIN, "-y", "-i", str(src),
          "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)])
    return wav


def detect_language(wav: Path) -> str:
    """Ask whisper to auto-detect the spoken language (samples the start)."""
    out = _run([WHISPER_BIN, "-m", str(MODEL_PATH), "-f", str(wav),
                "--detect-language"])
    m = re.search(r"auto-detected language:\s*([a-z]{2,3})", out)
    return m.group(1) if m else "auto"


def _whisper(wav: Path, out_base: Path, language: str, translate: bool) -> None:
    """Run one whisper pass, emitting <out_base>.txt and <out_base>.srt."""
    cmd = [WHISPER_BIN, "-m", str(MODEL_PATH), "-f", str(wav),
           "-mc", "0",                       # prevent runaway repetition loops
           "--output-txt", "--output-srt",
           "-of", str(out_base)]
    if VAD_MODEL_PATH.exists():
        # VAD segmentation splits on natural pauses -> captures far more speech
        # on long/continuous audio. Combined with -mc 0 above to stay loop-free.
        cmd += ["--vad", "--vad-model", str(VAD_MODEL_PATH)]
    if language and language != "auto":
        cmd += ["--language", language]
    if translate:
        cmd += ["--translate"]
    _run(cmd)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""


def transcribe(src_path: str | Path,
               language: str = "auto",
               translate: bool = False) -> dict:
    """Full pipeline for one file.

    Args:
        src_path:  path to the uploaded audio file (any format ffmpeg reads).
        language:  source language code (e.g. 'bn') or 'auto' to detect.
        translate: also produce an English translation pass.

    Returns a dict with detected language, transcript text, and output paths.
    """
    src = Path(src_path)
    if not src.exists():
        raise TranscriptionError(f"File not found: {src}")
    if not MODEL_PATH.exists():
        raise TranscriptionError(
            f"Model not found at {MODEL_PATH}. Run ./install.sh first.")

    stem = _safe_stem(src.name)
    wav = to_wav(src)

    if language == "auto":
        language = detect_language(wav)

    result: dict = {"language": language, "source": src.name, "outputs": {}}

    # Pass 1: transcription in the source language.
    # Note: whisper-cli appends ".txt"/".srt" to the -of base, so we build the
    # output paths by *appending* the extension (not Path.with_suffix, which would
    # strip the ".<lang>" tag from the base).
    src_base = TRANSCRIPTS_DIR / f"{stem}.{language}"
    src_txt, src_srt = Path(f"{src_base}.txt"), Path(f"{src_base}.srt")
    _whisper(wav, src_base, language=language, translate=False)
    result["transcript"] = _read(src_txt).strip()
    result["outputs"]["transcript_txt"] = str(src_txt)
    result["outputs"]["transcript_srt"] = str(src_srt)

    # Pass 2 (optional): English translation.
    if translate and language != "en":
        en_base = TRANSCRIPTS_DIR / f"{stem}.en"
        en_txt, en_srt = Path(f"{en_base}.txt"), Path(f"{en_base}.srt")
        _whisper(wav, en_base, language=language, translate=True)
        result["translation"] = _read(en_txt).strip()
        result["outputs"]["translation_txt"] = str(en_txt)
        result["outputs"]["translation_srt"] = str(en_srt)

    return result
