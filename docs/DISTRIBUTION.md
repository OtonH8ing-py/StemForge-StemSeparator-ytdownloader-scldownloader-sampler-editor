# StemForge Distribution

Version: `1.2.1`

This document describes the recommended public distribution flow for StemForge.

## Distribution channels

1. Source code for developers and advanced users.
2. Complete Windows portable folder.
3. Complete Windows installer published through GitHub Releases.

Large generated binaries should be published as GitHub Release assets, not committed as normal repository files.

## Running from source

The base environment runs the desktop app, downloads, player, editor, and analysis features:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Stem separation uses dedicated environments on Windows:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_demucs_windows.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\install_mdx_windows.ps1
```

## Complete Windows portable build

Before building the portable folder, place FFmpeg binaries here:

```text
bin/ffmpeg.exe
bin/ffprobe.exe
```

For MDXNet support, place compatible models here:

```text
models/mdx/*.onnx
```

Then run:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\prepare_full_windows_release.ps1
```

Expected output:

```text
dist/StemForge_Portable/
```

The complete folder can be zipped and moved to another Windows PC. Do not move `StemForge.exe` out of the folder.

## Windows installer

1. Install Inno Setup 6.
2. Generate `dist/StemForge_Portable/`.
3. Open `installer/StemForge.iss`.
4. Compile the installer.
5. Test the generated setup on a clean Windows machine.

Expected output:

```text
installer_output/StemForge_Setup_v1.2.1.exe
```

The installer should include the portable app, FFmpeg, the dedicated stem environments, and compatible MDX models when those files exist in the portable folder.

## Do not commit

```text
.venv/
.venv_demucs/
.venv_mdx/
bin/ffmpeg.exe
bin/ffprobe.exe
models/mdx/*.onnx
build/
dist/
installer_output/
*.zip
*.exe
*.dmg
*.pkg
__pycache__/
*.pyc
```

Also avoid committing generated stems, temporary files, local caches, or local logs.

## Author / contact

- Developer: `OtonH8ing-py`
- Contact: `adrianoton99@outlook.es`
- Copyright: `Copyright 2026 OtonH8ing-py. MIT License.`


For the live BPM/key preview in the editor, the bundled FFmpeg build must include the `rubberband` and `azmq` filters.

### v1.2.1 packaging hotfix

This release improves portable/installer stability, includes language JSON files in PyInstaller builds, prevents accidental multiple GUI instances and avoids loading GUI resources in analyzer worker processes.
