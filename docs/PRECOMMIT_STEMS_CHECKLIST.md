# Pre-commit Checklist: Stems

Target version: `1.2.2`

## Git

Before committing:

```bash
git status
```

Do not commit:

- `.venv_demucs/`
- `.venv_mdx/`
- `Stems/`
- `separated/`
- `temp/`
- `.onnx`, `.pth`, `.ckpt`, or `.safetensors` models
- `ffmpeg.exe` / `ffprobe.exe`
- `__pycache__/` or `*.pyc`

## Demucs

Check:

```powershell
.\.venv_demucs\Scripts\python.exe -m demucs --help
```

The app should detect:

- Real Demucs backend.
- 4-stem mode.
- Vocal/instrumental mode.
- CPU/GPU availability according to the machine.

## MDXNet

Check:

```powershell
.\.venv_mdx\Scripts\python.exe -c "from audio_separator.separator import Separator; import onnxruntime; print('MDX OK')"
```

The app should detect:

- `.venv_mdx`.
- `audio-separator`.
- `onnxruntime` or `onnxruntime-gpu`.
- At least one model in `models/mdx/`.
- CPU/GPU availability according to the machine.

## Expected outputs

Demucs:

```text
Stems/<song>/Demucs/vocals.wav
Stems/<song>/Demucs/drums.wav
Stems/<song>/Demucs/bass.wav
Stems/<song>/Demucs/other.wav
```

MDXNet:

```text
Stems/<song>/MDXNet/vocals.wav
Stems/<song>/MDXNet/instrumental.wav
```

## Quick manual test

1. Select a song in the integrated player.
2. Open Stem Separator.
3. Run Demucs 4-stem separation.
4. Load the resulting stems in the mixer.
5. Send one stem to the editor.
6. Export a short cut.
7. Run MDXNet vocal/instrumental separation if a compatible model is available.

## Author / contact

- Developer: `OtonH8ing-py`
- Contact: `adrianoton99@outlook.es`
- Copyright: `Copyright 2026 OtonH8ing-py. MIT License.`
