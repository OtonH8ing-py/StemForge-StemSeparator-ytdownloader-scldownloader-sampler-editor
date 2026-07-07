StemForge Windows Installer
===========================

Version: 1.2.1

Goal
----

Build a complete Windows installer containing:

- StemForge.exe
- FFmpeg/FFprobe
- assets and icons
- MDX models included in models/mdx
- .venv_demucs with Demucs + PyTorch
- .venv_mdx with audio-separator + ONNX Runtime
- portable Python 3.11 runtime
- cached Demucs checkpoints

The end user should not need to install Python, FFmpeg, PyTorch, Demucs, or MDXNet manually.

Important GPU note
------------------

The installer includes whatever is present in the prepared dedicated environments. The default helper scripts create CPU-compatible environments. GPU acceleration can be included only if the release machine prepares `.venv_demucs` with CUDA-enabled PyTorch and `.venv_mdx` with a compatible ONNX Runtime GPU setup before building.

The installer does not install NVIDIA drivers. On another PC, GPU acceleration will work only if that machine has a compatible NVIDIA GPU and recent NVIDIA drivers. Otherwise StemForge can still run on CPU.

Before compiling
----------------

Check that these files/folders exist:

  bin/ffmpeg.exe
  bin/ffprobe.exe
  models/mdx/*.onnx
  .venv/Scripts/python.exe
  .venv_demucs/Scripts/python.exe
  .venv_mdx/Scripts/python.exe

At least one Demucs checkpoint should also exist in:

  %USERPROFILE%\.cache\torch\hub\checkpoints

If no checkpoint exists, run one Demucs separation in your development environment before creating the installer.

Full release build
------------------

From the project root:

  powershell -ExecutionPolicy Bypass -File .\scripts\prepare_full_windows_release.ps1

That script:

1. validates FFmpeg;
2. prepares/validates .venv;
3. prepares/validates .venv_demucs;
4. prepares/validates .venv_mdx;
5. checks Demucs/PyTorch and MDXNet/audio-separator availability;
6. checks MDX models;
7. builds the portable app with PyInstaller;
8. copies the heavy venvs, portable Python runtime, and checkpoints.

Expected output:

  dist\StemForge_Portable

Compile the installer
---------------------

Install Inno Setup 6 and open:

  installer\StemForge.iss

Press Compile.

Output:

  installer_output\StemForge_Setup_v1.2.1.exe

Installation path
-----------------

The installer installs per user in:

  %LOCALAPPDATA%\Programs\StemForge

It does not use Program Files to avoid permission issues with portable Python environments.

During installation, Inno rewrites:

  .venv_demucs\pyvenv.cfg
  .venv_mdx\pyvenv.cfg

so they point to the installed portable Python 3.11 runtime.

Required pre-release test
-------------------------

Install StemForge_Setup_v1.2.1.exe on a clean Windows machine and verify:

1. open the app;
2. download a song;
3. play it;
4. open the editor;
5. separate with Demucs CPU;
6. separate with Demucs GPU if the build includes CUDA support;
7. separate with MDX CPU;
8. separate with MDX GPU if the build includes ONNX Runtime GPU support;
9. load existing stems;
10. send one stem to the editor;
11. export a mix.

If PyTorch, FFmpeg, stem environments, or models fail, do not publish the installer. If the release is advertised as GPU-enabled, also verify CUDA/ONNX GPU on a compatible NVIDIA machine.
