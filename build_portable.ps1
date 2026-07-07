param(
    [string]$PortableName = "StemForge_Portable"
)

$ErrorActionPreference = "Stop"

function Copy-Dir($Source, $Destination) {
    if (-not (Test-Path -LiteralPath $Source)) {
        Write-Host "Aviso: no existe $Source" -ForegroundColor Yellow
        return
    }
    if (Test-Path -LiteralPath $Destination) {
        Remove-Item -LiteralPath $Destination -Recurse -Force
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Destination) | Out-Null
    Copy-Item -LiteralPath $Source -Destination $Destination -Recurse -Force
}

function Get-VenvHome($VenvPath) {
    $CfgPath = Join-Path $VenvPath "pyvenv.cfg"
    if (-not (Test-Path -LiteralPath $CfgPath)) {
        return $null
    }
    $HomeLine = Get-Content -LiteralPath $CfgPath | Where-Object { $_ -like "home = *" } | Select-Object -First 1
    if (-not $HomeLine) {
        return $null
    }
    return ($HomeLine -replace "^home = ", "").Trim()
}

function Set-PortableVenvCfg($VenvPath, $RuntimePath) {
    $CfgPath = Join-Path $VenvPath "pyvenv.cfg"
    if (-not (Test-Path -LiteralPath $CfgPath)) {
        return
    }
    $PythonExe = Join-Path $RuntimePath "python.exe"
    @"
home = $RuntimePath
include-system-site-packages = false
version = 3.11.9
executable = $PythonExe
command = $PythonExe -m venv $VenvPath
"@ | Set-Content -LiteralPath $CfgPath -Encoding UTF8
}

function Assert-File($Path, $Message) {
    if (-not (Test-Path -LiteralPath $Path)) {
        throw $Message
    }
}

function Assert-PortableDependency($PythonExe, $Code, $Name) {
    Assert-File $PythonExe "Falta $Name en $PythonExe"
    & $PythonExe -c $Code
    if ($LASTEXITCODE -ne 0) {
        throw "No se pudo validar $Name. Revisa el entorno: $PythonExe"
    }
}

Write-Host "Validando dependencias completas..." -ForegroundColor Cyan
Assert-File "bin\ffmpeg.exe" "Falta bin\ffmpeg.exe. El instalador completo debe incluir FFmpeg."
Assert-File "bin\ffprobe.exe" "Falta bin\ffprobe.exe. El instalador completo debe incluir FFprobe."

Write-Host "Comprobando filtros FFmpeg para editor realtime..." -ForegroundColor Cyan
$FfmpegFilters = (& "bin\ffmpeg.exe" -hide_banner -filters 2>&1) -join "`n"
$HasRubberband = $FfmpegFilters -match "(?m)^\s*\S+\s+rubberband\s+"
$HasAzmq = $FfmpegFilters -match "(?m)^\s*\S+\s+azmq\s+"
if (-not $HasRubberband -or -not $HasAzmq) {
    $MissingFilters = @()
    if (-not $HasRubberband) { $MissingFilters += "rubberband" }
    if (-not $HasAzmq) { $MissingFilters += "azmq" }
    throw "El FFmpeg incluido debe traer filtros para el preview realtime BPM/key del editor. Faltan: $($MissingFilters -join ', ')."
}

Assert-File ".venv_demucs\Scripts\python.exe" "Falta .venv_demucs. Ejecuta scripts\install_demucs_windows.ps1."
Assert-File ".venv_mdx\Scripts\python.exe" "Falta .venv_mdx. Ejecuta scripts\install_mdx_windows.ps1."
Assert-PortableDependency ".venv_demucs\Scripts\python.exe" "import torch, torchaudio, demucs; print('Demucs/PyTorch OK', torch.__version__, 'cuda=', torch.cuda.is_available())" "Demucs/PyTorch"
Assert-PortableDependency ".venv_mdx\Scripts\python.exe" "import audio_separator, onnxruntime as ort; print('MDXNet/audio-separator OK', ort.get_available_providers())" "MDXNet/audio-separator"

$MdxModels = Get-ChildItem -LiteralPath "models\mdx" -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Extension.ToLowerInvariant() -in @(".onnx", ".pth", ".ckpt", ".safetensors") }
if (-not $MdxModels -or $MdxModels.Count -lt 1) {
    throw "Falta al menos un modelo MDX en models\mdx. El instalador completo debe incluir los modelos."
}

Write-Host "Limpiando builds anteriores..." -ForegroundColor Cyan
Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue

Write-Host "Compilando app portable PyInstaller..." -ForegroundColor Cyan
$PyInstallerPython = Join-Path ".venv" "Scripts\python.exe"
if (-not (Test-Path -LiteralPath $PyInstallerPython)) {
    $PyInstallerPython = "python"
}

Write-Host "Generando splash de version..." -ForegroundColor Cyan
& $PyInstallerPython .\scripts\generate_splash.py
if ($LASTEXITCODE -ne 0) {
    throw "No se pudo generar assets\branding\stemforge_splash.png"
}

