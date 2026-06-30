# FastSamplerDownloaderEditor

**FastSamplerDownloaderEditor (FSDLE)** es una aplicación local de escritorio para descargar contenido permitido, reproducirlo, analizar BPM/tonalidad, editar audio y separar stems con Demucs o MDXNet.

Versión candidata: `0.6.14.0-rc1`

> El nombre, logo e iconos pueden cambiar antes de la primera release pública estable.

## Funciones principales

- Descarga desde YouTube y SoundCloud mediante `yt-dlp`.
- Conversión a formatos de audio/vídeo usando FFmpeg.
- Reproductor integrado con biblioteca de la carpeta de trabajo.
- Análisis musical con caché: BPM, tonalidad y Camelot.
- Editor de pista con waveform coloreada, zoom, navegación y exportación.
- Separador de stems:
  - **Demucs**: 4 stems o vocal/instrumental.
  - **MDXNet / audio-separator**: vocal/instrumental con modelos MDX/UVR-MDX.
- Mixer de stems con mute, solo, volumen, presets y exportación de mezcla.

## Uso responsable

Usa esta herramienta solo con contenido propio, libre, con permiso o disponible legalmente para descarga. El usuario es responsable del uso de la aplicación y de respetar derechos de autor, licencias y condiciones de las plataformas.

La aplicación no está pensada para saltarse DRM ni restricciones técnicas de contenido protegido.

## Tres formas de usar la app

### 1. Ejecutar desde código fuente

Recomendado para desarrolladores o usuarios avanzados.

Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

FFmpeg debe estar instalado en el sistema o disponible en `bin/`.

### 2. Crear portable

Windows:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_portable.ps1
```

Salida esperada:

```text
dist/FastSamplerDownloaderEditor_Portable/
```

Esa carpeta completa puede comprimirse y moverse a otro PC. No saques el `.exe` fuera de la carpeta.

macOS:

Los builds de macOS deben generarse en macOS. Consulta `docs/DISTRIBUTION.md`.

### 3. Descargar instalador desde GitHub Releases

Para usuarios finales, la forma más sencilla será descargar el instalador o ZIP portable desde la sección **GitHub Releases** del proyecto.

Los instaladores, portables y builds grandes no deben subirse como archivos normales del repositorio. Van en Releases.

## FFmpeg

La app necesita FFmpeg/FFprobe para convertir audio/vídeo y preparar archivos.

En desarrollo puedes:

- instalar FFmpeg en el sistema y tener `ffmpeg`/`ffprobe` en el PATH;
- o colocar los binarios en `bin/`.

En Windows, para portable/instalador completo:

```text
bin/ffmpeg.exe
bin/ffprobe.exe
```

Los binarios de FFmpeg no se incluyen en el repositorio fuente. Pueden incluirse en builds publicados en GitHub Releases si la licencia del build usado lo permite.

## Demucs

Demucs usa dependencias pesadas como PyTorch. Por eso se instala en un entorno separado:

```text
.venv_demucs/
```

Este entorno no se sube al repositorio. Para portable Windows puede copiarse dentro de la carpeta portable.

Demucs sirve principalmente para:

```text
vocals.wav
drums.wav
bass.wav
other.wav
```

y también puede usarse en modo vocal/instrumental.

## MDXNet

MDXNet usa `audio-separator` en un entorno separado:

```text
.venv_mdx/
```

Los modelos se colocan en:

```text
models/mdx/
```

Ejemplo:

```text
models/mdx/UVR-MDX-NET-Voc_FT.onnx
```

Los modelos `.onnx`, `.pth`, `.ckpt` o `.safetensors` no se suben al repositorio porque pesan mucho y pueden tener licencias propias.

MDXNet genera:

```text
vocals.wav
instrumental.wav
```

## GPU

La GPU es opcional.

- Demucs puede usar CUDA si PyTorch la detecta.
- MDXNet puede usar GPU si `onnxruntime-gpu` expone `CUDAExecutionProvider`.
- Si no hay GPU compatible, todo funciona en CPU, aunque será más lento.

## Documentación

- `docs/DISTRIBUTION.md`
- `docs/MDX_FOUNDATION.md`
- `docs/PRECOMMIT_STEMS_CHECKLIST.md`
- `docs/RELEASE_STABILITY_CHECKLIST.md`
- `bin/README_FFMPEG.txt`
- `models/mdx/README_MDX_MODELS.txt`

## Licencia

Este proyecto se publica bajo licencia MIT. Consulta `LICENSE`.
