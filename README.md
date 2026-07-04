# StemForge

**StemForge** es una aplicación local de escritorio para descargar contenido permitido, reproducirlo, analizar BPM/tonalidad, editar audio y separar stems con Demucs o MDXNet.

**Sampler - Downloader - Stem & Audio Editor**

Versión: `1.0.0`

## Funciones principales

- Descarga desde YouTube y SoundCloud mediante `yt-dlp`.
- Conversión a formatos de audio/vídeo usando FFmpeg.
- Reproductor integrado con biblioteca de la carpeta de trabajo.
- Análisis musical con caché: BPM, tonalidad y Camelot.
- Editor de pista con waveform coloreada, zoom, navegación y exportación.
- Separador de stems:
  - **Demucs**: 4 stems o vocal/instrumental.
  - **MDXNet / audio-separator**: vocal/instrumental con modelos MDX compatibles.
- Mixer de stems con mute, solo, volumen, presets y exportación de mezcla.

## Atajos de teclado

Los atajos se ignoran mientras escribes en campos de texto o desplegables.

| Atajo | Acción |
| --- | --- |
| `Espacio` / `K` | Play/pausa del audio activo: editor, mixer de stems o reproductor integrado. |
| `J` | Retroceder 5 segundos en el audio activo. |
| `L` | Avanzar 10 segundos en el audio activo. |
| `I` | Marcar inicio del recorte en el editor. |
| `O` | Marcar final del recorte en el editor. |
| `+` / `-` | Zoom del editor. |
| `F` | Ajustar la onda completa en el editor. |
| `Ctrl + ←` / `Ctrl + →` | Pista anterior / siguiente en el reproductor integrado. |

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

La instalacion anterior prepara solo la app principal. Para que tambien funcionen
los separadores de stems desde codigo fuente en Windows, crea los entornos
dedicados:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_demucs_windows.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\install_mdx_windows.ps1
```

Resumen de entornos:

```text
.venv         -> app principal, descargas, reproductor, editor y analisis
.venv_demucs  -> Demucs + PyTorch CPU
.venv_mdx     -> MDXNet/audio-separator + onnxruntime CPU
```

Si no creas `.venv_demucs`, Demucs aparecera como no disponible.
Si no creas `.venv_mdx`, MDXNet aparecera como no disponible.
Si no colocas modelos compatibles en `models/mdx/`, MDXNet no podra separar audio.

### 2. Crear portable

Windows:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_portable.ps1
```

Salida esperada:

```text
dist/StemForge_Portable/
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

En Windows de desarrollo se puede crear con:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_demucs_windows.ps1
```

El script usa `requirements-demucs.txt`.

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
models/mdx/MDX_Vocals.onnx
```

Los modelos `.onnx`, `.pth`, `.ckpt` o `.safetensors` no se suben al repositorio porque pesan mucho y pueden tener licencias propias.

En Windows de desarrollo se puede crear con:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_mdx_windows.ps1
```

El script usa `requirements-mdx.txt`.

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
- `requirements-demucs.txt`
- `requirements-mdx.txt`

## Autor / contacto

- Desarrollador: `OtonH8ing-py`
- Contacto: `adrianoton99@outlook.es`
- Copyright: `Copyright 2026 OtonH8ing-py. MIT License.`

## Licencia

Este proyecto se publica bajo licencia MIT. Consulta `LICENSE`.

## Instalador/portable completo para usuarios finales

Para que el usuario final no tenga que instalar Python, FFmpeg, Demucs ni MDXNet manualmente, el desarrollador debe generar un portable completo y después empaquetarlo con Inno Setup.

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\prepare_full_windows_release.ps1
```

El instalador debe crearse desde:

```text
dist/StemForge_Portable/
```

El `.exe` final se publica como asset en GitHub Releases, no como archivo normal del repositorio.
