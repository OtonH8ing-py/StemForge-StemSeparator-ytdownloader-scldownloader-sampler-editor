param(
    [string]$PortableName = "FastSamplerDownloaderEditor_Portable"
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

Write-Host "Limpiando builds anteriores..." -ForegroundColor Cyan
Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue

Write-Host "Compilando app portable PyInstaller..." -ForegroundColor Cyan
$PyInstallerPython = Join-Path ".venv" "Scripts\python.exe"
if (-not (Test-Path -LiteralPath $PyInstallerPython)) {
    $PyInstallerPython = "python"
}

& $PyInstallerPython -m PyInstaller `
  --noconfirm `
  --clean `
  --onedir `
  --windowed `
  --name FastSamplerDownloaderEditor `
  --add-data "assets;assets" `
  --add-data "models;models" `
  --add-binary "bin\ffmpeg.exe;bin" `
  --add-binary "bin\ffprobe.exe;bin" `
  --hidden-import customtkinter `
  --hidden-import pygame `
  --hidden-import PIL `
  --hidden-import numpy `
  app.py

$AppDir = Join-Path "dist" "FastSamplerDownloaderEditor"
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

$DemucsCacheSource = Join-Path $env:USERPROFILE ".cache\torch\hub\checkpoints"
if (Test-Path -LiteralPath $DemucsCacheSource) {
    Write-Host "Copiando checkpoints cacheados de Demucs..." -ForegroundColor Cyan
    $DemucsCacheDest = Join-Path $PortableDir "_internal\models\demucs\hub\checkpoints"
    New-Item -ItemType Directory -Force -Path $DemucsCacheDest | Out-Null
    Get-ChildItem -LiteralPath $DemucsCacheSource -File | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination $DemucsCacheDest -Force
    }
}
else {
    Write-Host "Aviso: no hay checkpoints de Demucs en la cache local; puede necesitar internet en el primer uso." -ForegroundColor Yellow
}

$ReadmePath = Join-Path $PortableDir "LEEME_PORTABLE.txt"
@"
FastSamplerDownloaderEditor portable

Ejecutar:
  FastSamplerDownloaderEditor.exe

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
Write-Host (Join-Path $PortableDir "FastSamplerDownloaderEditor.exe")
