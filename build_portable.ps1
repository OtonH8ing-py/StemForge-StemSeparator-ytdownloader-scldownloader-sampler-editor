Write-Host "Limpiando builds anteriores..." -ForegroundColor Cyan

if (Test-Path ".\build") {
    Remove-Item ".\build" -Recurse -Force
}

if (Test-Path ".\dist") {
    Remove-Item ".\dist" -Recurse -Force
}

Write-Host "Compilando DescargadorLocal..." -ForegroundColor Cyan

pyinstaller .\DescargadorLocal.spec --clean --noconfirm

Write-Host ""
Write-Host "Build terminado." -ForegroundColor Green
Write-Host "Ejecutable generado en:" -ForegroundColor Yellow
Write-Host ".\dist\DescargadorLocal\DescargadorLocal.exe"