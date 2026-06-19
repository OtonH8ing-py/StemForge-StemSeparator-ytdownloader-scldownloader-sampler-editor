# -*- mode: python ; coding: utf-8 -*-

import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

datas = [
    ("assets", "assets"),
    ("bin", "bin"),
    ("AUTHOR.txt", "."),
    ("README.md", "."),
    ("LICENSE", "."),
]

# Forzar inclusión de Tcl/Tk para tkinter/customtkinter
python_tcl_dir = Path(sys.base_prefix) / "tcl"

tcl_dirs = list(python_tcl_dir.glob("tcl*"))
tk_dirs = list(python_tcl_dir.glob("tk*"))

if tcl_dirs:
    datas.append((str(tcl_dirs[0]), "_tcl_data"))

if tk_dirs:
    datas.append((str(tk_dirs[0]), "_tk_data"))

datas += collect_data_files("customtkinter")

# CustomTkinter necesita meter sus assets internos.
datas += collect_data_files("customtkinter")

hiddenimports = []
hiddenimports += collect_submodules("yt_dlp")
hiddenimports += collect_submodules("pygame")
hiddenimports += collect_submodules("librosa")
hiddenimports += collect_submodules("soundfile")
hiddenimports += collect_submodules("audioread")

a = Analysis(
    ["app.py"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "matplotlib",
        "notebook",
        "IPython",
        "pytest",
        "tkinter.test",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(
    a.pure,
    a.zipped_data,
    cipher=block_cipher,
)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="DescargadorLocal",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="DescargadorLocal",
)