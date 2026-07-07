# StemForge Release Stability Checklist

Version: `1.2.0`

Use this checklist before publishing a public build.

## Repository review

```bash
git status
```

Do not commit:

- `.venv/`
- `.venv_demucs/`
- `.venv_mdx/`
- `build/`
- `dist/`
- `installer_output/`
- generated `*.zip`
- generated `*.exe`
- `bin/ffmpeg.exe`
- `bin/ffprobe.exe`
- `Stems/`
- `separated/`
- `temp/`
- `__pycache__/`
- `*.pyc`
- `.onnx`, `.pth`, `.ckpt`, or `.safetensors` models
- local logs

## Automated checks

```powershell
.\.venv\Scripts\python.exe -m compileall -q app.py src
.\.venv\Scripts\python.exe -m ruff check app.py src --select F,E9
```

## Minimum manual test

1. Open the app from `.venv`.
2. Confirm that it starts without errors.
3. Test Spanish and English from the language selector.
4. Download permitted content.
5. Test the player: play, pause, seek, next, and previous.
6. Run music analysis and confirm BPM, key, and Camelot.
7. Open the track editor.
8. Test zoom, fit, cursor-centered zoom, pan, follow playback, and volume.
9. Change editor BPM during playback and confirm audio updates without restarting the editor.
10. Change editor key during playback and confirm pitch updates without changing tempo.
11. Reset BPM/key and confirm the editor returns to the original values.
12. Export an audio cut with BPM/key changes and verify the output file.
13. Check Demucs availability.
14. Check MDXNet availability.
15. Separate with `Demucs htdemucs (4 stems)`.
16. Separate in vocal/instrumental mode.
17. Separate with MDXNet vocal/instrumental mode.
18. Cancel a running separation.
19. Load existing stems from `Demucs/` and `MDXNet/`.
20. Test mixer play, pause, stop, seek, mute, solo, and volume.
21. Test mixer presets.
22. Export a mix.
23. Create the portable folder.
24. Run the portable app from a clean folder.
25. Create the installer.
26. Install on a clean Windows machine.
27. Confirm that no local absolute paths are required.

## Release rule

Before publishing, accept only bug fixes, packaging fixes, documentation updates, and small UX polish. Avoid new features during release freeze.

## Author / contact

- Developer: `OtonH8ing-py`
- Contact: `adrianoton99@outlook.es`
- Copyright: `Copyright 2026 OtonH8ing-py. MIT License.`
