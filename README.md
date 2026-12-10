<a id="readme-top"></a>

<!-- SHIELDS -->
[![Stargazers][stars-shield]][stars-url]
[![Issues][issues-shield]][issues-url]
[![License][license-shield]][license-url]
[![Offline][offline-shield]][offline-url]
[![Platform][platform-shield]][platform-url]

<!-- HEADER -->
<br />
<div align="center">
  <h1 align="center">🎙️ Audio Transcriber</h1>

  <p align="center">
    A fully <strong>offline</strong> audio transcriber — upload a recording, get a clean
    transcript. No cloud, no API keys, nothing leaves your machine.
    <br /><br />
    <a href="https://rafsunsheikh.github.io/audio-transcriber/"><strong>Project page »</strong></a>
    &middot;
    <a href="#getting-started"><strong>Get started »</strong></a>
    <br /><br />
    <a href="#usage">Usage</a>
    &middot;
    <a href="https://github.com/rafsunsheikh/audio-transcriber/issues">Report Bug</a>
    &middot;
    <a href="https://github.com/rafsunsheikh/audio-transcriber/issues">Request Feature</a>
  </p>
</div>

<!-- TABLE OF CONTENTS -->
<details>
  <summary>Table of Contents</summary>
  <ol>
    <li><a href="#about-the-project">About The Project</a>
      <ul><li><a href="#built-with">Built With</a></li></ul>
    </li>
    <li><a href="#getting-started">Getting Started</a>
      <ul>
        <li><a href="#prerequisites">Prerequisites</a></li>
        <li><a href="#installation">Installation</a></li>
      </ul>
    </li>
    <li><a href="#usage">Usage</a></li>
    <li><a href="#high-quality-offline-mode">High Quality Offline Mode</a></li>
    <li><a href="#how-it-works">How It Works</a></li>
    <li><a href="#output-formats">Output Formats</a></li>
    <li><a href="#configuration">Configuration</a></li>
    <li><a href="#project-layout">Project Layout</a></li>
    <li><a href="#limitations">Limitations</a></li>
    <li><a href="#license">License</a></li>
    <li><a href="#contact">Contact</a></li>
    <li><a href="#acknowledgments">Acknowledgments</a></li>
  </ol>
</details>

<!-- ABOUT -->
## About The Project

Drop an audio file in your browser and get back a transcript — plus an optional
English translation — processed entirely on-device with
[whisper.cpp][whisper-url] and the **large-v3** model. No audio leaves your
machine, and no API keys are required.

Built for multilingual speech (originally Bengali call recordings with
code-switched English), but it works for any language Whisper supports.

Two engines share one upload page:

- **Standard** — whisper.cpp (`whisper-cli`): fast, simple, transcript + optional
  English translation.
