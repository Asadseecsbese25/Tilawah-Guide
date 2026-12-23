# Tilawah Guide

An offline desktop application that listens to your Quran recitation, checks each verse
against the reference text, and **locks your progress when you make a mistake until you recite the verse correctly**.

SE-200 Software Engineering project (BESE-16A, NUST SEECS). It implements the SRS and SDS
written for Assignments 2 and 3.

**Surahs included:** Al-Fatiha (7 verses), Ar-Rahman (78 verses), An-Nas (6 verses).

![Mistake screen](docs/screens/3_mistake_locked.png)

## What it does

- You choose a surah and a range of verses, press **Start**, and recite the highlighted verse (shown in **bold boxes**).
- Pause briefly (~1.5 s) at the end of a verse — or press **Space** / click **Check Verse** — to evaluate it.
- If the verse matches, the entire verse turns **green** and the bold boxes move to the next verse (reciting 2–3 short verses in one breath is also supported).
- If there is a wrong word, skipped word, extra word, or swapped words, the faulty word(s) turn
  **red and underlined**, a short sound plays, and the banner explains what happened. Progress
  stays locked on that verse until you recite it correctly.
- **Stop** or **Back** returns to the selection screen. **Resume** continues from the last verse reached.
- Everything runs on your computer. No internet is used while the application runs, and no audio,
  recognised text or mistake history is stored.

You may begin with *a'udhu billahi min ash-shaytan ir-rajim* and/or the *bismillah* before a surah;
these are accepted and not counted as extra words.

## Setup (Windows, one time)

1. Install **Python 3.10 or newer** from python.org (tick "Add Python to PATH").
2. Open a terminal in this folder and run:

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python tools\download_model.py base
python tools\check_setup.py --mic --model
python main.py
```

- `download_model.py` is the **only step that needs the internet**. It saves the speech model in `models/`.
- `check_setup.py --mic --model` records 3 seconds, shows your microphone level, loads the model and
  prints what it heard with its confidence. Run it before the first session.
- On Linux or macOS the same commands work (use `source .venv/bin/activate`).

### Try it without a microphone or model

```
python main.py --demo
```

A simulated reciter recites the surah you pick and makes one mistake, so you can see the colours,
the sound, the lock and the unlock. `python tools/simulate_session.py --surah 55 --mistake missing --at 10`
does the same in the terminal for any mistake type.

## Settings

The first time a session ends, `settings.json` is created in `%APPDATA%\TilawahGuide\`
(`~/.config/TilawahGuide/` on Linux). Besides the last surah and verse it holds these values.
You can also create the file yourself with only the keys you want to change. Wrong values are
ignored and the default is used.

| Key | Default | What it does |
| --- | --- | --- |
| `model_size` | `base` | Whisper size: `tiny`, `base`, `small`, `medium`. Bigger is more accurate and slower. Download it with `tools\download_model.py small` |
| `model_path` | `""` | Folder of any local CTranslate2 Whisper model (recommended: a Quran fine-tune such as `models/faster-whisper-base-ar-quran` with `tokenizer.json` bundled for offline use) |
| `compute_type` | `int8` | CPU precision of the model |
| `input_device` | `null` | Microphone number or name (`null` = the default microphone; avoid narrowband Bluetooth HFP mics if consonants are cut off) |
| `gate_threshold` | `0.008` | Loudness (0 to 1) that counts as speech. Raise it in a noisy room; `check_setup.py --mic` shows your levels |
| `verse_pause_s` | `1.5` | Seconds of silence after speech before auto-checking the verse (you can always press **Space** / **Check Verse** immediately) |
| `max_verse_s` | `25.0` | Maximum duration (seconds) of a single verse recording before checking |
| `sim_threshold` | `0.75` | How alike two words must be to count as the same. Lower = more forgiving |
| `verse_sim_threshold` | `0.83` | Whole-verse consonant-skeleton similarity fallback (handles Whisper space splits/merges and single-letter slips) |
| `conf_min` | `0.5` | Minimum confidence used to ignore low-confidence background noise |
| `allow_opening_phrases` | `true` | Accept the isti'adha and basmala before a surah |

**Long verses splitting on a mid-verse breath?** Raise `verse_pause_s` (e.g. `2.0`) or press **Space** when finished.
**Too many false alarms?** Use a Quran fine-tuned model (`model_path`), disable Windows mic audio enhancements, or raise `gate_threshold`.
**Mistakes not caught?** Raise `sim_threshold` (e.g. `0.85`) and `verse_sim_threshold` (e.g. `0.92`).

## How it works

```
microphone -> AudioCapture (drain queue) -> SpeechGate + 0.5 s pre-roll -> Verse utterance buffer
                                                                                  |  (pause >= verse_pause_s or Space)
                                                                     SpeechEngine (Whisper + Silero VAD, local)
                                                                                  |  words + confidence
                                                                   TextNormalizer + WordAligner (full-verse)
                                                                                  |
                                                                      VerseEvaluator -> Decision (advance / mistake)
                                                                                  |
                                           SessionController (state machine, verse lock)  ->  Qt interface
