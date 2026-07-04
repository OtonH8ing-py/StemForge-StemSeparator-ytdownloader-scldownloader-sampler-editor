$ErrorActionPreference = "Stop"

Write-Host "Preparando release completa de StemForge para Windows..." -ForegroundColor Cyan

function Assert-File($Path, $Message) {
    if (-not (Test-Path -LiteralPath $Path)) {
        throw $Message
    }
}

function Assert-Command($Command, $Message) {
    if (-not (Get-Command $Command -ErrorAction SilentlyContinue)) {
        throw $Message
    }
}

Assert-Command "py" "No se encontro Python Launcher. Instala Python 3.11 y marca 'py launcher'."
Assert-File "bin\ffmpeg.exe" "Falta bin\ffmpeg.exe. Coloca FFmpeg en bin\ antes de generar el instalador."
Assert-File "bin\ffprobe.exe" "Falta bin\ffprobe.exe. Coloca FFprobe en bin\ antes de generar el instalador."

if (-not (Test-Path -LiteralPath ".venv\Scripts\python.exe")) {
    Write-Host "Creando .venv principal..." -ForegroundColor Cyan
    py -3.11 -m venv .venv
}

Write-Host "Instalando dependencias base..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

if (-not (Test-Path -LiteralPath ".venv_demucs\Scripts\python.exe")) {
    powershell -ExecutionPolicy Bypass -File .\scripts\install_demucs_windows.ps1
}
else {
    Write-Host ".venv_demucs ya existe." -ForegroundColor Yellow
}

if (-not (Test-Path -LiteralPath ".venv_mdx\Scripts\python.exe")) {
    powershell -ExecutionPolicy Bypass -File .\scripts\install_mdx_windows.ps1
}
else {
    Write-Host ".venv_mdx ya existe." -ForegroundColor Yellow
}

Write-Host "Comprobando entornos de stems..." -ForegroundColor Cyan
.\.venv_demucs\Scripts\python.exe -c "import torch, torchaudio, demucs; print('demucs OK', torch.__version__)"
.\.venv_mdx\Scripts\python.exe -c "import audio_separator, onnxruntime as ort; print('mdx OK', ort.get_available_providers())"

Write-Host "Validando codigo..." -ForegroundColor Cyan
.\.venv\Scripts\python.exe -m compileall -q app.py src

Write-Host "Creando portable completo..." -ForegroundColor Cyan
powershell -ExecutionPolicy Bypass -File .\build_portable.ps1

Write-Host ""
Write-Host "Portable listo en dist\StemForge_Portable." -ForegroundColor Green

$InnoCandidates = @(
    (Get-Command "ISCC.exe" -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -ErrorAction SilentlyContinue),
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -Unique

if ($InnoCandidates.Count -gt 0) {
    $InnoCompiler = $InnoCandidates[0]
    Write-Host "Compilando instalador con Inno Setup..." -ForegroundColor Cyan
    & $InnoCompiler ".\installer\StemForge.iss"
    if ($LASTEXITCODE -ne 0) {
        throw "Inno Setup fallo al compilar installer\StemForge.iss"
    }
    Write-Host "Instalador listo en installer_output\." -ForegroundColor Green
}
else {
    Write-Host "Para crear instalador:" -ForegroundColor Yellow
    Write-Host "1. Instala Inno Setup 6."
    Write-Host "2. Abre installer\StemForge.iss."
    Write-Host "3. Pulsa Compile."
    Write-Host "4. El instalador saldra en installer_output\."
}
