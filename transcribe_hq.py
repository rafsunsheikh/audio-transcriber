"""High-quality offline transcription: denoise + faster-whisper + diarization.

This is the "ElevenLabs-level, on-device" pipeline. It reproduces the pieces that
make a cloud transcript feel polished, assembled from open components that all run
locally (after a one-time model download):

    1. Denoise      ffmpeg afftdn + loudness normalization -> clean 16 kHz mono WAV
    2. Transcribe   faster-whisper (CTranslate2) with Silero VAD + word timestamps
    3. Diarize      pyannote.audio -> "who spoke when"  (optional; needs HF token once)
    4. Merge        assign each word to the overlapping speaker, group into turns
    5. Emit         speaker-labelled .txt, .srt, and .md

Runs in the dedicated .venv-asr (heavy torch deps), separate from the Flask app.

Examples
--------
    # generic large-v3, no diarization, ffmpeg denoise
    .venv-asr/bin/python transcribe_hq.py audio_file/call.m4a --lang bn

    # with speaker labels (needs a Hugging Face token, once)
    HF_TOKEN=hf_xxx .venv-asr/bin/python transcribe_hq.py audio_file/call.m4a \
        --lang bn --diarize

    # try a Bengali fine-tuned model instead of large-v3
    .venv-asr/bin/python transcribe_hq.py audio_file/call.m4a --lang bn \
        --model bangla-speech-processing/BanglaASR
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
TRANSCRIPTS_DIR = BASE_DIR / "transcripts"
WORK_DIR = BASE_DIR / "uploads" / "hq"
CT2_DIR = BASE_DIR / "models" / "ct2"
for d in (TRANSCRIPTS_DIR, WORK_DIR, CT2_DIR):
    d.mkdir(parents=True, exist_ok=True)

FFMPEG = os.environ.get("FFMPEG_BIN", "ffmpeg")


def log(msg: str) -> None:
    print(f"  [hq] {msg}", flush=True)


# --- Step 1: denoise -> 16 kHz mono WAV --------------------------------------

def preprocess(src: Path, method: str) -> Path:
    """Return a clean 16 kHz mono WAV path. method: ffmpeg | none.

    'ffmpeg' applies an FFT denoiser + loudness normalization (helps on genuinely
    noisy audio, harmless otherwise). 'none' only normalizes loudness.
    """
    out = WORK_DIR / f"{src.stem}.clean.wav"
    af = "afftdn=nf=-25,loudnorm=I=-16:TP=-1.5:LRA=11" if method == "ffmpeg" \
        else "loudnorm=I=-16:TP=-1.5:LRA=11"
    log(f"preprocess: ffmpeg ({'denoise+' if method=='ffmpeg' else ''}normalize)")
    subprocess.run([FFMPEG, "-y", "-i", str(src), "-ar", "16000", "-ac", "1",
                    "-af", af, str(out)], check=True, capture_output=True)
    return out


# --- Step 2: transcribe (faster-whisper) -------------------------------------

def resolve_model(model: str, quant: str) -> str:
    """Standard size names load directly; a HF repo id (or local dir) -> CTranslate2."""
    standard = {"tiny", "base", "small", "medium", "large-v1", "large-v2",
                "large-v3", "large-v3-turbo", "distil-large-v3",
                "tiny.en", "base.en", "small.en", "medium.en"}
    if model in standard:
        return model
    # Already a converted local CTranslate2 directory?
    if (Path(model) / "model.bin").exists():
        return model
    # Custom HF model -> convert once into models/ct2/<safe-name>/
    safe = model.replace("/", "__")
    out = CT2_DIR / safe
    if (out / "model.bin").exists():
        return _ensure_tokenizer(out)
    log(f"converting HF model '{model}' to CTranslate2 (one-time)…")
    converter = str(Path(sys.executable).parent / "ct2-transformers-converter")
    # Some models lack tokenizer.json; copy only files that exist, then backfill.
    subprocess.run([
        converter, "--model", model, "--output_dir", str(out),
        "--copy_files", "preprocessor_config.json",
        "--quantization", quant, "--force",
    ], check=True)
    return _ensure_tokenizer(out)


def _ensure_tokenizer(ct2_dir: Path) -> str:
    """faster-whisper needs a tokenizer.json. All multilingual Whisper models share
    the same one, so borrow it from the large-v3 cache if this model lacks it."""
    if (ct2_dir / "tokenizer.json").exists():
        return str(ct2_dir)
    import glob
    hits = glob.glob(str(Path.home() / ".cache/huggingface/hub/"
                        "models--Systran--faster-whisper-large-v3/snapshots/*/tokenizer.json"))
    if hits:
        import shutil
        shutil.copy(hits[0], ct2_dir / "tokenizer.json")
        log("backfilled standard Whisper tokenizer.json")
    else:
        log("WARNING: no tokenizer.json found; transcription may fail")
    return str(ct2_dir)


def transcribe(wav: Path, model: str, language: str, quant: str) -> tuple[list, dict]:
    from faster_whisper import WhisperModel
    model_ref = resolve_model(model, quant)
    log(f"loading ASR model: {model} (compute={quant})")
    wm = WhisperModel(model_ref, device="cpu", compute_type=quant)
    log("transcribing (VAD + word timestamps, beam=5)…")
    seg_iter, info = wm.transcribe(
        str(wav),
        language=None if language == "auto" else language,
        beam_size=5,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
        word_timestamps=True,
        condition_on_previous_text=False,   # avoids repetition loops (like -mc 0)
    )
    words: list[dict] = []
    segments: list[dict] = []
    for s in seg_iter:
        segments.append({"start": s.start, "end": s.end, "text": s.text.strip()})
        for w in (s.words or []):
            words.append({"start": w.start, "end": w.end, "word": w.word})
    log(f"detected language: {info.language} ({info.language_probability:.2f}); "
        f"{len(segments)} segments, {len(words)} words")
    return (words if words else None) or segments, {"info": info, "segments": segments,
                                                    "words": words}


# --- Step 3: diarization (pyannote) ------------------------------------------

def diarize(wav: Path, hf_token: str, num_speakers: int | None):
    import torch
    from pyannote.audio import Pipeline
    name = os.environ.get("PYANNOTE_PIPELINE", "pyannote/speaker-diarization-community-1")
    log(f"loading diarization pipeline: {name}")
    # pyannote 3.x uses `use_auth_token`; 4.x uses `token`. Try both.
    try:
        pipeline = Pipeline.from_pretrained(name, token=hf_token)
    except TypeError:
        pipeline = Pipeline.from_pretrained(name, use_auth_token=hf_token)
    if pipeline is None:
        raise RuntimeError(
            "pyannote returned no pipeline. Check the HF token and that you accepted "
            f"the model conditions for '{name}' (and pyannote/segmentation-3.0).")
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    try:
        pipeline.to(torch.device(dev))
        log(f"diarizing on {dev}…")
    except Exception:
        log("diarizing on cpu…")
    kw = {"num_speakers": num_speakers} if num_speakers else {}
    result = pipeline(str(wav), **kw)
    # pyannote 4.x returns DiarizeOutput(speaker_diarization=Annotation);
    # 3.x returns a plain Annotation directly.
    ann = getattr(result, "speaker_diarization", result)
    turns = [{"start": seg.start, "end": seg.end, "speaker": spk}
             for seg, _, spk in ann.itertracks(yield_label=True)]
    speakers = sorted({t["speaker"] for t in turns})
    log(f"found {len(speakers)} speaker(s), {len(turns)} turns")
    return turns


def _speaker_for(start: float, end: float, turns: list[dict]) -> str | None:
    """Speaker whose diarization turn overlaps this word/segment the most."""
    best, best_ov = None, 0.0
    mid = (start + end) / 2
    for t in turns:
        ov = max(0.0, min(end, t["end"]) - max(start, t["start"]))
        if ov > best_ov:
            best, best_ov = t["speaker"], ov
    if best is None:  # no overlap: fall back to nearest turn by midpoint
        best = min(turns, key=lambda t: abs(((t["start"]+t["end"])/2) - mid),
                   default={}).get("speaker") if turns else None
    return best


# --- Step 4/5: merge + emit ---------------------------------------------------

def _fmt_ts(t: float) -> str:
    h, rem = divmod(int(t), 3600)
    m, s = divmod(rem, 60)
    ms = int((t - int(t)) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_turns(words: list[dict], segments: list[dict], turns: list[dict] | None):
    """Group content into (speaker, start, end, text) turns."""
    units = words if words else segments
    key = "word" if words else "text"
    out: list[dict] = []
    for u in units:
        spk = _speaker_for(u["start"], u["end"], turns) if turns else None
        txt = u[key]
        if out and out[-1]["speaker"] == spk and words:
            out[-1]["end"] = u["end"]
            out[-1]["text"] += txt          # word tokens already carry leading space
        elif out and out[-1]["speaker"] == spk and not words:
            out[-1]["end"] = u["end"]
            out[-1]["text"] += " " + txt
        else:
            out.append({"speaker": spk, "start": u["start"], "end": u["end"],
                        "text": txt if words else txt})
    for t in out:
        t["text"] = t["text"].strip()
    return out


def emit(turns: list[dict], stem: str, diarized: bool) -> dict:
    txt_path = TRANSCRIPTS_DIR / f"{stem}.hq.txt"
    srt_path = TRANSCRIPTS_DIR / f"{stem}.hq.srt"
    md_path = TRANSCRIPTS_DIR / f"{stem}.hq.md"

    def label(t):
        return f"[{t['speaker']}] " if diarized and t.get("speaker") else ""

    txt_path.write_text(
        "\n\n".join(f"{label(t)}{t['text']}" for t in turns) + "\n", encoding="utf-8")

    with srt_path.open("w", encoding="utf-8") as f:
        for i, t in enumerate(turns, 1):
            f.write(f"{i}\n{_fmt_ts(t['start'])} --> {_fmt_ts(t['end'])}\n"
                    f"{label(t)}{t['text']}\n\n")

    with md_path.open("w", encoding="utf-8") as f:
        f.write(f"# Transcript — {stem}\n\n")
        for t in turns:
            who = f"**{t['speaker']}** " if diarized and t.get("speaker") else ""
            f.write(f"{who}`{_fmt_ts(t['start'])}` {t['text']}\n\n")

    return {"txt": str(txt_path), "srt": str(srt_path), "md": str(md_path)}


# --- Orchestration ------------------------------------------------------------

def run(src: Path, *, model: str, language: str, denoise: str, do_diarize: bool,
        hf_token: str | None, num_speakers: int | None, quant: str) -> dict:
    if not src.exists():
        raise FileNotFoundError(src)
    log(f"input: {src.name}")
    wav = preprocess(src, denoise)
    units, meta = transcribe(wav, model, language, quant)
    words, segments = meta["words"], meta["segments"]

    turns_diar = None
    if do_diarize:
        if not hf_token:
            # Fall back to the token stored on the machine (huggingface-cli login
            # or HF_TOKEN). Lets diarization "just work" if you're already logged in.
            try:
                from huggingface_hub import get_token
                hf_token = get_token()
            except Exception:
                hf_token = None
        if not hf_token:
            raise RuntimeError("--diarize needs a Hugging Face token (none found via "
                               "HF_TOKEN, --hf-token, or huggingface-cli login).")
        turns_diar = diarize(wav, hf_token, num_speakers)

    turns = build_turns(words, segments, turns_diar)
    outputs = emit(turns, src.stem.replace(" ", "_"), diarized=bool(turns_diar))
    log(f"done → {outputs['txt']}")
    return {"language": meta["info"].language, "turns": len(turns),
            "diarized": bool(turns_diar), "outputs": outputs}


def main() -> int:
    ap = argparse.ArgumentParser(description="High-quality offline transcription.")
    ap.add_argument("audio", type=Path)
    ap.add_argument("--model", default="large-v3",
                    help="whisper size or HF repo id (default: large-v3)")
    ap.add_argument("--lang", default="auto", help="language code or 'auto'")
    ap.add_argument("--denoise", default="ffmpeg", choices=["ffmpeg", "none"])
    ap.add_argument("--diarize", action="store_true", help="add speaker labels")
    ap.add_argument("--num-speakers", type=int, default=None)
    ap.add_argument("--hf-token", default=os.environ.get("HF_TOKEN"))
    ap.add_argument("--quant", default="int8", help="compute type (int8|float32)")
    ap.add_argument("--json", action="store_true",
                    help="print a machine-readable JSON result line (for the web app)")
    a = ap.parse_args()
    try:
        res = run(a.audio, model=a.model, language=a.lang, denoise=a.denoise,
                  do_diarize=a.diarize, hf_token=a.hf_token,
                  num_speakers=a.num_speakers, quant=a.quant)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    if a.json:
        import json as _json
        res["text"] = Path(res["outputs"]["txt"]).read_text(encoding="utf-8").strip()
        print("HQ_JSON:" + _json.dumps(res, ensure_ascii=False))
    else:
        print(res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