```

Reference text and settings live in `assets/quran_ref.db` (read-only SQLite, checked against a SHA-256
checksum at every start) and `settings.json`. Package layout: `tilawah/{ui,control,matching,audio,stt,data}`
as in SDS section 3.

## What was tested

**Automated tests (207 tests, all passing: `python -m pytest`):**

- **Reference text:** the Tanzil text for the three surahs was cross-checked verse by verse against a
  second, independent source (all 91 verses agree, word counts included). Known facts are asserted
  (7, 78 and 6 verses; Al-Fatiha 29 words; An-Nas 20 words; the Ar-Rahman refrain 31 times).
  Any change to the database is detected.
- **Mistake detection:** both `VerseEvaluator` (whole-verse evaluation, trailing missing words,
  space-merged words, multi-verse breaths) and `MistakeDetector` (1,594 exhaustive streaming scenarios
  across all three surahs and all 124 words of the Ar-Rahman refrain) are tested.
- **Session behaviour on its worker thread:** verse lock and unlock, manual `Check Verse` trigger,
  queue draining, stop and resume, lost and returned microphone, no microphone, changed reference file,
  missing speech model, a failed recognition pass, and a faulty listener.
- **Interface (offscreen):** both screens, whole-verse bold boxes, multi-word red underline,
  "Checking verse..." banner, **Check Verse (Space)** button, scrolling of long surahs, right-to-left
  layout, error messages, start disabled until the model is ready.
- **Live speech model (offline):** verified with `faster-whisper-base-ar-quran` (CTranslate2 `int8`
  conversion of `tarteel-ai/whisper-base-ar-quran` with `tokenizer.json` bundled locally) on all
  7 verses of Al-Fatiha (~0.9 s/verse on CPU, 29/29 exact words, 0 false alarms, clean mistake lock & retry).

## Limits to know about

- Checks **words**, not tajweed (no madd, makharij or vowel errors). Diacritics are ignored on purpose
  by normalising both sides to a consonant skeleton.
- Standard Whisper (`base`/`small`) was not trained on Quranic recitation and frequently mishears
  verses. A Quran fine-tuned CTranslate2 model (such as `OdyAsh/faster-whisper-base-ar-quran` placed in
  `models/faster-whisper-base-ar-quran` with `tokenizer.json` copied from `models/faster-whisper-base/`)
  gives dramatically better accuracy.
- Microphone bandwidth matters: narrowband Bluetooth Hands-Free (HFP) microphones can strip frequencies
  above 1.5–3.4 kHz and erase Arabic consonants (`س`, `ر`, `ح`). Use a wideband laptop/USB microphone for input.
- Only faster-whisper is built in. The SDS also mentions whisper.cpp; it can be added as one more class
  behind `SpeechEngine`.

## Where the code differs from the SRS and SDS

| Topic | SDS | Code | Why |
| --- | --- | --- | --- |
| Evaluation unit | Continuous 6 s rolling window (word-by-word) | Whole-verse utterance capture (`VerseEvaluator` + auto-pause / **Space** button) | Eliminates rolling-window edge chops and mid-verse stalls; gives Whisper full-verse context and catches skipped trailing words |
| Speech engine | Raw `faster-whisper` call | Single-pass + gentle Silero VAD (`without_timestamps=True`, `vad_filter=True`) | Prevents fine-tuned Quran models (which lack timestamp tokens) from running 2–3 redundant seek passes and hallucinating on trailing silence |
| Controller and GUI | `SessionController(QObject)` | Plain Python class sending events; `ui/bridge.py` turns them into Qt signals | Keeps `control` free of the GUI (SDS 7.4) and makes it testable |
| Normalisation (algorithm 2) | Alef forms become plain alef | Alef and hamza letters are dropped, and dagger alef is removed | Uthmani and plain spelling differ on alef (Ar-Rahman "الرحمٰن" vs "الرحمن", "مٰلك" vs "مالك"); both reach the same skeleton |
| Opening phrases | Not in the SRS | isti'adha and basmala are accepted before a surah | Reciters say them; otherwise they would lock the session at verse 1 |
| Alignment ties | "Ties prefer match" | Exact matches earn a bonus, gaps are placed as late as possible | Needed to read skipped and repeated words unambiguously |
| Back button | Separate from Stop | Same effect as Stop | Both return to the selection screen (SDS 5.2) |
| Demo mode | Not in the SDS | `--demo`, `tools/simulate_session.py` | For demonstrations and testing without a microphone |

## Folder guide

```
main.py                 start the application
tilawah/                the application (ui, control, matching, audio, stt, data)
assets/                 quran_ref.db (reference text), error.wav
data_source/            Tanzil subset and the cross-check text used to build the database
tools/                  build_reference_db, download_model, check_setup, simulate_session, make_error_sound, screenshots
tests/                  207 automated tests
docs/screens/           screenshots (made with tools/screenshots.py)
NOTICE.txt              Quran text licence and software notices
```

Rebuild the database after changing the text or the normaliser: `python tools/build_reference_db.py`
(it refuses to build if the two text sources disagree).
