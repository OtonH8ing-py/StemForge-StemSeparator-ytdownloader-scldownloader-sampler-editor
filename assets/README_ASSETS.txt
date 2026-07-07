# StemForge Assets

```text
branding/stemforge_logo_mark.png        -> main app mark
branding/stemforge_logo_mark.ico        -> Windows/installer icon
branding/stemforge_wordmark.png         -> horizontal wordmark used in the header
branding/stemforge_logo_full.png        -> full lockup used in About
branding/stemforge_splash.png           -> generated PyInstaller splash image
branding/stemforge_logo_mark_source.png -> clean source mark
branding/stemforge_wordmark_source.png  -> horizontal wordmark source
logo.png                                -> compatibility alias for the full logo
icons/                                  -> UI icons
screenshots/                            -> README / GitHub preview screenshots
```

Regenerate the splash after version changes:

```powershell
.\.venv\Scripts\python.exe .\scripts\generate_splash.py
```
