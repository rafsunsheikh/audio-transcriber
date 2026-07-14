# 🎙️ Audio Transcriber

A lightweight, **fully offline** audio transcription app. Upload a recording in your
browser and get back a transcript — plus an optional English translation — processed
entirely on-device with [whisper.cpp](https://github.com/ggerganov/whisper.cpp) and the
**large-v3** model. No audio leaves your machine; no API keys required.

Built for multilingual speech (originally Bengali call recordings with code-switched
English), but works for any language Whisper supports.

> **🎬 Live classroom translation** now lives in its own project:
> **[ClassCaption](https://github.com/rafsunsheikh/classcaption)** — real-time
> English → Chinese/Vietnamese captions on students' phones over the LAN.

> **✨ High-quality offline mode:** tick "High quality" on the page for
> faster-whisper large-v3 + speaker diarization (needs the `.venv-asr` setup).

---

## Quick start

```bash
# 1. Install everything (system deps, Python venv, model download)
./install.sh

# 2. Run the app (opens http://127.0.0.1:5005 in your browser)
./run.sh
```

That's it. Drop an audio file in the page, pick a language (or auto-detect), tick
"translate to English" if you want it, and hit **Transcribe**.

> First run downloads the large-v3 model (~2.9 GB). Want something faster/smaller?
> `MODEL=small ./install.sh` then `MODEL=small ./run.sh` (`tiny | base | small | medium | large-v3`).

---

## How it works

### Conceptual architecture

```mermaid
flowchart LR
    A["🎙️ Audio upload<br/>(any format)"] --> B["🌐 Browser UI<br/>(Flask)"]
    B --> C["🧠 Whisper engine<br/>(large-v3)"]
    C --> D["📝 Transcript<br/>(source language)"]
    C --> E["🌍 Translation<br/>(English, optional)"]
    D --> F["⬇️ .txt + .srt<br/>downloads"]
    E --> F

    style A fill:#e3f2fd,stroke:#1565c0
    style B fill:#ede7f6,stroke:#4527a0
    style C fill:#fff3e0,stroke:#e65100
    style D fill:#e8f5e9,stroke:#2e7d32
    style E fill:#e8f5e9,stroke:#2e7d32
    style F fill:#f3e5f5,stroke:#6a1b9a
```

### Logical architecture

```mermaid
flowchart TD
    subgraph Browser["🌐 Browser"]
        UI["index.html<br/>upload form + results"]
    end

    subgraph Server["🐍 Flask server (app.py)"]
        ROUTE["POST /transcribe"]
        DL["GET /download/&lt;file&gt;"]
    end

    subgraph Core["⚙️ Pipeline (transcribe.py)"]
        FF["ffmpeg<br/>→ 16 kHz mono WAV"]
        DET["detect_language()<br/>(if auto)"]
        P1["whisper-cli<br/>--language X -mc 0<br/>(transcribe)"]
        P2["whisper-cli<br/>--translate -mc 0<br/>(English, optional)"]
    end

    MODEL[("models/<br/>ggml-large-v3.bin")]
    OUT["transcripts/<br/>*.txt · *.srt"]
    UP["uploads/<br/>audio + .wav"]

    UI -->|file + options| ROUTE
    ROUTE --> FF --> UP
    FF --> DET
    DET --> P1
    FF --> P1
    FF --> P2
    MODEL -.loaded by.-> P1
    MODEL -.loaded by.-> P2
    P1 --> OUT
    P2 --> OUT
    OUT -->|JSON text| UI
    OUT --> DL
    DL -->|file| UI

    style UI fill:#ede7f6,stroke:#4527a0
    style ROUTE fill:#e1f5fe,stroke:#0277bd
    style DL fill:#e1f5fe,stroke:#0277bd
    style FF fill:#fff3e0,stroke:#e65100
    style DET fill:#fff3e0,stroke:#e65100
    style P1 fill:#fff3e0,stroke:#e65100
    style P2 fill:#fff3e0,stroke:#e65100
    style MODEL fill:#fce4ec,stroke:#c2185b
    style OUT fill:#e8f5e9,stroke:#2e7d32
    style UP fill:#e3f2fd,stroke:#1565c0
```

### Request sequence

```mermaid
sequenceDiagram
    participant U as Browser
    participant F as Flask
    participant FF as ffmpeg
    participant W as whisper-cli
    participant M as large-v3

    U->>F: POST /transcribe (audio + language + translate?)
    F->>FF: decode → 16 kHz mono WAV
    opt language = auto
        F->>W: --detect-language
        W->>M: sample first ~30 s
        M-->>W: language code
    end
    F->>W: transcribe (--language X -mc 0)
    W->>M: decode full audio
    M-->>W: segments + timestamps
    opt translate requested
        F->>W: --translate -mc 0
        W->>M: decode (translate task)
        M-->>W: English segments
    end
    F-->>U: JSON { transcript, translation, download links }
```

---

## Why the key flags matter

| Flag | Purpose |
|------|---------|
| `ffmpeg -ar 16000 -ac 1` | whisper.cpp requires 16 kHz mono PCM; this decodes any input format. |
| `--language <code>` | Forcing the language avoids silent mis-detection (which caused garbled "translated" output in early tests). |
| `-mc 0` (`--max-context 0`) | **Critical:** stops the decoder feeding its own output back in, which otherwise causes runaway repetition loops (one line repeated hundreds of times). |
| `--translate` | Whisper's built-in task that outputs English regardless of source language. |
| `--output-txt --output-srt` | Emits both a clean reading copy and a timestamped subtitle file. |

---

## Project layout

```
audio-transcriber/
├── app.py              # Flask web server (routes + upload handling)
├── transcribe.py       # core pipeline: ffmpeg + whisper-cli wrapper
├── templates/
│   └── index.html      # upload UI + results page
├── static/
│   └── style.css       # styling
├── models/             # (gitignored) Whisper weights, fetched by install.sh
├── uploads/            # (gitignored) uploaded audio + intermediate WAVs
├── transcripts/        # (gitignored) generated .txt / .srt outputs
├── install.sh          # one-command setup
├── run.sh              # one-command launch
├── requirements.txt    # Python deps (Flask)
└── README.md
```

---

## Output formats

- **`.txt`** — plain transcript, one segment per line, chronological order.
- **`.srt`** — same content with timestamps, for alignment and spot-checking against
  the audio. When you request a translation, align source ↔ English **by timestamp**
  (not line number — the two passes segment slightly differently).

---

## Requirements

- **macOS on Apple Silicon** (uses whisper.cpp's Metal backend; falls back to CPU
  elsewhere — commands are identical, just slower).
- **Homebrew** (for `whisper-cpp` and `ffmpeg`).
- **Python 3.10+**.

You can override binaries/model via env vars: `WHISPER_BIN`, `FFMPEG_BIN`, `MODEL_PATH`.

---

## Known limitations

- **No speaker labels (diarization)** — transcribes *what* and *when*, not *who*.
- **Occasional localized artifacts** on unclear audio / crosstalk.
- **Machine translation is approximate** — a strong working draft, not certified.
- **Processing is synchronous** — long files keep the browser tab waiting (with a
  spinner). Fine for personal/local use; for production you'd add a job queue.
