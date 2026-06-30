$ErrorActionPreference = "Stop"

Write-Host "Creando .venv_demucs con Python 3.11..." -ForegroundColor Cyan
py -3.11 -m venv .venv_demucs

Write-Host "Actualizando pip..." -ForegroundColor Cyan
.\.venv_demucs\Scripts\python.exe -m pip install --upgrade pip setuptools wheel

Write-Host "Instalando Torch CPU + Demucs..." -ForegroundColor Cyan
.\.venv_demucs\Scripts\python.exe -m pip install -r requirements-demucs.txt

Write-Host "Comprobando Demucs..." -ForegroundColor Cyan
.\.venv_demucs\Scripts\python.exe -m demucs --help | Out-Null

Write-Host "Demucs instalado correctamente en .venv_demucs" -ForegroundColor Green
