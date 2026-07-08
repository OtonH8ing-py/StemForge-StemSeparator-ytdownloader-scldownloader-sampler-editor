# MDXNet Foundation

Version: `1.2.2`

This document summarizes how StemForge integrates MDXNet-compatible vocal/instrumental separation.

## Current status

- Backend: `src/stem_separator/backends/mdx_backend.py`.
- Separation engine: `audio-separator`.
- Dedicated environment: `.venv_mdx`.
- Model folder: `models/mdx/`.
- Output folder: `Stems/<song>/MDXNet/`.
- Normalized output names:
  - `vocals.wav`
  - `instrumental.wav`
- CPU/GPU availability is detected through `onnxruntime` / `onnxruntime-gpu`.

## Recommended Windows setup

```powershell
py -3.11 -m venv .venv_mdx
.\.venv_mdx\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
.\.venv_mdx\Scripts\python.exe -m pip install audio-separator onnxruntime
```

For GPU support, use a compatible `onnxruntime-gpu` and CUDA setup. GPU support depends on the target machine drivers and runtime libraries.

## Models

Place compatible MDX `.onnx` models here:

```text
models/mdx/
```

Example:

```text
models/mdx/MDX_Vocals.onnx
```

Do not commit:

- `*.onnx`
- `*.pth`
- `*.ckpt`
- `*.safetensors`

Publish models only as release assets when the model license allows redistribution.

## Quality

Separation quality depends on the selected model and processing parameters:

- `mdx_segment_size`
- `mdx_overlap`
- `mdx_batch_size`
- `mdx_denoise`
- CPU/GPU execution

The best results come from matching the model, denoise, overlap, segment size, and CPU/GPU configuration to the source audio.

StemForge keeps the MDX backend isolated so the main app remains stable even if the optional MDX environment is missing or misconfigured.

## Author / contact

- Developer: `OtonH8ing-py`
- Contact: `adrianoton99@outlook.es`
- Copyright: `Copyright 2026 OtonH8ing-py. MIT License.`
