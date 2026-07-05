# 🎧 Live Lecture Mode — real-time translation for your class

Your Mac listens to your lecture, transcribes your English, translates it to
**Chinese** and **Vietnamese** with a local LLM, and pushes captions to your
students' phones over the classroom Wi-Fi. Each student picks their language and
**reads *and* hears** the lecture in real time. Everything runs on your Mac —
**no audio ever leaves the room**, no internet required, no accounts.

```
Your Mac (the engine)                              Student phones (headphones)
┌───────────────────────────────────────┐   Wi-Fi   ┌────────────────────────┐
│ mic → whisper-stream  (English text)   │  (LAN)    │ open http://<mac>:5005 │
│     → gemma4 (Ollama)  → 中文 / Tiếng Việt │ ───────▶ │  /student              │
│     → broadcast to everyone (SSE)      │  captions │ read caption + hear it │
└───────────────────────────────────────┘           └────────────────────────┘
```

Typical delay from you speaking to a student hearing it: **~2–4 seconds** (that's
the transcription + translation time — the network itself is milliseconds).

---

## One-time setup

You already have everything except, potentially, Ollama running. Check:

```bash
ollama serve            # start the local LLM server (if not already running)
ollama list             # should show 'gemma4'
```

The live speech model (`models/ggml-small.en.bin`) is already downloaded.

---

## Running a class

1. **Start the engine** on your Mac:

   ```bash
   ./run.sh
   ```

   It opens the **Teacher Console** (`http://<your-mac-ip>:5005/live`) showing a
   big QR code and the student link.

2. **Students connect** — they join the same Wi-Fi, then scan the QR code (or type
   the address). They pick **中文** or **Tiếng Việt**, tap **Start**, and put on
   headphones.

3. **Click ▶ Start lecture** and just talk. Watch the *Live feed* panel to confirm
   your words are being transcribed and translated. The console also shows how many
   students are connected.

4. **Click ■ Stop lecture** when you're done.

Students can, on their own phones: switch language, turn audio on/off, enlarge the
text, change the speaking speed, or choose **"Play everything"** vs. **"Keep up
with live"** (skip ahead to stay in sync if they fall behind).

---

## Getting the best quality

The single biggest factor is your **microphone and the room**:

- **Use a headset, lapel, or USB mic**, not the built-in laptop mic. A close mic
  gives clean, loud speech that transcribes far more accurately and stops Whisper
  from "hallucinating" text during quiet moments.
- Set that mic as the input in **System Settings → Sound → Input**.
- Speak in complete sentences with natural pauses — the app finalizes a caption at
  each pause, so pauses = clean sentence boundaries = better translation.

**If you see spurious lines during silence**, raise the voice-detection threshold:

```bash
VAD_THOLD=0.80 ./run.sh      # default is 0.70; higher = ignores quieter sound
```

**If accuracy matters more than speed**, use a larger speech model:

```bash
# one-time download (~1.5 GB), better on technical vocabulary:
curl -L -o models/ggml-medium.en.bin \
  https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-medium.en.bin
STREAM_MODEL="$(pwd)/models/ggml-medium.en.bin" ./run.sh
```

---

## The Wi-Fi gotcha (read this before class!)

Many university networks turn on **"client isolation"** (a.k.a. AP isolation),
which blocks devices on the same Wi-Fi from talking to each other. If students
**can't open the link**, this is almost certainly why. Test it *before* your first
real lecture. Workarounds, in order of convenience:

1. **Personal hotspot** — turn on your phone's hotspot, connect your Mac *and* the
   students to it. Simple, and no internet data is used (traffic stays local).
2. **A cheap travel/pocket router** (~$20–40) — plug it in, everyone joins its
   Wi-Fi. Best for a recurring class; it's a dedicated private network.
3. **Ask campus IT** to allow device-to-device traffic on a specific SSID, or to
   put your Mac and the classroom on a network segment that permits it.

To find your Mac's address at any time: `ipconfig getifaddr en0`.

---

## Tuning knobs (environment variables)

| Variable | Default | What it does |
|----------|---------|--------------|
| `PORT` | `5005` | Web server port. |
| `VAD_THOLD` | `0.70` | Voice-activity threshold. Higher = ignore quieter sound. |
| `VAD_LENGTH_MS` | `8000` | Max length of one caption chunk (ms). |
| `STREAM_MODEL` | `models/ggml-small.en.bin` | Whisper model for live English. |
| `OLLAMA_MODEL` | `gemma4` | Local LLM used for translation. |
| `CAPTURE_DEVICE` | `-1` | Mic device index (`-1` = system default). |

---

## Adding another language

Students already get the languages defined in `live.py` → `LANGUAGES`. To add,
say, Korean, add one entry:

```python
"ko": {"label": "한국어", "english": "Korean", "bcp47": "ko-KR", "say_voice": "Yuna"},
```

It flows through automatically — the translator, the student language picker, and
the on-device speech all pick it up. (Check `say -v '?'` for an installed voice for
the server-side fallback.)

---

## How it works / limitations

- **STT**: `whisper-stream` in VAD mode (`--step 0`) emits one clean block per
  spoken sentence; `live.py` parses it, trims overlap between chunks, and filters
  Whisper's non-speech artifacts (`(door opens)`, "thanks for watching", …).
- **Translation**: one warm Ollama call per sentence returns both languages
  (~1 s). Thinking is disabled for speed and consistency.
- **Delivery**: Server-Sent Events (`/stream`) — one-directional, auto-reconnecting,
  perfect for receive-only student devices. Tiny text packets, not audio.
- **Speech**: each phone speaks the caption with its built-in voice (Web Speech
  API). Phones lacking a Chinese/Vietnamese voice fall back to audio rendered by
  your Mac's `say` voices, served from `/say`.
- **Known limitation**: Whisper can invent plausible text during silence or on a
  noisy far-field mic. A close mic + `VAD_THOLD` handle it in practice. Machine
  translation is a strong aid, not a certified interpretation.