- **High quality (offline)** — [`faster-whisper`](https://github.com/SYSTRAN/faster-whisper)
  large-v3 + [`pyannote.audio`](https://github.com/pyannote/pyannote-audio) speaker
  diarization, for **speaker-labelled** transcripts. See
  [High Quality Offline Mode](#high-quality-offline-mode).

> [!NOTE]
> **Real-time classroom translation** lives in its own project:
> [**ClassCaption**](https://github.com/rafsunsheikh/classcaption) — live English →
> Chinese/Vietnamese captions on students' phones over the local network.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

### Built With

[![Python][python-shield]][python-url]
[![Flask][flask-shield]][flask-url]
[![whisper.cpp][whisper-shield]][whisper-url]

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- GETTING STARTED -->
## Getting Started

Everything runs on a single Mac. Set it up once, then transcribe from the browser.

### Prerequisites

- **macOS on Apple Silicon** (uses whisper.cpp's Metal backend; falls back to CPU
  elsewhere — same commands, just slower).
- **[Homebrew](https://brew.sh)** — for `whisper-cpp` and `ffmpeg`.
- **Python 3.10+**.

### Installation

```bash
# 1. Install everything (system deps, Python venv, model download)
./install.sh

# 2. Run the app (opens http://127.0.0.1:5005 in your browser)
./run.sh
```

> First run downloads the large-v3 model (~2.9 GB). Want something faster/smaller?
> `MODEL=small ./install.sh` then `MODEL=small ./run.sh`
> (`tiny | base | small | medium | large-v3`).

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- USAGE -->
## Usage

Drop an audio file into the page, pick a source language (or auto-detect), tick
**translate to English** if you want it, and hit **Transcribe**. Results appear
inline with `.txt` and `.srt` downloads.

Supported inputs: `m4a, mp3, wav, aac, flac, ogg, opus, mp4, mov, webm, mkv`.

For speaker labels and the strongest offline accuracy, tick **High quality** —
see the next section.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- HQ MODE -->
## High Quality Offline Mode

The **High quality** option runs a stronger, fully-offline pipeline
(`transcribe_hq.py`) in a dedicated virtualenv (`.venv-asr`):

```
denoise (ffmpeg) → faster-whisper large-v3 (Silero VAD + word timestamps)
                 → pyannote speaker diarization → speaker-labelled .txt / .srt / .md
```

One-time setup for this engine (kept separate so the main app stays lightweight):

```bash
# create the HQ environment (uv or python -m venv both work)
uv venv .venv-asr --python 3.12
uv pip install --python .venv-asr/bin/python faster-whisper pyannote.audio

# diarization models are gated — accept the terms once and log in:
#   https://huggingface.co/pyannote/speaker-diarization-community-1
huggingface-cli login
```

Then tick **High quality** (and optionally **Label speakers**) on the page, or run
it directly:

```bash
.venv-asr/bin/python transcribe_hq.py path/to/audio.m4a --lang bn --diarize
```

> [!TIP]
> On clean audio, this approaches commercial-cloud quality. On hard, noisy, or
> heavily code-switched audio, a cloud service can still transcribe more
> accurately — see [Limitations](#limitations).

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- HOW IT WORKS -->
## How It Works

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

The standard pipeline decodes any input to 16 kHz mono WAV with `ffmpeg`, then runs
`whisper-cli`. A few flags carry the weight:

| Flag | Purpose |
|------|---------|
| `ffmpeg -ar 16000 -ac 1` | whisper.cpp requires 16 kHz mono PCM; this decodes any input format. |
| `--language <code>` | Forcing the language avoids silent mis-detection (which caused garbled output in early tests). |
| `-mc 0` (`--max-context 0`) | **Critical:** stops the decoder feeding its own output back in, which otherwise causes runaway repetition loops. |
| `--translate` | Whisper's built-in task that outputs English regardless of source language. |
| `--output-txt --output-srt` | Emits both a clean reading copy and a timestamped subtitle file. |

The HQ pipeline adds Silero VAD segmentation (better long-audio capture), word-level
timestamps, and pyannote diarization on top of `faster-whisper`.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- OUTPUT -->
## Output Formats

- **`.txt`** — plain transcript, one segment per line, chronological order
  (speaker-labelled in HQ mode).
- **`.srt`** — same content with timestamps, for alignment and spot-checking. When
  you request a translation, align source ↔ English **by timestamp** (not line
  number — the two passes segment slightly differently).
- **`.md`** *(HQ mode)* — a readable, speaker-attributed transcript.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- CONFIGURATION -->
## Configuration

Override behavior with environment variables:

| Variable | Applies to | Purpose |
|----------|-----------|---------|
| `PORT` | app | Web server port (default `5005`). |
| `MODEL` | `install.sh` / `run.sh` | Standard model size (`tiny…large-v3`). |
| `MODEL_PATH` | standard engine | Path to the whisper.cpp model file. |
| `WHISPER_BIN`, `FFMPEG_BIN` | standard engine | Override binary locations. |
| `HQ_TIMEOUT` | HQ engine | Seconds before a high-quality run times out. |

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- LAYOUT -->
## Project Layout

```
audio-transcriber/
├── app.py              # Flask server (routes + upload handling)
├── transcribe.py       # standard pipeline: ffmpeg + whisper-cli wrapper
├── transcribe_hq.py    # high-quality pipeline: faster-whisper + pyannote (in .venv-asr)
├── templates/
│   └── index.html      # upload UI + results page
├── static/
│   └── style.css       # styling
├── docs/               # project page (GitHub Pages) and its screenshots
├── models/             # (gitignored) Whisper weights, fetched by install.sh
├── uploads/            # (gitignored) uploaded audio + intermediate WAVs
├── transcripts/        # (gitignored) generated .txt / .srt / .md outputs
├── install.sh          # one-command setup
├── run.sh              # one-command launch
├── requirements.txt    # Python deps (Flask)
├── LICENSE
└── README.md
```

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- LIMITATIONS -->
## Limitations

- **Standard mode has no speaker labels** — use High quality mode for diarization.
- **Occasional localized artifacts** on unclear audio / crosstalk.
- **Machine translation is approximate** — a strong working draft, not certified.
- **Processing is synchronous** — long files keep the browser tab waiting (with a
  spinner). Fine for personal/local use; a production deployment would add a job queue.
- **Hardest audio** (noisy, phone-quality, heavily code-switched) still favors a
  commercial cloud ASR for top accuracy; this project prioritizes privacy and cost.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- LICENSE -->
## License

Distributed under the MIT License. See [`LICENSE`](LICENSE) for details.

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- CONTACT -->
## Contact

MD Rafsun Sheikh — [@rafsunsheikh](https://github.com/rafsunsheikh)

Project link: [https://github.com/rafsunsheikh/audio-transcriber](https://github.com/rafsunsheikh/audio-transcriber)

Project page: [https://rafsunsheikh.github.io/audio-transcriber/](https://rafsunsheikh.github.io/audio-transcriber/)

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- ACKNOWLEDGMENTS -->
## Acknowledgments

- [whisper.cpp](https://github.com/ggml-org/whisper.cpp) — on-device Whisper inference
- [OpenAI Whisper](https://github.com/openai/whisper) — the underlying speech model
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper) — CTranslate2 Whisper engine
- [pyannote.audio](https://github.com/pyannote/pyannote-audio) — speaker diarization
- [FFmpeg](https://ffmpeg.org) — audio decoding

<p align="right">(<a href="#readme-top">back to top</a>)</p>

<!-- MARKDOWN LINKS & IMAGES -->
[stars-shield]: https://img.shields.io/github/stars/rafsunsheikh/audio-transcriber.svg?style=for-the-badge
[stars-url]: https://github.com/rafsunsheikh/audio-transcriber/stargazers
[issues-shield]: https://img.shields.io/github/issues/rafsunsheikh/audio-transcriber.svg?style=for-the-badge
[issues-url]: https://github.com/rafsunsheikh/audio-transcriber/issues
[license-shield]: https://img.shields.io/github/license/rafsunsheikh/audio-transcriber.svg?style=for-the-badge
[license-url]: https://github.com/rafsunsheikh/audio-transcriber/blob/main/LICENSE
[offline-shield]: https://img.shields.io/badge/100%25-offline-2ea44f?style=for-the-badge
[offline-url]: https://github.com/rafsunsheikh/audio-transcriber
[platform-shield]: https://img.shields.io/badge/macOS-Apple%20Silicon-black?style=for-the-badge&logo=apple
[platform-url]: https://github.com/rafsunsheikh/audio-transcriber
[python-shield]: https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white
[python-url]: https://www.python.org
[flask-shield]: https://img.shields.io/badge/Flask-000000?style=for-the-badge&logo=flask&logoColor=white
[flask-url]: https://flask.palletsprojects.com
[whisper-shield]: https://img.shields.io/badge/whisper.cpp-004080?style=for-the-badge
[whisper-url]: https://github.com/ggerganov/whisper.cpp
