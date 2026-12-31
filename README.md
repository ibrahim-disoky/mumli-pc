# Mumli PC — offline Arabic speech-to-text for Windows

Turn audio and video files into Arabic text on your own machine. Drop files or a
folder into the window, get a `.txt` and a right-to-left `.docx` back. Everything
runs locally on the CPU: **no account, no upload, no internet after the first setup.**

Built on [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (an open-source
implementation of OpenAI Whisper running on the CPU). No GPU needed.

> مستوحى من مشروع [مُملي (yshalsager/mumli)](https://github.com/yshalsager/mumli)،
> تطبيق الأندرويد لتفريغ الصوت. هذا البرنامج نسخة سطح مكتب مستقلة لمحرّك Whisper المفتوح المصدر.
> الشرح بالعربية في [README-ar.md](README-ar.md).

## Requirements

- Windows 10 or later (64-bit), Python 3.10+ — the setup script installs the rest.
- About 2 GB of RAM for the recommended model, 3 GB free disk for the model files.
- Internet only for the one-time setup (Python packages + model download).

## Setup and run

```
1. Install Python 3.10+ from python.org, ticking "Add python.exe to PATH".
2. Double-click install.bat        (once: creates .venv, installs packages, downloads the model)
3. Double-click run.bat            (daily use; drag files onto it, or drop them in the window)
```

The local browser version (useful if the Tk window shows Arabic in the wrong order):

```
run-web.bat      # serves the same engine on http://127.0.0.1, nothing leaves the machine
```

Command line:

```
.venv\Scripts\python.exe app.py --cli "recording.mp3" --model turbo --lang ar --out results
```

Options: `--timestamps`, `--split 15` (minutes per output file), `--prompt "expected names"`,
`--no-docx`, `--no-txt`.

## Models

| Choice | Download | RAM | Note |
|---|---|---|---|
| Accurate (recommended) — large-v3-turbo, int8 | ~0.8 GB | ~2 GB | best Arabic |
| Balanced — medium | ~1.5 GB | ~2.5 GB | middle ground |
| Fast — small | ~0.5 GB | ~1.2 GB | quicker, noticeably more Arabic errors |

Models are downloaded once into `models/` next to the program and then run offline.
To pre-download another model: `.venv\Scripts\python.exe download_model.py --model small`.

## Measured speed

On a deliberately weak test machine (2 CPU cores, no GPU, accurate model):
**2.2× faster than real time** (a 68-second recording transcribed in 31 seconds);
the fast model reached 3.1×. A 4–8 core machine is considerably quicker: roughly
25–45 minutes of transcription per hour of audio with the accurate model.

## Accuracy limits — please read

- **Not guaranteed.** Numbers, foreign names and rare words are misheard. Always review the text.
- **Punctuation is approximate**: the model inserts rough sentence breaks, not proper Arabic punctuation.
- **Long files** are processed sequentially; if you close the program mid-run, the partial result is lost.
- **Memory**: on low-memory machines pick the fast or balanced model.
- **Noisy audio or background music** raises the error rate sharply; a clean, close-mic recording is far better.
- The int8 "accurate" build occasionally emits Latin characters inside an Arabic word
  (`Hyun-`, `عNOUNCER`) and drops a neighbouring word with it; the fp16 build of the same
  model avoids this at the cost of more RAM (see README-ar.md).

## Files

```
app.py             Tk window and command line
app_web.py         local browser UI (127.0.0.1)
transcriber.py     transcription engine and model handling
writer.py          .txt and right-to-left .docx output
download_model.py  pre-download a model
install.bat        one-time setup
run.bat            run the desktop window
run-web.bat        run the browser version
```

## Credits and licence

- Inspired by [مُملي / mumli](https://github.com/yshalsager/mumli) by Youssef Shalsager.
- Speech recognition by [OpenAI Whisper](https://github.com/openai/whisper) (MIT),
  run through [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and
  [CTranslate2](https://github.com/OpenNMT/CTranslate2), with the model weights
  published by their respective authors on Hugging Face.
- This program's own code is released under the **GNU General Public License v3.0** — see [LICENSE](LICENSE).
