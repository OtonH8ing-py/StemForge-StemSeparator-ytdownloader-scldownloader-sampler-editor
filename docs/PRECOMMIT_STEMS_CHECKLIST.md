# Checklist pre-commit: Stems

Versión objetivo: `0.6.14.0-rc1`

## Git

Antes de commitear:

```bash
git status
```

No subir:

- `.venv_demucs/`
- `.venv_mdx/`
- `Stems/`
- `separated/`
- `temp/`
- modelos `.onnx`, `.pth`, `.ckpt`, `.safetensors`
- binarios `ffmpeg.exe` / `ffprobe.exe`
- `__pycache__/` o `*.pyc`

## Demucs

Comprobar:

```powershell
.\.venv_demucs\Scripts\python.exe -m demucs --help
```

La app debe detectar:

- Demucs real.
- Modo 4 stems.
- Modo vocal/instrumental.

## MDXNet

Comprobar:

```powershell
.\.venv_mdx\Scripts\python.exe -c "from audio_separator.separator import Separator; import onnxruntime; print('MDX OK')"
```

La app debe detectar:

- `.venv_mdx`.
- `audio-separator`.
- `onnxruntime` o `onnxruntime-gpu`.
- al menos un modelo en `models/mdx/`.

## Salidas esperadas

Demucs:

```text
Stems/<canción>/Demucs/vocals.wav
Stems/<canción>/Demucs/drums.wav
Stems/<canción>/Demucs/bass.wav
Stems/<canción>/Demucs/other.wav
```

MDXNet:

```text
Stems/<canción>/MDXNet/vocals.wav
Stems/<canción>/MDXNet/instrumental.wav
```

## Autor / contacto

- Desarrollador: `OtonH8ing-py`
- Contacto: `adrianoton99@outlook.es`
- Copyright: `Copyright 2026 OtonH8ing-py. MIT License.`