& $PyInstallerPython -m PyInstaller `
  --noconfirm `
  --clean `
  --onedir `
  --windowed `
  --name StemForge `
  --icon "assets\branding\stemforge_logo_mark.ico" `
  --splash "assets\branding\stemforge_splash.png" `
  --add-data "assets;assets" `
  --add-data "models;models" `
  --add-data "src\i18n\locales;src\i18n\locales" `
  --add-binary "bin\ffmpeg.exe;bin" `
  --add-binary "bin\ffprobe.exe;bin" `
  --collect-data customtkinter `
  --hidden-import customtkinter `
  --hidden-import tkinter.ttk `
  --hidden-import _tkinter `
  --hidden-import tkinter `
  --hidden-import pygame `
  --hidden-import PIL `
  --hidden-import numpy `
  --hidden-import sounddevice `
  --hidden-import zmq `
  --hidden-import zmq.backend.cython `
  app.py

$AppDir = Join-Path "dist" "StemForge"
$PortableDir = Join-Path "dist" $PortableName

Write-Host "Preparando carpeta portable completa..." -ForegroundColor Cyan
if (Test-Path -LiteralPath $PortableDir) {
    Remove-Item -LiteralPath $PortableDir -Recurse -Force
}
Copy-Item -LiteralPath $AppDir -Destination $PortableDir -Recurse -Force

Write-Host "Copiando entornos dedicados pesados..." -ForegroundColor Cyan
Copy-Dir ".venv_demucs" (Join-Path $PortableDir ".venv_demucs")
Copy-Dir ".venv_mdx" (Join-Path $PortableDir ".venv_mdx")

$PythonRuntimeSource = Get-VenvHome ".venv_demucs"
if (-not $PythonRuntimeSource -or -not (Test-Path -LiteralPath $PythonRuntimeSource)) {
    $PythonRuntimeSource = Get-VenvHome ".venv_mdx"
}
if ($PythonRuntimeSource -and (Test-Path -LiteralPath $PythonRuntimeSource)) {
    Write-Host "Copiando runtime Python 3.11 portable..." -ForegroundColor Cyan
    $RuntimeDest = Join-Path $PortableDir "python311_runtime"
    Copy-Dir $PythonRuntimeSource $RuntimeDest
    $RuntimeDestFull = (Resolve-Path -LiteralPath $RuntimeDest).Path
    Set-PortableVenvCfg (Join-Path $PortableDir ".venv_demucs") $RuntimeDestFull
    Set-PortableVenvCfg (Join-Path $PortableDir ".venv_mdx") $RuntimeDestFull
}
else {
    Write-Host "Aviso: no se pudo localizar el runtime Python 3.11 base de los venvs." -ForegroundColor Yellow
}

Write-Host "Validando portable final..." -ForegroundColor Cyan
Assert-PortableDependency (Join-Path $PortableDir ".venv_demucs\Scripts\python.exe") "import torch, torchaudio, demucs; print('Portable Demucs/PyTorch OK', torch.__version__, 'cuda=', torch.cuda.is_available())" "Demucs/PyTorch portable"
Assert-PortableDependency (Join-Path $PortableDir ".venv_mdx\Scripts\python.exe") "import audio_separator, onnxruntime as ort; print('Portable MDXNet/audio-separator OK', ort.get_available_providers())" "MDXNet/audio-separator portable"

$DemucsCacheSource = Join-Path $env:USERPROFILE ".cache\torch\hub\checkpoints"
if (Test-Path -LiteralPath $DemucsCacheSource) {
    Write-Host "Copiando checkpoints cacheados de Demucs..." -ForegroundColor Cyan
    $DemucsCacheDest = Join-Path $PortableDir "_internal\models\demucs\hub\checkpoints"
    New-Item -ItemType Directory -Force -Path $DemucsCacheDest | Out-Null
    $CheckpointFiles = Get-ChildItem -LiteralPath $DemucsCacheSource -File
    if (-not $CheckpointFiles -or $CheckpointFiles.Count -lt 1) {
        throw "La carpeta de checkpoints de Demucs existe, pero esta vacia: $DemucsCacheSource"
    }
    $CheckpointFiles | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination $DemucsCacheDest -Force
    }
}
else {
    throw "No hay checkpoints de Demucs en la cache local ($DemucsCacheSource). Ejecuta Demucs una vez antes de crear el instalador completo."
}

$ReadmePath = Join-Path $PortableDir "LEEME_PORTABLE.txt"
@"
StemForge portable

Ejecutar:
  StemForge.exe

Incluye:
  - FFmpeg/FFprobe en _internal/bin
  - Python 3.11 runtime en python311_runtime
  - Assets/modelos en _internal/
  - Checkpoints cacheados de Demucs en _internal/models/demucs
  - Demucs en .venv_demucs
  - MDXNet/audio-separator en .venv_mdx

Notas:
  - La carpeta completa debe copiarse junta al USB/otro PC.
  - No muevas el .exe fuera de esta carpeta.
  - Demucs y MDXNet pueden pesar mucho y tardar en arrancar.
  - MDXNet en CPU puede ser lento en canciones completas.
"@ | Set-Content -Path $ReadmePath -Encoding UTF8

Write-Host ""
Write-Host "Build portable completo terminado." -ForegroundColor Green
Write-Host "Carpeta:" -ForegroundColor Yellow
Write-Host $PortableDir
Write-Host ""
Write-Host "Ejecutable:" -ForegroundColor Yellow
Write-Host (Join-Path $PortableDir "StemForge.exe")
