$ErrorActionPreference = "Stop"

Write-Host "Creando .venv_mdx con Python 3.11..." -ForegroundColor Cyan
py -3.11 -m venv .venv_mdx

Write-Host "Actualizando pip..." -ForegroundColor Cyan
.\.venv_mdx\Scripts\python.exe -m pip install --upgrade pip setuptools wheel

Write-Host "Instalando audio-separator + onnxruntime CPU..." -ForegroundColor Cyan
.\.venv_mdx\Scripts\python.exe -m pip install audio-separator onnxruntime

Write-Host "Comprobando MDXNet..." -ForegroundColor Cyan
.\.venv_mdx\Scripts\python.exe -c "from audio_separator.separator import Separator; import onnxruntime; print('MDX OK')"

Write-Host "MDXNet instalado correctamente en .venv_mdx" -ForegroundColor Green
Write-Host "Recuerda colocar modelos .onnx en models\mdx\" -ForegroundColor Yellow
