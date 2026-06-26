# Checklist manual antes de commit - Stems/Demucs

1. Abrir app con `.venv` principal:
   ```powershell
   .\.venv\Scripts\activate
   python app.py
   ```

2. Reproductor inferior:
   - cargar una canción;
   - play/pause rápido;
   - seek en barra;
   - siguiente/anterior.

3. Editor:
   - abrir editor;
   - cargar la canción actual;
   - play/pause en editor;
   - volver al reproductor.

4. Stems demo:
   - abrir separador;
   - usar demo Voz/Instrumental;
   - confirmar que pinta waveforms demo;
   - play/pause visual del mixer.

5. Demucs:
   - pulsar `Comprobar Demucs`;
   - confirmar que usa `venv_demucs`;
   - ejecutar `Demucs htdemucs (real)` con canción corta;
   - confirmar `WAV reales`;
   - confirmar playheads por pista visibles y sincronizados.

6. Cierre:
   - cerrar app tras tarea completada;
   - revisar que no haya traceback en terminal.
