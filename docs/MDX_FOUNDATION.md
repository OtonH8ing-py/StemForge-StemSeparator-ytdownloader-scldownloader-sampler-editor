# MDXNet

Versión: `0.6.14.0-rc1`

Estado actual:

- Backend `mdx_backend.py` funcional.
- Ejecuta `audio-separator` desde `.venv_mdx`.
- Detecta modelos en `models/mdx/`.
- Usa salida separada en `Stems/<canción>/MDXNet/`.
- Normaliza la salida a:
  - `vocals.wav`
  - `instrumental.wav`
- Detecta CPU/GPU según disponibilidad de `onnxruntime`/`onnxruntime-gpu`.

## Instalación recomendada en Windows

```powershell
py -3.11 -m venv .venv_mdx
.\.venv_mdx\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
.\.venv_mdx\Scripts\python.exe -m pip install audio-separator onnxruntime
```

Para GPU, sustituir `onnxruntime` por una configuración compatible de `onnxruntime-gpu` y CUDA.

## Modelos

Coloca los modelos aquí:

```text
models/mdx/
```

Ejemplo:

```text
models/mdx/MDX_Vocals.onnx
```

No subir al repositorio:

- `*.onnx`
- `*.pth`
- `*.ckpt`
- `*.safetensors`

## Calidad

La calidad depende mucho del modelo y de los parámetros usados:

- `mdx_segment_size`
- `mdx_overlap`
- `mdx_batch_size`
- `mdx_denoise`
- GPU/CPU

La calidad depende de combinar bien modelo, parametros, denoise, overlap, segment size y CPU/GPU.

## Autor / contacto

- Desarrollador: `OtonH8ing-py`
- Contacto: `adrianoton99@outlook.es`
- Copyright: `Copyright 2026 OtonH8ing-py. MIT License.`
