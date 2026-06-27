Write-Host "Limpiando builds anteriores..." -ForegroundColor Cyan

Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue

Write-Host "Compilando FastSamplerDownloaderEditor portable..." -ForegroundColor Cyan

pyinstaller `
  --noconfirm `
  --clean `
  --onedir `
  --windowed `
  --name FastSamplerDownloaderEditor `
  --add-data "assets;assets" `
  --add-binary "bin\ffmpeg.exe;bin" `
  --add-binary "bin\ffprobe.exe;bin" `
  --hidden-import customtkinter `
  --hidden-import pygame `
  --hidden-import PIL `
  --hidden-import numpy `
  app.py

Write-Host ""
Write-Host "Build terminado." -ForegroundColor Green
Write-Host "Ejecutable generado en:" -ForegroundColor Yellow
Write-Host ".\dist\FastSamplerDownloaderEditor\FastSamplerDownloaderEditor.exe"
