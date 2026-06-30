# Guía de distribución

Esta guía define cómo preparar releases públicas de FastSamplerDownloaderEditor en GitHub.

Versión candidata: `0.6.14.0-rc1`

## Política del repositorio

Subir al repositorio:

- Código fuente.
- Scripts de build.
- Documentación.
- Archivos ligeros de configuración.
- README de carpetas como `bin/` y `models/mdx/`.

No subir al repositorio:

- `.venv/`, `.venv_demucs/`, `.venv_mdx/`.
- `dist/`, `build/`, `installer_output/`.
- ZIPs portables.
- Instaladores `.exe`, `.msi`, `.dmg`.
- Binarios pesados como `ffmpeg.exe` y `ffprobe.exe`.
- Modelos pesados `.onnx`, `.pth`, `.ckpt`, `.safetensors`.
- Canciones, stems, previews, logs o cachés.

Los binarios finales deben publicarse en **GitHub Releases**, no como archivos normales del repositorio.

## Camino 1: ejecutar desde código fuente

### Windows

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

### macOS/Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

FFmpeg debe estar instalado en el sistema o disponible en `bin/`.

La app usa tres entornos cuando se trabaja desde codigo fuente:

```text
.venv         -> app principal
.venv_demucs  -> Demucs + PyTorch
.venv_mdx     -> MDXNet/audio-separator
```

`requirements.txt` solo instala la app principal. Para una instalacion completa
en Windows de desarrollo:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

powershell -ExecutionPolicy Bypass -File .\scripts\install_demucs_windows.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\install_mdx_windows.ps1
```

Los scripts dedicados usan:

```text
requirements-demucs.txt
requirements-mdx.txt
```

## Camino 2: crear portable

### Windows

Requisitos:

- Windows 10/11.
- Entorno principal `.venv` funcional.
- FFmpeg/FFprobe en `bin/` si se quiere un portable completo.
- `.venv_demucs` preparado si se quiere incluir Demucs.
- `.venv_mdx` preparado si se quiere incluir MDXNet.

Comando:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_portable.ps1
```

Salida:

```text
dist/FastSamplerDownloaderEditor_Portable/
```

Para entregar:

1. Comprime esa carpeta completa en ZIP.
2. Sube el ZIP a GitHub Releases.
3. Indica al usuario que ejecute `FastSamplerDownloaderEditor.exe` dentro de la carpeta.

### macOS

Los builds macOS deben generarse desde macOS. No sirven los `.venv_*` creados en Windows.

Build `.app` base con PyInstaller:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pyinstaller --noconfirm --clean --windowed --onedir \
  --name FastSamplerDownloaderEditor \
  --add-data "assets:assets" \
  --add-data "models:models" \
  app.py
```

Notas macOS:

- Crear `.venv_demucs` y `.venv_mdx` en macOS si se quieren backends pesados.
- Instalar FFmpeg con Homebrew o incluir un binario compatible.
- Para una distribución pública seria, revisar firma/notarización de Apple.

## Camino 3: instalador desde GitHub Releases

### Windows

Requisitos:

- Inno Setup 6.
- Build generado previamente.

Pasos:

```powershell
powershell -ExecutionPolicy Bypass -File .\build_portable.ps1
```

Después:

1. Abre `installer/DescargadorLocal.iss` con Inno Setup 6.
2. Pulsa `Compile`.
3. Publica el `.exe` generado en `installer_output/` dentro de GitHub Releases.

### macOS

El instalador `.dmg` debe prepararse en macOS. Se recomienda publicarlo como release separada cuando se haya probado en Mac real.

## FFmpeg

FFmpeg/FFprobe son necesarios para conversión y preparación de audio.

- En código fuente: pueden estar en PATH o en `bin/`.
- En portable/instalador: deberían incluirse en el build final para evitar configuración manual.
- No se suben al repo fuente como binarios normales.

## Demucs

Demucs usa PyTorch y dependencias pesadas, por eso vive en:

```text
.venv_demucs/
```

No se sube al repo. Puede incluirse dentro de un portable/instalador si se quiere una experiencia completa.

## MDXNet

MDXNet usa:

```text
.venv_mdx/
models/mdx/
```

`models/mdx/` debe contener modelos compatibles, por ejemplo `.onnx`.

Los modelos no se suben al repo fuente. Pueden documentarse y, si la licencia lo permite, incluirse en builds publicados en Releases.

## GPU

La GPU es opcional:

- Demucs: requiere PyTorch con CUDA compatible.
- MDXNet: requiere `onnxruntime-gpu` y `CUDAExecutionProvider`.
- CPU siempre debe ser el fallback.

## Checklist antes de publicar una pre-release

```powershell
.\.venv\Scripts\python.exe -m compileall -q app.py src
```

Opcional si tienes Ruff:

```powershell
.\.venv\Scripts\python.exe -m ruff check src app.py --select F,E9
```

Prueba manual mínima:

- Abrir la app desde `.venv`.
- Descargar una canción permitida.
- Reproducirla.
- Analizar BPM/tonalidad.
- Abrir editor y exportar un corte.
- Separar con Demucs.
- Separar con MDXNet.
- Cargar stems existentes.
- Exportar mezcla WAV/MP3.
- Compilar portable.
- Ejecutar portable en una carpeta limpia.

## Autor / contacto

- Desarrollador: `OtonH8ing-py`
- Contacto: `adrianoton99@outlook.es`
- Copyright: `Copyright 2026 OtonH8ing-py. MIT License.`
