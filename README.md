# StemForge

**StemForge** is a local desktop app for downloading permitted media, playing and organizing audio, analyzing BPM/key/Camelot, editing tracks, and separating stems with Demucs or MDXNet.

**Sampler - Downloader - Stem Separator - Audio Editor**

Version: `1.2.2`

## What's new in 1.2.2

- Stem mixer playback is no longer interrupted by editor-only waveform loading.
- Main content now has a safer horizontal scroll path for narrow windows and laptop screens.
- Startup/window sizing has been adjusted for smaller displays without redesigning the app.
- Release documentation and installer metadata updated for the 1.2.2 maintenance build.

## Main features

- Download from YouTube and SoundCloud through `yt-dlp`.
- Convert audio/video formats with FFmpeg/FFprobe.
- Integrated player with a workspace-based library.
- Music analysis with cache: BPM, key, and Camelot.
- Track editor with colored waveform, zoom, navigation, volume, live BPM/key processing, and export.
- Stem separator:
  - **Demucs**: 4 stems or vocal/instrumental.
  - **MDXNet / audio-separator**: vocal/instrumental with compatible MDX models.
- Stem mixer with mute, solo, volume, presets, send-to-editor, and mix export.

## Screenshots

### Full app overview

![StemForge full app overview](assets/screenshots/overview.png)

### Core workflow

| Download and convert | Music analysis |
| --- | --- |
| ![StemForge downloader](assets/screenshots/downloader.png) | ![StemForge music analysis](assets/screenshots/music-analysis.png) |

| Track editor | Stem separator setup |
| --- | --- |
| ![StemForge track editor](assets/screenshots/track-editor.png) | ![StemForge stem separator setup](assets/screenshots/stem-separator-settings.png) |

| Stem mixer | Branding / about |
| --- | --- |
| ![StemForge stem mixer](assets/screenshots/stem-mixer.png) | ![StemForge about and branding](assets/screenshots/about-branding.png) |

<img width="1446" height="411" alt="image" src="https://github.com/user-attachments/assets/ab718a12-3b1e-4635-acee-2fb790a9e36c" />


## Keyboard shortcuts

Shortcuts are ignored while typing in text fields or combo boxes.

| Shortcut | Action |
| --- | --- |
| `Space` / `K` | Play/pause the active audio target: track editor, stem mixer, or integrated player. |
| `J` | Seek 5 seconds backward in the active audio target. |
| `L` | Seek 10 seconds forward in the active audio target. |
| `I` | Set editor IN point. |
| `O` | Set editor OUT point. |
| `+` / `-` | Zoom the editor waveform. |
| `F` | Fit the full waveform in the editor. |
| `Ctrl + Left` / `Ctrl + Right` | Previous / next track in the integrated player. |

## Responsible use

Use StemForge only with your own content, public-domain content, licensed content, or content you are legally allowed to download. The user is responsible for respecting copyright, licenses, and platform terms.

StemForge is not intended to bypass DRM or technical protection measures.

## Three ways to use StemForge

### 1. Run from source

Recommended for developers and advanced users.

Windows:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

FFmpeg must be installed on the system or available in `bin/`.

The base environment only installs the main app, downloads, player, editor, and analysis features. To enable stem separation from source on Windows, create the dedicated environments:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_demucs_windows.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\install_mdx_windows.ps1
```

Environment summary:

```text
.venv         -> main app, downloads, player, editor, and analysis
.venv_demucs  -> Demucs + PyTorch
.venv_mdx     -> MDXNet/audio-separator + ONNX Runtime
```

If `.venv_demucs` does not exist, Demucs will show as unavailable.
If `.venv_mdx` does not exist, MDXNet will show as unavailable.
If no compatible models are placed in `models/mdx/`, MDXNet will not be able to separate audio.

### 2. Build a Windows portable folder

```powershell
powershell -ExecutionPolicy Bypass -File .\build_portable.ps1
```

Expected output:

```text
dist/StemForge_Portable/
```

Move or zip the full folder. Do not take the `.exe` out of the portable folder.

macOS builds must be generated on macOS. See `docs/DISTRIBUTION.md`.

### 3. Download a release build

For end users, the recommended option is to download the Windows installer or ZIP portable from **[GitHub Releases](https://github.com/OtonH8ing-py/StemForge-StemSeparator-audio-downloader-sampler-editor/releases/tag/v1.2.2)**.

Installers, portable builds, and other large build artifacts should be uploaded as GitHub Release assets, not committed as normal repository files.

## FFmpeg

StemForge needs FFmpeg/FFprobe to convert audio/video and prepare files.

For development, you can:

- install FFmpeg on the system and keep `ffmpeg` / `ffprobe` in `PATH`; or
- place the binaries in `bin/`.

For a complete Windows portable/installer build:

```text
bin/ffmpeg.exe
bin/ffprobe.exe
```

FFmpeg binaries are not included in the source repository. They can be included in published builds if the license of the FFmpeg build allows redistribution.

## Demucs

Demucs uses heavy dependencies such as PyTorch, so StemForge keeps it in a dedicated environment:

```text
.venv_demucs/
```

This environment is not committed to the repository. For a Windows portable build it can be copied into the portable folder by the release script.

On Windows, create it with:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_demucs_windows.ps1
```

The script uses `requirements-demucs.txt`.

Demucs mainly produces:

```text
vocals.wav
drums.wav
bass.wav
other.wav
```

It can also be used in vocal/instrumental mode.

## MDXNet

MDXNet uses `audio-separator` in a dedicated environment:

```text
.venv_mdx/
```

Place compatible models in:

```text
models/mdx/
```

Example:

```text
models/mdx/MDX_Vocals.onnx
```

Model files such as `.onnx`, `.pth`, `.ckpt`, and `.safetensors` are not committed because they are large and may have their own licenses.

On Windows, create the MDX environment with:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_mdx_windows.ps1
```

The script uses `requirements-mdx.txt`.

MDXNet produces:

```text
vocals.wav
instrumental.wav
```

## GPU

GPU acceleration is optional.

- Demucs can use CUDA if PyTorch detects it.
- MDXNet can use GPU if `onnxruntime-gpu` exposes `CUDAExecutionProvider`.
- Without a compatible GPU, StemForge works on CPU, but separation will be slower.

## Documentation

- `docs/DISTRIBUTION.md`
- `docs/MDX_FOUNDATION.md`
- `docs/PRECOMMIT_STEMS_CHECKLIST.md`
- `docs/RELEASE_STABILITY_CHECKLIST.md`
- `bin/README_FFMPEG.txt`
- `models/mdx/README_MDX_MODELS.txt`
- `requirements-demucs.txt`
- `requirements-mdx.txt`

## Author / contact

- Developer: `OtonH8ing-py`
- Contact: `adrianoton99@outlook.es`
- Copyright: `Copyright 2026 OtonH8ing-py. MIT License.`

## License

This project is released under the MIT License. See `LICENSE`.

## Full installer / portable build for end users

To make sure end users do not need to install Python, FFmpeg, Demucs, or MDXNet manually, the developer should generate a complete portable folder and then package it with Inno Setup.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\prepare_full_windows_release.ps1
```

The installer must be created from:

```text
dist/StemForge_Portable/
```

The final `.exe` installer should be uploaded as a GitHub Release asset, not committed as a normal repository file.


For the live BPM/key preview in the editor, the bundled FFmpeg build must include the `rubberband` and `azmq` filters.

### v1.2.2 responsive/performance maintenance

This release keeps the v1.2 editor workflow and improves desktop usability on narrower displays. It also prevents editor-only waveform loading from stopping the stem mixer audio channel.
