# Distribución de StemForge

Versión: `1.0.0`

## Formas de distribución

1. Código fuente para desarrolladores.
2. Portable Windows completo.
3. Instalador Windows desde GitHub Releases.

Los binarios grandes se publican como assets de GitHub Releases, no como archivos normales del repositorio.

## Código fuente

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Para stems:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_demucs_windows.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\install_mdx_windows.ps1
```

## Portable Windows completo

Antes de generar el portable, coloca:

```text
bin/ffmpeg.exe
bin/ffprobe.exe
```

Y, si quieres MDXNet listo:

```text
models/mdx/*.onnx
```

Luego ejecuta:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\prepare_full_windows_release.ps1
```

Salida esperada:

```text
dist/StemForge_Portable/
```

## Instalador Windows

1. Instala Inno Setup 6.
2. Genera `dist/StemForge_Portable/`.
3. Abre `installer/StemForge.iss`.
4. Pulsa Compile.

Salida:

```text
installer_output/StemForge_Setup_v1.0.0.exe
```

El usuario final no debería tener que instalar Python ni FFmpeg aparte si el build se ha generado completo.

## No comitear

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
