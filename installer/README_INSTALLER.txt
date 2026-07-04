Instalador Windows de StemForge
===============================

Version: 1.0.0

Objetivo
--------

Generar un instalador completo para Windows con:

- StemForge.exe
- FFmpeg/FFprobe
- assets e iconos
- modelos MDX incluidos en models/mdx
- .venv_demucs con Demucs + PyTorch CUDA
- .venv_mdx con audio-separator + onnxruntime-gpu
- runtime Python 3.11 portable
- checkpoints de Demucs cacheados

El usuario final no debe instalar Python, FFmpeg, PyTorch, Demucs ni MDXNet.

Nota importante sobre GPU
-------------------------

El instalador incluye PyTorch CUDA/ONNX Runtime GPU, pero no instala drivers
NVIDIA. En otro PC, la GPU funcionara si ese equipo tiene una GPU NVIDIA
compatible y drivers NVIDIA recientes. Si no, la app podra usar CPU.

Antes de compilar
-----------------

Comprueba que existen:

  bin/ffmpeg.exe
  bin/ffprobe.exe
  models/mdx/*.onnx
  .venv/Scripts/python.exe
  .venv_demucs/Scripts/python.exe
  .venv_mdx/Scripts/python.exe

Tambien debe existir al menos un checkpoint de Demucs en:

  %USERPROFILE%\.cache\torch\hub\checkpoints

Si no existe, ejecuta una separacion Demucs una vez en tu entorno antes de
crear el instalador.

Build completo
--------------

Desde la raiz del proyecto:

  powershell -ExecutionPolicy Bypass -File .\scripts\prepare_full_windows_release.ps1

Ese script:

1. valida FFmpeg;
2. prepara/valida .venv;
3. prepara/valida .venv_demucs;
4. prepara/valida .venv_mdx;
5. comprueba PyTorch CUDA y onnxruntime CUDAExecutionProvider;
6. comprueba modelos MDX;
7. compila el portable con PyInstaller;
8. copia venvs pesados, runtime Python y checkpoints.

Salida esperada:

  dist\StemForge_Portable

Compilar instalador
-------------------

Instala Inno Setup 6 y abre:

  installer\StemForge.iss

Pulsa Compile.

Salida:

  installer_output\StemForge_Setup_v1.0.0.exe

Instalacion
-----------

El instalador instala por usuario en:

  %LOCALAPPDATA%\Programs\StemForge

No usa Program Files para evitar problemas de permisos con los entornos
Python portables.

Durante la instalacion, Inno reescribe:

  .venv_demucs\pyvenv.cfg
  .venv_mdx\pyvenv.cfg

para que apunten al Python 3.11 portable instalado.

Prueba obligatoria antes de publicar
------------------------------------

Instala StemForge_Setup_v1.0.0.exe en un Windows limpio y comprueba:

1. abrir app;
2. descargar una cancion;
3. reproducirla;
4. abrir editor;
5. separar con Demucs CPU;
6. separar con Demucs GPU;
7. separar con MDX CPU;
8. separar con MDX GPU;
9. cargar stems existentes;
10. mandar un stem al editor;
11. exportar mezcla.

Si falla PyTorch, CUDA, FFmpeg o modelos, no publiques el instalador.
