# HAM-SPEECH-TO-TEXT

Live speech-to-text for amateur radio. Captures audio from a local device or a
remote KiwiSDR receiver, transcribes it with faster-whisper, extracts callsigns
(including phonetic spelling), attempts speaker identification, and streams the
results to a web dashboard.

---

## What it does

**Transcription** — Continuous capture and transcription using
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) (CTranslate2 Whisper).
Runs `large-v3` on CUDA in float16 by default. An RMS gate skips silent chunks,
and a text filter suppresses the hallucinated boilerplate Whisper tends to emit
on dead air ("thanks for watching", repeated single-word loops).

**Callsign extraction** — Two passes over every transcript line:

- a literal pass matching callsign-shaped tokens (`W1AW`, `KK4ABC`)
- a phonetic pass that maps spoken alphabets back to symbols, then finds
  callsign-shaped runs. It understands ITU/NATO (`alfa bravo charlie`), older
  military (`able baker charlie`), common DX substitutions
  (`america boston canada`), and radio digit forms (`niner`, `fife`, `tree`).

Callsigns are tracked across transmissions and promoted from *decoded* to
*confirmed* once heard more than once, so a single garbled mishearing doesn't
get treated as a real station.

**QRZ callsign lookup** — Optional. Confirmed callsigns are looked up against the
[QRZ.com](https://www.qrz.com) XML API on a background thread, returning operator
name, QTH, and grid square. Results are cached (including misses) so each call is
queried once per session.

Because a fabricated callsign doesn't resolve, this doubles as the strongest
false-positive filter available — a mis-decode like `W1AWK` comes back
"not found in QRZ" while a real station returns a record.

**Speaker identification** — Optional voiceprint labelling. Each speech segment
is embedded with `pyannote/embedding` and matched by cosine similarity against
running per-speaker centroids, producing stable `Ham1`, `Ham2`, … labels.
Stickiness and switch margins damp label flapping, and centroids persist to
`state/voice_id.json` so labels survive restarts. See
[Status and limitations](#status-and-limitations) before relying on this.

**Two audio sources** — A local sound device (a real interface, or a virtual one
such as VoiceMeeter/VB-Cable fed from your rig), or a remote **KiwiSDR** —
letting you transcribe any band on any public KiwiSDR receiver without local
hardware.

**Web output** — Each line is POSTed to a small PHP endpoint that serves a live
streaming transcript page with callsign and speaker badges.

---

## Pipeline

```
audio source ──► RMS gate ──► faster-whisper ──► text gate ──┬─► callsign tracker
(local | Kiwi)                                               │        │
                                                             │        └─► QRZ lookup
                                                             │           (confirmed only)
                                                             └─► voice ID (optional)
                                                                      │
                                                                      ▼
                                                             POST ──► web dashboard
```

Only *confirmed* callsigns — those heard in more than one transmission — are sent
to QRZ, so the confirmation threshold acts as a pre-filter and keeps API volume low.

---

## Requirements

- Python 3.11+ (3.13 in the provided environment)
- NVIDIA GPU with CUDA 12 strongly recommended — `large-v3` on CPU is far slower
  than real time
- An audio input device, or network access to a KiwiSDR

---

## Install

```bash
git clone https://github.com/Bubba-Zanetti/HAM-SPEECH-TO-TEXT.git
cd HAM-SPEECH-TO-TEXT
conda env create -f environment.yml
conda activate hamstt
```

Or with pip:

```bash
pip install faster-whisper "ctranslate2[cuda12]" sounddevice numpy requests
```

### Optional: speaker identification

Not included in `environment.yml` — install only if you want voice ID:

```bash
pip install pyannote.audio torch
```

`pyannote/embedding` is a gated model. Accept its terms on Hugging Face, then
export a token:

```bash
export PYANNOTE_AUTH_TOKEN=hf_xxxxxxxxxxxx
```

If the token or the packages are missing, voice ID degrades to `Ham?` labels and
everything else keeps working.

### Optional: QRZ lookup

Needs a QRZ.com account with XML API access. No extra packages — it uses the
standard library. Export your credentials before running; they are read from the
environment and must never be committed:

```bash
export QRZ_USER=your_callsign
export QRZ_PASS=your_qrz_password
```

Without them the lookup disables itself at startup and everything else continues
to work.

### Optional: KiwiSDR source

`kiwi_source.py` shells out to `kiwirecorder.py`, which is not vendored here.
Fetch it into `third_party/`:

```bash
git clone https://github.com/jks-prv/kiwiclient third_party/kiwiclient
```

---

## Configuration

Runtime settings live in [`src/hamstt/config.py`](src/hamstt/config.py):

| Setting | Default | Notes |
| --- | --- | --- |
| `MODEL_NAME` | `large-v3` | Any faster-whisper model; `small.en` is much faster |
| `DEVICE` / `COMPUTE_TYPE` | `cuda` / `float16` | Use `cpu` / `int8` without a GPU |
| `AUDIO_SOURCE` | `local` | `local` or `kiwi` |
| `DEVICE_NAME` | `VoiceMeeter Aux Output` | Substring match on the input device name |
| `SAMPLE_RATE` | `16000` | Whisper's native rate — leave alone |
| `CHUNK_SECONDS` | `10.0` | Capture window per transcription |
| `KIWI_HOST` / `KIWI_PORT` | — | KiwiSDR endpoint |
| `KIWI_FREQ_KHZ` / `KIWI_MODE` | — | e.g. `7262.0` / `lsb` |
| `KIWI_LOW_CUT_HZ` / `KIWI_HIGH_CUT_HZ` | `100` / `2800` | Passband |
| `BEAM_SIZE` | `5` | Lower is faster, less accurate |
| `RMS_THRESHOLD` | `0.001` | Below this a chunk is treated as silence |
| `ENABLE_VOICE_ID` | `True` | Requires pyannote |
| `VOICE_ID_MIN_SIMILARITY` | `0.72` | Cosine threshold for matching a known speaker |
| `VOICE_ID_STICKINESS_MARGIN` | `0.08` | Bias toward keeping the current speaker |
| `VOICE_ID_SWITCH_MARGIN` | `0.06` | Margin needed to hand off to another speaker |
| `VOICE_ID_SUBWINDOW_SECONDS` | `1.5` | Sub-window used for the embedding |
| `ENABLE_QRZ_LOOKUP` | `True` | Requires `QRZ_USER` / `QRZ_PASS` |
| `QRZ_XML_BASE` | QRZ XML endpoint | Rarely needs changing |
| `QRZ_AGENT` | `HAMSTT/1.0` | User-Agent sent to QRZ |
| `QRZ_MIN_INTERVAL` | `0.2` | Seconds between lookups |

To list your input devices:

```bash
python -c "import sounddevice as sd; print(sd.query_devices())"
```

### Secrets

Credentials come from the environment and must never be committed:

| Variable | Purpose |
| --- | --- |
| `HAMSTT_API_KEY` | Shared secret for the ingest endpoint — must match `$SECRET` in `web/ingest.php` |
| `HAMSTT_ENDPOINT_URL` | Ingest URL |
| `PYANNOTE_AUTH_TOKEN` | Hugging Face token for the embedding model |
| `QRZ_USER` / `QRZ_PASS` | QRZ.com XML API credentials |
| `RADIOTRON_FTP_SITE` | Site profile for the web upload script |

---

## Running

Full pipeline — transcription, callsigns, voice ID, posting:

```bash
python src/hamstt/app.py
```

Minimal transcribe-only demo, no callsigns or posting:

```bash
python run_simple.py
```

`Ctrl+C` stops either. Console output looks like:

```
[14:22:07] CQ CQ this is whiskey one alfa whiskey calling
[14:22:07] [CALLSIGNS] W1AW
[14:22:19] [CONFIRMED] W1AW
[14:22:20] [QRZ] W1AW | Hiram Percy Maxim | Newington, CT, USA | Grid=FN31 | https://www.qrz.com/db/W1AW
```

---

## Web dashboard

`web/` holds the server side:

- `ingest.php` — authenticated endpoint receiving transcript lines
- `stream.html` / `stream2.html` — live transcript views (desktop and mobile)
- `ping.php` — health check

Set `$SECRET` in `ingest.php` to the same value as `HAMSTT_API_KEY`, from an
uncommitted file or the server environment.

---

## Project layout

```
src/hamstt/
  app.py               orchestration loop
  config.py            all runtime settings
  asr/fw_model.py      faster-whisper wrapper
  audio/capture_sd.py  local device capture
  audio/kiwi_source.py KiwiSDR capture via kiwirecorder
  callsigns/           phonetic mapping + decode/confirm tracking
  diarize/voice_id.py  pyannote voiceprint speaker labelling
  lookup/qrz.py        QRZ.com XML lookup for confirmed callsigns
  filtering/           RMS gate + hallucination text filter
  post/                HTTP posting to the web endpoint
web/                   PHP ingest + live transcript pages
run_simple.py          minimal standalone transcriber
```

---

## Status and limitations

Working software, actively changing — not a finished product.

- **Speaker identification is experimental.** Because audio is segmented on a
  fixed timer rather than at transmission boundaries, a chunk spanning an unkey
  produces a blended embedding matching neither speaker. On narrowband SSB/FM
  audio this over-segments badly, creating far more `HamN` labels than there are
  real stations. Treat the labels as a hint, not ground truth.
- **Callsign extraction has known gaps.** Callsigns with numeric prefixes
  (`2E0ABC`, `9A1A`, `4X4XX`) are not parsed correctly, portable indicators
  (`W1AW/P`) are not handled, and two callsigns spoken with no filler between
  them can be merged. Ambiguous English words in the phonetic map (`for`, `too`,
  `oh`) occasionally produce false positives.
- **Windows/CUDA paths are hardcoded** in `app.py` (`os.add_dll_directory` for
  CUDA 12.6). Adjust or remove for other setups.
- **No test suite yet.**

---

## Troubleshooting

**"Input device not found"** — `DEVICE_NAME` is a case-insensitive substring
match; check the exact name with the `query_devices()` command above.

**Transcription lags behind real time** — use a smaller model (`small.en`),
lower `BEAM_SIZE`, or shorten `CHUNK_SECONDS`. The recorder drops the oldest
chunks when it falls behind and logs `[RECORDER] queue full`.

**CUDA DLL errors on Windows** — edit the `os.add_dll_directory` call at the top
of `app.py` to match your installed CUDA version.

**Voice ID always reports `Ham?`** — pyannote isn't installed, or
`PYANNOTE_AUTH_TOKEN` is unset / hasn't accepted the model's terms.

**"Kiwi script not found"** — clone `kiwiclient` into `third_party/` as above.

**"QRZ lookup: disabled"** — `QRZ_USER` / `QRZ_PASS` are unset. If set but
lookups fail, confirm your QRZ account has XML API access.

**Lots of nonsense text during silence** — raise `RMS_THRESHOLD`; Whisper
hallucinates confidently on noise.
