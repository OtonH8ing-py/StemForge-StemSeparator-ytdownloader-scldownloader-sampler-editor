# Checklist de estabilidad FSDLE

Versión objetivo: `0.6.14.0-rc1`

## Antes de hacer commit

```bash
git status
```

No deben aparecer:

- `.venv/`
- `.venv_demucs/`
- `.venv_mdx/`
- `build/`
- `dist/`
- `installer_output/`
- `*.zip`
- `*.exe`
- `bin/ffmpeg.exe`
- `bin/ffprobe.exe`
- `Stems/`
- `separated/`
- `temp/`
- `__pycache__/`
- `*.pyc`
- modelos `.onnx`, `.pth`, `.ckpt`, `.safetensors`
- logs locales

## Prueba manual mínima

1. Abrir la app desde `.venv`.
2. Confirmar que arranca sin errores.
3. Descargar una canción permitida.
4. Reproductor: play/pause/seek/siguiente/anterior.
5. Análisis: BPM/tonalidad/Camelot sin congelar UI.
6. Editor: cargar pista, zoom `+/-/Fit`, Ctrl+rueda, Shift+rueda, pan, follow.
7. Editor: exportar recorte.
8. Stems: comprobar Demucs.
9. Stems: comprobar MDXNet.
10. Separar en modo `Demucs Voz + Instrumental`.
11. Separar en modo `Demucs htdemucs (4 stems)`.
12. Separar en modo `MDXNet Voz + Instrumental`.
13. Cancelar una separación en progreso.
14. Cargar stems existentes en `Demucs/` y `MDXNet/`.
15. Mixer: play/pause/stop/seek, mute/solo/volumen.
16. Mixer: presets Full mix, Instrumental, Acapella, Drums + Bass.
17. Exportar mezcla WAV/MP3.
18. Compilar portable.
19. Ejecutar portable desde carpeta limpia.
20. Revisar que no haya rutas locales hardcodeadas.

## Estado de release

- No añadir herramientas nuevas antes de la primera release pública.
- Solo bugs, limpieza, UX, README, empaquetado, nombre/logo/iconos.
- Publicar instaladores y portables en GitHub Releases.

## Autor / contacto

- Desarrollador: `OtonH8ing-py`
- Contacto: `adrianoton99@outlook.es`
- Copyright: `Copyright 2026 OtonH8ing-py. MIT License.`
