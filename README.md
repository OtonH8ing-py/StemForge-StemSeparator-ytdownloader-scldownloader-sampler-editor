# DescargadorLocal

Aplicación desarrollada por Adrian Oton.

© 2026 Adrian Oton. Todos los derechos reservados.

# DescargadorLocal Portable

Aplicación local de escritorio para descargar contenido permitido desde YouTube o SoundCloud, convertir formatos de audio/vídeo, reproducir el archivo descargado y opcionalmente estimar BPM/tonalidad.

## Uso permitido

Usa esta herramienta solo con contenido propio, libre, con permiso o disponible legalmente para descarga. El usuario es responsable del uso de la aplicación.

## Versión portable

Esta versión está preparada para usar FFmpeg desde una carpeta local:

```text
DescargadorLocal/
├─ app.py
├─ bin/
│  ├─ ffmpeg.exe
│  └─ ffprobe.exe
└─ src/
```

La app busca primero:

```text
bin/ffmpeg.exe
bin/ffprobe.exe
```

Si existen, los usa automáticamente.

Si no existen, intenta usar FFmpeg desde el PATH de Windows.

## Cómo añadir FFmpeg portable

1. Descarga una build de FFmpeg para Windows.
2. Extrae el ZIP.
3. Busca dentro la carpeta `bin`.
4. Copia estos archivos:

```text
ffmpeg.exe
ffprobe.exe
```

5. Pégalos en:

```text
DescargadorLocal/bin/
```

Debe quedar así:

```text
DescargadorLocal/bin/ffmpeg.exe
DescargadorLocal/bin/ffprobe.exe
```

## Instalación para desarrollo

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
# DescargadorLocal

Aplicación desarrollada por Adrian Oton.

© 2026 Adrian Oton. Todos los derechos reservados.
## Crear app portable con PyInstaller

Recomendado:

```powershell
pyinstaller --onedir --windowed --name "DescargadorLocal" --add-data "bin;bin" app.py
```

Con icono:

```powershell
pyinstaller --onedir --windowed --name "DescargadorLocal" --icon assets/icon.ico --add-data "bin;bin" app.py
```

El resultado quedará en:

```text
dist/DescargadorLocal/
```

Esa carpeta completa es la que puedes comprimir en ZIP y compartir.

## Estructura profesional

```text
DescargadorLocal/
├─ app.py
├─ requirements.txt
├─ README.md
├─ LICENSE
├─ src/
│  ├─ __init__.py
│  ├─ main_window.py
│  ├─ downloader.py
│  ├─ player.py
│  ├─ analyzer.py
│  ├─ config.py
│  ├─ utils.py
│  └─ errors.py
├─ assets/
├─ bin/
│  └─ README_FFMPEG.txt
├─ build/
├─ dist/
└─ installer/
```


## Cambios visuales de esta versión

- Tema visual centralizado en `src/theme.py`.
- Log desplegable en `src/components/collapsible_log.py`.
- Panel "Acerca de / Logo" desplegable en `src/components/about_panel.py`.
- Barra de progreso personalizada en `src/components/modern_progress.py`.
- Soporte para iconos PNG en `assets/icons/`.

## Iconos opcionales

Puedes añadir PNGs aquí:

```text
assets/icons/
├─ clipboard.png
├─ folder.png
├─ open_folder.png
├─ download.png
```

Si no existen, la app funciona igual, solo sin iconos.


## Visual v2

Cambios añadidos:

- Cabecera tipo hero.
- Cards separadas para descarga, progreso, análisis, reproductor y registro.
- Mejor distribución visual.
- Botones con iconos de texto/emojis provisionales.
- Los iconos PNG siguen siendo opcionales en `assets/icons/`.
- Reproductor rediseñado con card interna.
- Barra de progreso más profesional con porcentaje.
- Log plegado por defecto.

Recuerda instalar Pillow:

```powershell
pip install pillow
```


## Fix detección canción actual

Esta versión corrige un problema donde el reproductor/análisis podían cargar siempre una canción anterior si la app no detectaba bien el archivo nuevo.

Cambios:

- `src/downloader.py` ahora usa `extract_info(download=True)`.
- Se intenta obtener la ruta real desde `requested_downloads`.
- Se evitan fallbacks peligrosos al "archivo más reciente" antiguo.
- Si no se puede detectar el archivo actual con seguridad, no carga una canción vieja.


## Visual v3 + fix reproductor

Cambios importantes:

- Fix del reproductor: cada canción usa un WAV temporal único (`preview_<id>.wav`).
- Al iniciar una nueva descarga se para lo que esté sonando.
- Al terminar una nueva descarga, el reproductor se descarga del audio anterior y carga la canción nueva.
- Se evita reutilizar `preview_player.wav`, que podía quedarse bloqueado/cacheado por pygame en Windows.
- Nueva paleta visual más suave: navy/slate + teal.
- Iconos PNG provisionales generados en `assets/icons/`.


## Visual v4 - biblioteca del reproductor

Cambios importantes:

- Se corrige el tooltip del reproductor: ahora se dibuja dentro del canvas y no se tapa.
- Todas las descargas van a la carpeta seleccionada por el usuario, sin subcarpetas YouTube/SoundCloud.
- El reproductor muestra una biblioteca desplegable con las canciones de esa carpeta.
- Botones de canción anterior/siguiente.
- La canción actual aparece marcada con `▶` en la lista.
- Si descargas una canción mientras suena otra, se para la reproducción y se carga la nueva al terminar.
- El análisis mostrado corresponde siempre a la canción actual del reproductor, no a una descarga anterior.
# DescargadorLocal

Aplicación desarrollada por Adrian Oton.

© 2026 Adrian Oton. Todos los derechos reservados.

## Visual v5 - layout pulido y círculos de carga

Cambios:

- Botones anterior/siguiente movidos junto a Play/Stop.
- Reproductor más limpio: lista arriba, controles abajo.
- Nueva descarga más compacta y ergonómica.
- Botón de pegar portapapeles colocado debajo de URL a la derecha.
- Eliminada la card de progreso separada.
- Progreso de descarga ahora es un círculo grande dentro de Nueva descarga.
- Análisis musical tiene spinner circular pequeño junto al resultado mientras analiza.


## Visual v6 - pulido final de layout

Cambios:
- Nueva distribución de "Nueva descarga":
  - círculo de progreso arriba a la derecha
  - botón Descargar debajo del círculo
  - botón Pegar portapapeles debajo de la URL, alineado a la derecha
- El análisis ya NO es opcional: siempre está activo.
- Las cards principales se pueden desplegar/plegar individualmente.
- El selector de canciones del reproductor ya no usa un desplegable pequeño:
  ahora usa una lista desplegable de ancho completo acorde a la barra.
- El círculo de progreso usa el color accent de la app.
- El reproductor también se puede plegar individualmente.


## Visual v7 - layout más compacto + volumen + autoplay inteligente

Cambios:
- Card de descarga más compacta, siguiendo el mockup del usuario:
  - controles a la izquierda con ancho fijo
  - círculo de progreso y botón Descargar en un panel más centrado
  - menos "aire" vacío hacia la derecha
- Círculo de progreso corregido:
  - ahora dibuja bien el anillo completo al 100%
  - se actualiza visualmente durante la descarga
- Reproductor:
  - añadida barra de volumen
  - si la música está sonando y cambias de canción, la nueva comienza sola
  - si estaba en pausa o parada, al cambiar de canción NO se reproduce sola
  - si descargas una canción mientras suena otra, la nueva se carga y se reproduce automáticamente solo si en ese momento la música seguía en play


## Visual v8 - reproductor fino + lista siempre opcional

- Reproductor rediseñado con un estilo más fino e inspirado en un player moderno.
- El nombre de la canción y el reproductor ahora están siempre visibles.
- Lo único que se muestra/oculta es la lista de canciones.
- Barra de progreso más limpia, tiempos a izquierda/derecha y volumen más discreto.
- Más separación entre el círculo de descarga y el botón Descargar.


## Visual v9 - reproductor compacto y comportamiento estilo Spotify

- Reproductor rediseñado para verse compacto en modo normal y desplegar solo la lista.
- Eliminado el botón Stop.
- El botón Play/Pause es único.
- El botón anterior ahora reinicia la canción si han pasado más de 20 segundos; si no, va a la anterior.
- Ajustado el panel de descarga para que el botón quede mejor integrado con el círculo.


## Visual v10 - ajuste fino del reproductor

- Fondo del panel del reproductor invertido para encajar con el resto de cards.
- Lista de canciones con fondo más oscuro.
- Botones de transporte centrados visualmente.
- Barra de reproducción más contenida y centrada.
- Etiqueta de canción con más espacio para evitar saltos de línea prematuros.


## Visual v11 - reproductor fijo inferior + carpeta persistente

Cambios:
- La app recuerda la última carpeta configurada por el usuario.
- Al iniciar, carga esa carpeta automáticamente en el reproductor.
- El reproductor queda fijo abajo, estilo Spotify/SoundCloud.
- La lista de canciones se despliega hacia arriba.
- El registro se ha movido debajo de "Acerca de la app".
- El reproductor ya no tiene una caja interior duplicada; queda integrado en su propia card.

# DescargadorLocal

Aplicación desarrollada por Adrian Oton.

© 2026 Adrian Oton. Todos los derechos reservados.
## Visual v12 - ajustes finos de reproductor

Cambios:
- El botón Play/Pause mantiene siempre el mismo tamaño.
- El texto de pausa se cambió para evitar que el botón se ensanche.
- El título largo de canción usa efecto marquee tipo Spotify en vez de saltar de línea.
- La barra de volumen ya no está dentro de una caja de otro color.


## Visual v13 - centrado y reproducción automática

- Reproductor inferior mejor centrado.
- Botón de portapapeles ajustado para que no recorte el texto.
- Botón de descarga separado del círculo de progreso.
- Al abrir la app, se carga automáticamente la última canción de la carpeta actual para poder dar Play directamente.
- Al terminar una canción, avanza a la siguiente y sigue reproduciendo.


## Visual v14 - tooltip persistente en la barra

Cambios:
- El tooltip del tiempo en la barra de reproducción se mantiene visible mientras el cursor está encima.
- Si la canción está reproduciéndose, el redibujado de la barra ya no borra el tooltip.
- Al mover el cursor, el tooltip sigue actualizando el segundo correspondiente.


## Visual v15 - tooltip y botón de descarga

Cambios:
- El tooltip del tiempo en la barra se ha subido para que no tape el punto de reproducción.
- El botón de descarga se ha hecho más pequeño para que encaje mejor dentro del panel del círculo.
- Pequeño reajuste de espaciados entre círculo y botón.


## Visual v16 - tooltip estilo Spotify + bloque de descarga pulido

Cambios:
- Tooltip del tiempo con más espacio vertical, estilo Spotify.
- La etiqueta ya no se corta ni se monta con el punto de reproducción.
- Nuevo layout del bloque de descarga:
  - círculo en su panel superior
  - botón Descargar debajo
  - mejor separación y aspecto más limpio


## Visual v17 - seekbar compacta estilo Spotify

Cambios:
- La barra de reproducción vuelve a un formato más compacto.
- Se conserva el tooltip del tiempo visible y sin recortarse.
- El tooltip vuelve a un comportamiento más parecido a Spotify, aunque tape parcialmente el punto.


## Visual v18 - tooltip por debajo de la barra

Cambios:
- La etiqueta del tiempo ahora aparece por debajo de la barra.
- La barra sigue siendo compacta, pero se ha dado un poco más de espacio vertical al canvas.
- Así el tooltip no tapa el punto de reproducción.


## Visual v19 - tooltip superior estilo Spotify

Cambios:
- La etiqueta del tiempo vuelve a mostrarse por encima del punto, estilo Spotify.
- Mantiene un formato compacto sin irse demasiado alto.
- Se ha equilibrado mejor la separación visual entre:
  - borde superior del reproductor
  - botones de control
  - barra de reproducción


## Visual v22 - herramienta Editar pista

Nueva herramienta:
- Se añade una sección desplegable "Editar pista", cerrada por defecto.
- Al abrirla, se pausa el reproductor inferior.
- Carga la canción actual del reproductor.
- Muestra una barra editable con tiradores IN/OUT para seleccionar el recorte.
- Permite reproducir solo la selección.
- Permite marcar inicio/fin desde la posición actual.
- Exporta el recorte como MP3 320 kbps en la misma carpeta.
- Al cerrar la herramienta, el reproductor inferior se restaura.


## Visual v23 - editor visible en la lista de desplegables

Corrección:
- La herramienta "Editar pista" ahora sí está añadida a main_window.py.
- Aparece como sección desplegable cerrada por defecto, debajo de "Análisis musical".
- Mantiene la herramienta de recorte creada en v22.


## Visual v24 - editor con waveform y convivencia con reproductor

Cambios:
- Abrir "Editar pista" ya no pausa ni reinicia el reproductor inferior.
- Si das Play al editor, se pausa el reproductor inferior y su botón vuelve a Play.
- Si das Play al reproductor inferior, se para el editor y su botón vuelve a Play.
- El reproductor inferior recarga su propio preview antes de sonar para evitar conflictos con pygame.
- El editor ahora tiene controles circulares tipo reproductor:
  - retroceder 5 segundos
  - play / pause
  - avanzar 10 segundos
- La barra del editor ahora muestra waveform estilo SoundCloud.
- Se corrige el bug de no poder mover el cabezal mientras el recorte está sonando.
- Se mantienen tiradores IN/OUT, marcador de inicio/fin y exportación del recorte.

# DescargadorLocal

Aplicación desarrollada por Adrian Oton.

© 2026 Adrian Oton. Todos los derechos reservados.
## Visual v25 - corrección del foco de audio editor/reproductor

Correcciones:
- Abrir "Editar pista" ya no para el reproductor inferior.
- Cargar la canción actual en el editor ya no toca el audio del reproductor inferior.
- El editor solo pausa el reproductor inferior cuando das Play al recorte.
- El reproductor inferior solo para el editor cuando das Play al reproductor.
- Se añade control de foco de audio para evitar que pygame quede cargado con el audio equivocado.
- Se corrige el bug de que el botón pareciera reproducir pero no saliera sonido.


## Visual v26 - cambio de audio estable entre editor y reproductor

Corrección importante:
- Cuando el editor empieza a sonar, el reproductor inferior ya no queda en estado "pausado falso".
- El reproductor inferior conserva la posición, pero queda en estado Play listo.
- Al volver a dar Play en el reproductor inferior, recarga su audio correctamente y suena.
- El editor suelta el foco de audio y su botón vuelve a Play cuando el reproductor inferior empieza a sonar.
- Se corrige el bug visual de que ambos botones parecieran estar reproduciendo aunque solo sonara uno.


## Visual v27 - destino de recortes + carpeta de trabajo visible

Cambios:
- En "Editar pista" ahora puedes elegir dónde guardar el recorte antes de exportarlo.
- Si no eliges destino, el recorte se guarda por defecto en la carpeta de trabajo actual.
- Puedes volver a "Usar carpeta trabajo" desde el editor.
- La sección "Nueva descarga" ahora muestra la carpeta de trabajo también cuando está minimizada.
- Desde la cabecera minimizada de "Nueva descarga" puedes elegir la carpeta de trabajo.


## Visual v28 - cabecera de espacio de trabajo centrada

Cambios:
- La cabecera de "Nueva descarga" ahora muestra el selector de carpeta centrado.
- El botón pasa a llamarse "Espacio de trabajo".
- La ruta de la carpeta se muestra al lado del botón, con el desplegable a la derecha como el resto de secciones.


## Visual v29 - formatos de exportación del recorte

Cambios:
- En "Editar pista" ahora puedes elegir el formato de exportación del recorte.
- Formatos disponibles:
  - FLAC sin pérdida
  - WAV sin pérdida
  - MP3 320 kbps
  - M4A AAC 256 kbps
  - OGG Vorbis alta
- Por defecto se usa FLAC sin pérdida para evitar recomprimir con pérdida.
- MP3/M4A/OGG siguen disponibles si se prefiere compatibilidad o menor tamaño.


## Visual v30 - botones de nueva descarga con emoji limpio

Cambios:
- En Nueva descarga se eliminan los iconos PNG superpuestos en los botones.
- Se dejan solo los emojis del texto para un aspecto más limpio.
- Se aumenta el tamaño visual de los botones de Elegir carpeta, Abrir y Pegar portapapeles.
- Se usa tipografía de botón más grande para que el emoji quede mejor alineado y visible.


## Visual v31 - botón de portapapeles solo con emoji

Cambios:
- El botón de portapapeles en Nueva descarga ahora muestra solo el emoji 📋.
- Se ajusta tamaño y fuente para que el emoji no se corte y quede centrado dentro del botón.


## Visual v32 - botón de portapapeles más grande

Cambios:
- Se aumenta el tamaño del botón de portapapeles.
- Se aumenta el tamaño del emoji 📋 para que no se corte por abajo y se vea centrado.
# DescargadorLocal

Aplicación desarrollada por Adrian Oton.

© 2026 Adrian Oton. Todos los derechos reservados.

## v33.1 - Diagnóstico y estabilidad

Primera versión de la rama `performance-v33`.

Cambios:
- Sistema de logs persistente en `AppData/Local/FastSamplerDownloaderEditor/logs/app.log`.
- Registro de arranque: versión, entorno PyInstaller, rutas internas y detección de FFmpeg/ffprobe.
- Registro de tiempos del reproductor: conversión previa, duración y carga en pygame.
- Registro del analizador: inicio, tiempo de análisis y errores con traceback.
- Registro del editor de pista: preparación de preview y exportación.
- FFmpeg/ffprobe/subprocesos se lanzan sin ventanas CMD en Windows.
- FFmpeg se ejecuta con `-hide_banner` y `-nostdin` para reducir ruido y bloqueos.


## v33.2 - Reproductor y editor más fluidos

Cambios principales:
- El reproductor ya no convierte siempre la canción desde cero: ahora usa caché de previews WAV en AppData.
- Cambio de canción con debounce: si pulsas siguiente varias veces rápido, se evita arrancar cargas intermedias.
- La preparación del reproductor pasa a segundo plano para que la interfaz no se quede congelada.
- La duración del preview WAV se calcula con `wave`, mucho más rápido que `librosa.get_duration`.
- El editor también reutiliza la misma caché de preview WAV.
- El editor prepara el audio y el waveform en segundo plano.
- Caché de waveform para que abrir una canción ya usada sea mucho más rápido.
- Caché de análisis musical BPM/tonalidad/Camelot.
- Timeout visual del análisis: si tarda demasiado, el reproductor sigue y la UI no queda esperando.
- Botones play/pause del reproductor y editor más estables visualmente, sin cambiar width/height en cada estado.


## v33.3 - Exportación y parpadeo visual

Cambios:
- Corregido bloqueo al exportar recortes en el editor.
- Restaurada llamada interna a `run_subprocess_hidden` para exportar con FFmpeg sin CMD.
- Corregido bug de callback que podía dejar el botón en "Exportando..." si había una excepción.
- Añadido log detallado del resultado de exportación.
- Reducido el parpadeo al cambiar canción:
  - la lista ya no se destruye/recrea en cada cambio de pista;
  - solo se actualiza el resaltado de la canción actual.
- Mejor sensación visual al usar siguiente/anterior o seleccionar canciones desde la lista.


## v33.4 - Analizador seguro y control de carga

Cambios:
- El análisis musical se ejecuta en un proceso separado con timeout real de 18 segundos.
- Si `librosa/scipy` se queda colgado en un portátil, se mata el proceso de análisis y la app sigue viva.
- El análisis automático tiene debounce de 1.5 segundos para no analizar cada cambio rápido.
- Solo se permite un análisis activo a la vez.
- Si una canción ya tiene análisis en caché, se recupera al instante.
- El editor evita lanzar varias cargas simultáneas si se pulsa varias veces.
- La caché de previews se limita automáticamente a unos 3 GB borrando previews antiguos.


## v33.5 - Análisis manual, editor selector y UI más estable

Cambios:
- Corregido el fallo del analizador en portable/PyInstaller: el worker recibía `--analyze-audio-worker` como si fuera un archivo.
- El análisis musical deja de lanzarse automáticamente al cambiar canción.
- Añadido botón `Analizar` / `Reanalizar` para lanzar BPM, tonalidad y Camelot cuando el usuario quiera.
- Si la canción ya tiene análisis en caché, se muestra al instante.
- Se reduce carga de CPU al cambiar canciones rápido.
- Editor: selector desplegable de pistas en la parte superior.
- Editor: título y textos informativos más centrados.
- Editor: evita cargas duplicadas y conserva la mejora de caché/waveform.
- Botones play/pause usan icono estable de pausa para reducir cambios visuales.


## v33.5.1 - Fix arranque editor

- Corregido `AttributeError: TrackEditor object has no attribute track_selector_var`.
- El selector de pistas del editor ahora se inicializa antes de construir la interfaz.


## v33.6 - Arreglo real del análisis y layout del editor

Cambios:
- El análisis manual ahora analiza el WAV cacheado, no directamente el m4a/webm original.
- Esto evita fallos de `soundfile/audioread` en PyInstaller y hace más robusta la tonalidad.
- El botón Analizar queda junto al texto BPM/Tonalidad/Camelot a la izquierda, no pegado al botón Ocultar.
- Editor: el desplegable de pistas pasa al centro, sustituyendo al título de canción.
- Editor: el desplegable muestra la canción cargada y permite elegir cualquier pista de la biblioteca.
- Editor: se conserva el botón `Usar canción actual` a la derecha.
- Textos informativos del editor más centrados y ordenados.


## v33.7 - Fix análisis manual y desplegable del editor

Cambios:
- El botón Analizar resuelve la canción desde el reproductor y, si hace falta, desde el editor.
- En `python app.py`, el análisis vuelve a ejecutarse directo en un hilo usando el WAV cacheado.
- En portable/instalador, el análisis sigue usando proceso separado con timeout.
- El desplegable del editor recibe ahora la biblioteca real del reproductor.
- Si la biblioteca no está disponible todavía, el editor escanea la carpeta de trabajo como fallback.
- El desplegable del editor se actualiza al cargar pista y debería mostrar todas las canciones de la carpeta.


## v33.8 - Análisis automático con caché

Cambios:
- Quitado el botón visible `Analizar`.
- El análisis vuelve a ser automático al cargar/descargar/cambiar canción.
- Primero busca caché; si existe, muestra BPM/tonalidad/Camelot al instante.
- Si no existe, analiza en segundo plano el WAV cacheado y guarda el resultado.
- Cola segura: si cambias de canción rápido, solo se analiza la última.
- En desarrollo (`python app.py`) el análisis corre directo en un hilo.
- En portable/instalador el análisis corre en proceso separado con timeout.


## v33.9 - Reconstrucción del flujo del analizador

Cambios:
- El analizador vuelve a ser automático y sin botón visible.
- El análisis arranca cuando el reproductor termina de preparar realmente la canción.
- Se elimina el debounce con `after`, que en v33.8 dejaba análisis programados sin llegar a arrancar.
- Flujo profesional:
  1. Reproductor prepara canción.
  2. Se comprueba caché.
  3. Si no hay caché, se analiza en segundo plano.
  4. Se guarda BPM/tonalidad/Camelot en caché.
  5. En futuros cambios de pista se pinta desde caché.
- En desarrollo (`python app.py`) analiza directo en un hilo.
- En portable/instalador analiza en proceso separado con timeout.


## v33.9.1 - Fix arranque análisis

- Corregido `AttributeError: analyze_current_track_manual`.
- El análisis automático de v33.9 se mantiene.
- Se añade método de compatibilidad para el botón interno oculto del panel de análisis.


## v33.9.2 - Fix import del analizador

- Corregido `NameError: name 'os' is not defined` en `main_window.py`.
- Ese error impedía que `prepare_analysis_for_track()` comprobara la ruta del archivo.
- Al romperse esa llamada, el reproductor quedaba en error y el análisis nunca arrancaba.


## v33.10 - Performance polish

Cambios:
- Botones play/pause del reproductor y editor con iconos estables `▶` / `⏸`.
- Se eliminan reconfiguraciones de tamaño durante cambios de estado para evitar saltos/parpadeos.
- Análisis musical optimizado con `analysis_audio`:
  - WAV ligero independiente del preview de reproducción.
  - mono, 22050 Hz, tramo limitado.
  - reduce el coste frente a analizar canciones completas.
- El analizador sigue guardando resultados en caché por canción original.
- Selector del editor optimizado:
  - evita refrescos repetidos si no cambia la biblioteca.
  - reduce spam de logs y tirones visuales.


## v33.11 - Analyzer/player pipeline fix

Cambios:
- El análisis musical en portable ya no lanza otro `.exe` por cada canción.
- Ahora analiza en un hilo interno de la app usando `analysis_audio` ligero.
- Evita el arranque frío repetido de PyInstaller + librosa/scipy/numpy.
- `analysis_audio` ahora valida duración/tamaño antes de usar caché.
- Para recortes cortos, analiza desde 0s en vez de desde 20s.
- Si un WAV de análisis queda vacío/corrupto, se borra y se regenera.
- Mantiene caché de resultados por canción original.
- Mantiene las mejoras visuales de botones y selector de v33.10.


## v34.1 - Iconos reales en reproductor/editor

Cambios:
- Integrado `icon_pack_64_transparent`.
- Copiados iconos blancos y cyan a `assets/icons/`.
- `IconStore` ahora soporta nombres con y sin prefijo `icon_`, y variante cyan.
- Reproductor inferior:
  - Play/Pause ahora usa imagen, no texto Unicode.
  - Previous/Next usan imagen.
  - Volumen y playlist usan imagen.
  - El botón play/pause mantiene tamaño fijo real.
- Editor:
  - Play/Pause usa imagen.
  - Back 5 / Forward 10 usan imagen.
  - Botones secundarios pueden usar iconos: export, folder, use current.


## v34.2 - Fix iconos visibles

Cambios:
- Los controles de reproductor/editor usan iconos cyan para mejorar visibilidad.
- El botón de portapapeles ahora tiene icono real y tamaño mayor.
- Los iconos de cabecera de secciones usan imágenes cyan:
  - Nueva descarga
  - Análisis musical
  - Editar pista
- Botones de carpeta usan imagen en vez de emoji.


## v34.4 - Botones de icono robustos

Cambios:
- Añadido `src/components/icon_button.py`.
- Los botones de transporte del reproductor ya no usan `CTkButton` directo:
  - previous
  - play/pause
  - next
- Los botones de transporte del editor también usan `IconButton`:
  - back 5
  - play/pause
  - forward 10
- El botón de portapapeles también usa `IconButton`.
- `IconButton` usa `CTkFrame + CTkLabel`, que muestra imágenes de forma más estable que CTkButton icon-only.


## v34.5 - Estado visual instantáneo de reproductores

Cambios:
- Iconos centrales Play/Pause ahora usan variante negra sobre botón claro.
- Iconos laterales Previous/Next/Back/Forward se mantienen cyan.
- Actualización visual inmediata antes de operaciones de audio.
- `IconButton` limpia la imagen anterior antes de pintar la nueva para evitar superposición.
- Forzado de `update_idletasks()` tras cambiar icono para reducir delay visual.


## v34.6 - Sincronización real Play/Pause

Cambios:
- Reproductor inferior: el icono cambia justo después de ejecutar play/pause/unpause.
- Corregido bug donde el reproductor inferior quedaba siempre mostrando Play.
- Editor: mismo criterio de sincronización para play/pause.
- Se conserva la funcionalidad de parar el reproductor contrario cuando empieza el otro.
- `IconButton` deja de limpiar en blanco antes de cambiar icono para evitar micro-flicker.


## v34.7 - Fix superposición al cambiar entre reproductor y editor

Cambios:
- Arreglado bug al pulsar Play en el editor mientras sonaba el reproductor inferior.
- `stop_player_for_editor()` ya no usa `play_pause_button.configure(text="▶")`.
- Ahora usa `player.set_play_pause_visual(False)`, el método correcto del botón con imagen.
- `IconButton` queda protegido contra llamadas antiguas `configure(text="...")` para evitar superponer icono + texto.
- Se mantiene la sincronización de v34.6.


## v34.8 - Branding y renombrado

- Renombrado visual de la app a **FastSamplerDownloaderEditor (FSDLE)**.
- Integrados los nuevos logos oficiales en el hero, panel Acerca de y assets de branding.
- Añadidos archivos con nombres claros: `fsdle_logo_mark.png`, `fsdle_wordmark.png`, `fsdle_logo_full.png`.
- Icono de ventana aplicado desde el isotipo principal cuando está disponible.


## v34.9 - Logos PNG transparentes reales

Cambios:
- Sustituidos los logos anteriores por los nuevos PNG con transparencia real.
- `fsdle_logo_mark.png` actualizado.
- `fsdle_wordmark.png` actualizado.
- `fsdle_logo_full.png` regenerado como composición transparente.
- Añadido `fsdle_logo_mark.ico` para uso futuro en build/instalador.
- Ajustadas proporciones de logo en header y panel Acerca de.


## v34.10 - Prioridad de reproductor tras descarga

Cambios:
- Las acciones de UI tras descargar ahora se ejecutan en el hilo principal.
- Eliminado el `messagebox` de descarga completada que bloqueaba el `after()` del reproductor.
- Tras descargar, se prioriza:
  1. refrescar biblioteca,
  2. preparar reproductor,
  3. lanzar análisis automático,
  4. refrescar selector del editor sin cargar waveform.
- Esto evita que el editor genere waveform antes que el reproductor y ralentice la carga.


## v34.11 - Pulido visual final antes de Git

Cambios:
- Añadidos iconos reales cyan en:
  - Acerca de la app
  - Registro
- Ajustada paleta principal de botones/acento hacia el cyan de los logos/iconos.
- Iconos de secciones un poco más visibles.
- Folder/Open/Download usan variante cyan donde aplica.


## v34.12 - Fluidez de reproductor/editor

Cambios:
- El reproductor ya no recarga el WAV si ya tiene el foco de audio.
- El editor ya no recarga el WAV al mover cabezal/saltar mientras ya está reproduciendo.
- Biblioteca: tras descargar se añade la canción nueva sin reconstruir toda la lista.
- Análisis musical más rápido:
  - tramo de análisis reducido;
  - cromagrama STFT en vez de CQT para evitar análisis de 30s en canciones nuevas.
- Se mantiene la caché y el branding visual de v34.11.


## v35.1 - Métricas reales de rendimiento

Cambios:
- Añadido `src/perf_logger.py`.
- Nuevos logs `[PERF]` para medir:
  - descarga;
  - preparación de preview;
  - reproductor preparado;
  - click/play del reproductor;
  - pausa;
  - cambio de pista;
  - carga del editor;
  - play/seek/saltos del editor.
- No cambia la arquitectura de audio todavía: esta versión sirve para medir antes de optimizar más.


## v35.1.1 - Fix Play del editor

Cambios:
- Corregido import faltante de `perf_logger` en `track_editor.py`.
- El botón Play del editor vuelve a funcionar.
- Si vuelve a fallar el play del editor, ahora se registra el error real en `app.log`.
- Se mantienen las métricas `[PERF]` de v35.1.


## v35.2 - Fluidez UI/audio loops

Cambios:
- Eliminados `update_idletasks()` forzados en IconButton y botones play/pause.
- Evitados bucles duplicados de actualización en reproductor y editor al hacer muchos seeks.
- Añadidos `start_player_loop()` y `start_editor_loop()` para cancelar el loop anterior antes de crear uno nuevo.
- Métricas `[PERF]` reales para `player.play_call` y `player.click_to_play_done`.
- Objetivo: reducir los ~0.35s de retardo vistos en play/pause/editor.


## v35.3 - Audio first / visual diferido

Cambios:
- El audio se dispara primero y el cambio visual del icono play/pause se manda al ciclo idle de Tk.
- Evita que un cambio de icono bloquee el click de play/seek.
- Añadidas métricas:
  - `player.visual_scheduled`
  - `editor.visual_scheduled`
- Objetivo: bajar los ~0.69-0.73s de `click_to_play_done` detectados en v35.2.


## v35.3.1 - Fix arranque deferred visual

Cambios:
- Corregido `AttributeError: play_pause_visual_token` al arrancar.
- `set_play_pause_visual()` y `set_editor_play_visual()` inicializan el token de forma segura si se llaman durante el build inicial de la UI.
- Mantiene la optimización audio-first/deferred visual de v35.3.


## v35.4 - Logger asíncrono y botones sincronizados

Cambios:
- El logger `[PERF]` ya no escribe en disco en el hilo de la UI.
- Eliminado log síncrono `[PLAYER] play_from_position` del camino caliente.
- Los botones play/pause vuelven a actualizarse de forma inmediata, pero sin `update_idletasks()`.
- Corregida sensación de botón atrasado de v35.3.
- Añadido filtro anti-doble-disparo en el editor para evitar el bug tipo “ve-ve-ve” al saltar al mismo punto.
- Se mantienen métricas, pero ahora son mucho menos intrusivas.


## v35.6 - Vuelta a iconos + cache visual

Cambios:
- Se revierte la idea de usar glyphs de texto en Play/Pause.
- Reproductor y editor vuelven a usar los iconos PNG/CTkImage originales.
- Se mantiene el logger `[PERF]` asíncrono de v35.4.
- Nueva cache visual:
  - si el botón ya está en pause, no se vuelve a reconfigurar al hacer seek;
  - si ya está en play, no se vuelve a reconfigurar al pausar varias veces;
  - reduce trabajo visual sin romper el diseño.
- Pequeño filtro anti-doble-disparo del editor, sin tocar demasiado el flujo estable.


## v35.7 - Limpieza de rendimiento

Cambios:
- Eliminado `update_idletasks()` forzado en `IconButton`.
- Añadido `ENABLE_PERF_LOGS` en `config.py` para poder apagar métricas en releases finales.
- Reducidos logs `[PERF] visual_cached` repetitivos.
- Mantiene iconos PNG/CTkImage y cache visual de v35.6.
- Objetivo: dejar la base más limpia y menos ruidosa antes de seguir optimizando editor/herramientas futuras.


## v35.8 - Limpieza editor: servicios separados

Cambios:
- Nueva carpeta `src/editor_services/`.
- Extraído cálculo de waveform a `waveform_service.py`.
- Extraída lógica de exportación/formatos/rutas a `export_service.py`.
- Añadido `audio_focus_service.py` para centralizar el foco de audio del editor.
- `TrackEditor` sigue funcionando igual, pero queda menos acoplado a librosa/np/export/pygame.
- Base preparada para futuras herramientas: separador de stems y mezclador de pistas.


## v35.9 - Editor canvas layers

Cambios:
- Añadido `src/editor_services/canvas_layers.py`.
- Separado el dibujo del canvas/waveform/tiradores/cabezal fuera de `TrackEditor`.
- `TrackEditor` mantiene eventos y estado, pero ya no contiene todo el dibujo directamente.
- Añadido pequeño throttling de hover para evitar redibujar la waveform por cada píxel del ratón.
- Mantiene la lógica de audio y exportación de v35.8.


## v35.9.1 - Fix canvas editor

Cambios:
- Corregido error `TrackEditor object has no attribute format_time_for_canvas`.
- `canvas_layers.py` usa ahora `format_time()` directamente.
- Añadida compatibilidad `format_time_for_canvas()` en `TrackEditor`.
- Protegido `draw_editor_bar()` para que un fallo de dibujo no rompa el loop del editor.


## v35.9.2 - Fix: cargar editor no roba audio

Cambios:
- `Usar canción actual` ya no llama a `disable_controls()` durante la carga.
- Cargar una canción en el editor solo prepara preview/waveform; no toca pygame.
- Se limpia cualquier `has_audio_focus` obsoleto del editor sin parar el reproductor inferior.
- Al aplicar la pista cargada en editor, se fuerza `has_audio_focus=False`.
- El editor solo roba audio cuando pulsas Play dentro del editor.


## v35.9.3 - Fix handoff editor ↔ reproductor

Cambios:
- Recuperado `TrackEditor.external_stop()`, que se perdió en la refactorización.
- Cuando el reproductor empieza a sonar, ahora el editor se detiene visual y lógicamente.
- Si el editor estaba reproduciendo sin foco audible, se limpia el estado para que no parezca que sigue sonando.
- `stop_editor_if_player_starts()` ya no oculta el error si falla el handoff.


## v35.10 - Smart audio handoff

Cambios:
- El reproductor ya no llama de forma efectiva al editor en cada seek si el editor está parado.
- `TrackEditor.external_stop()` ahora tiene camino rápido: si el editor ya está parado y sin foco, retorna sin tocar UI/audio.
- Reduce logs y trabajo visual repetido tipo `editor.external_stop` durante seeks del reproductor.
- Mantiene el handoff correcto:
  - editor sonando -> play reproductor: editor se para;
  - reproductor sonando -> play editor: reproductor se para;
  - usar canción actual: no roba audio.


## v35.11 - Editor Load Service

Cambios:
- Añadido `src/editor_services/editor_load_service.py`.
- Separada la carga/caché del editor fuera de `TrackEditor`.
- El servicio del editor ahora centraliza:
  - preview WAV;
  - duración rápida;
  - cache de waveform;
  - generación de waveform cuando falta.
- `TrackEditor` queda más centrado en UI, estado y eventos.
- La carga del editor sigue sin robar audio al reproductor.
- Base más limpia para futuras herramientas: stems y mezclador.


## v35.11.1 - Fix: siguiente/anterior del reproductor con editor activo

Cambios:
- `player.prepare()` ahora hace handoff con el editor antes de cargar otra pista en pygame.
- Esto cubre botones de siguiente/anterior/selección de pista, no solo Play.
- `EditorAudioFocus` ahora recuerda qué preview WAV tiene cargado.
- Si el editor intenta reproducir y pygame tiene cargada una pista del reproductor, recarga su preview WAV antes de hacer `play(start=...)`.
- Evita el error `Position not implemented for music type` provocado por foco de audio obsoleto.


## v35.12 - Tool Manager foundation

Cambios:
- Añadida carpeta `src/tool_manager/`.
- Añadido registro central de herramientas:
  - `ToolDefinition`
  - `ToolRegistry`
  - `build_default_tool_registry()`
- Registradas herramientas:
  - `track_editor`
  - `music_analyzer`
  - `stem_separator` desactivada/reservada
  - `mixer` desactivada/reservada
- Integración mínima en `main_window.py` con log de herramientas registradas.
- No cambia comportamiento visual ni audio; es una base segura para futuras herramientas.


## v35.13 - Audio Session Manager

Cambios:
- Añadida carpeta `src/audio_session/`.
- Añadido `AudioSessionManager` como registro central del foco de audio.
- Integrado con reproductor inferior y editor:
  - `player` reclama sesión al cargar/reproducir;
  - `editor` reclama sesión al reproducir;
  - el editor libera sesión al parar/finalizar;
  - el reproductor libera sesión al preparar nueva carga.
- `EditorAudioFocus` ahora valida también la sesión antes de reutilizar un WAV cargado.
- Objetivo: evitar estados fantasma de pygame antes de integrar herramientas pesadas como stems.


## v35.13.1 - Audio session log cleanup

Cambios:
- Reducido ruido de logs de `AudioSessionManager`.
- Ahora solo registra cambios importantes:
  - cambio real de owner;
  - cambio real de archivo cargado;
  - carga/parada/release importantes.
- Se mantiene `verbose=False` por defecto para uso normal.
- Añadida carpeta futura `src/audio_engine/` como contrato interno para motores de audio.
- No cambia comportamiento visual ni audio.
- Objetivo: dejar la base limpia antes del Task Manager y stems.


## v35.14 - Task Manager base

Cambios:
- Añadida carpeta `src/task_manager/`.
- Añadidos:
  - `TaskStatus`
  - `TaskJob`
  - `TaskResult`
  - `TaskManager`
- Cola básica de tareas en segundo plano con:
  - estado;
  - progreso;
  - cancelación;
  - resultado/error;
  - ejecución con workers.
- Integración mínima en `main_window.py`.
- No cambia todavía el flujo existente de descarga/análisis/editor.
- Objetivo: preparar stems y tareas pesadas sin bloquear UI.


## v35.15 - Cache Manager base

Cambios:
- Añadida carpeta `src/cache_manager/`.
- Añadidos:
  - `CachePaths`
  - `CachePolicy`
  - `CacheStats`
  - `CacheManager`
- Estructura preparada:
  - `previews`
  - `analysis_audio`
  - `waveforms`
  - `stems`
  - `tmp`
- Integración mínima en `main_window.py`.
- El arranque ahora muestra resumen más detallado de caché.
- No borra caché automáticamente todavía.
- Objetivo: preparar stems sin que la caché crezca sin control.


## v35.15.1 - Fix Cache Manager root

Cambios:
- Corregido `get_cache_root_for_manager()` en `app_cache.py`.
- Ahora devuelve `get_cache_dir()` en vez de una constante inexistente.
- Soluciona el `NameError: CACHE_DIR is not defined` al arrancar.


## v35.15.2 - Logger thread-safe

Cambios:
- `app_logger.py` ahora usa `threading.RLock`.
- Cada evento de log se escribe de forma atómica.
- Los mensajes multilínea se escriben línea a línea bajo el mismo lock.
- Se reducen líneas partidas/mezcladas cuando escriben varios hilos a la vez.
- Tracebacks y errores fatales se agrupan mejor.
- No cambia comportamiento de audio, editor, reproductor, descargas ni caché.


## v35.16 - Cache cleanup seguro / política de limpieza

Cambios:
- `CachePolicy` ampliado con:
  - `auto_temp_cleanup_enabled`;
  - `max_cleanup_batch_bytes`;
  - límites por previews, análisis, waveforms y stems.
- `CacheManager` ampliado con:
  - `startup_maintenance()`;
  - `cleanup_temp()`;
  - `plan_cleanup()`;
  - `cleanup_oldest()`;
  - `list_items()`;
  - `needs_cleanup()` por categoría.
- Al arrancar solo se limpian temporales propios de `cache/tmp`.
- No se borran automáticamente previews, analysis_audio, waveforms ni stems.
- Preparado para futuras opciones de limpieza manual desde UI.


## v36.0 - Stem Separator foundation

Cambios:
- Añadida arquitectura `src/stem_separator/`.
- Añadida UI experimental `StemSeparatorPanel`.
- Añadido `StemService`.
- Añadido `StemModelRegistry`.
- Añadido backend `mock` para probar flujo sin modelos pesados.
- Conectado con `TaskManager`.
- Preparadas opciones:
  - Demo Voz / Instrumental;
  - Demo 4 stems;
  - Demucs htdemucs futuro;
  - UVR/MDX futuro.
- La versión v36.0 NO separa audio real todavía.
- Genera un manifest de prueba en `Stems/<canción>/stems_manifest_v36_0.json`.
- Objetivo: validar UI + jobs + salida antes de instalar Demucs/PyTorch/modelos.


## v36.1 - Stem source/output controls

Cambios:
- El separador de stems ya no depende de que el reproductor cambie de pista.
- La canción a separar queda fijada explícitamente en el panel.
- Añadido desplegable de canciones del workspace actual.
- Añadido botón `Usar canción actual`.
- Añadido selector de carpeta de salida.
- Por defecto guarda en `<workspace>/Stems/<canción>/`.
- Si se elige otra carpeta, guarda en `<carpeta elegida>/Stems/<canción>/`.
- Mantiene backend demo/mock.
- No separa audio real todavía.


## v36.1.1 - Stem panel colapsable + workspace autoload

Cambios:
- El separador de stems ahora usa `SectionCard` con botón `Mostrar/Ocultar`, igual que otras herramientas.
- Arranca cerrado por defecto.
- Al mostrarlo, carga automáticamente la lista del workspace.
- Eliminado el botón manual `Actualizar lista`.
- La canción a separar sigue siendo fija y no cambia sola al cambiar pistas en el reproductor.
- Mantiene `Usar canción actual` para fijar la pista que esté sonando/cargada.
- Mantiene selector de carpeta de salida.


## v36.2 - Stem Results Panel

Cambios:
- Añadido `src/components/stem_results_panel.py`.
- Al finalizar una separación demo se muestran los stems generados debajo del panel.
- Añadidas filas tipo mixer:
  - nombre del stem;
  - waveform demo;
  - botón Mute;
  - botón Solo;
  - volumen visual.
- Los controles son visuales todavía; el motor multipista real llegará después.
- Preparado para que Demucs genere WAV reales y se sustituyan las waveforms demo por waveforms reales.


## v36.3 - Stem mixer layout + transport demo

Cambios:
- El mixer de stems adopta layout tipo Moises/Rekordbox:
  - controles de pista a la izquierda;
  - waveform a la derecha;
  - nombre de pista visible: Voz, Instrumental, Batería, Bajo, Otro.
- Añadido timeline superior con playhead común.
- Añadido transporte demo:
  - play/pause;
  - stop;
  - seek visual sincronizado.
- Las pistas audibles se iluminan y las muteadas/no activas se atenúan.
- Mute/Solo/Volumen siguen siendo visuales.
- Todavía no hay audio multipista real.


## v36.4 - stem mixer alignment polish
- timeline superior alineado con el inicio real de las waveforms.
- controles laterales centrados verticalmente respecto a cada pista.
- eliminado el bloque blanco de reproducción; ahora solo hay playhead vertical.
- transporte ajustado para quedar alineado con la zona de pistas.


## v36.5 - Stem waveform layout polish

Cambios:
- Eliminado el fondo/recuadro cyan de las waveforms.
- Recuperado estilo de waveform por líneas verticales sobre fondo oscuro.
- El mute/solo cambia la waveform a gris/cyan sin cambiar a bloque de color.
- Eliminado hueco grande entre timeline y pistas.
- Transporte y timeline en la misma línea.
- Timeline y waveforms quedan visualmente mejor agrupados.


## v36.6 - Stem timeline + controls polish

Cambios:
- La regla superior se alinea exactamente con el inicio de las waveforms.
- Añadidas marcas de tiempo tipo Audacity en la regla.
- Playhead sincronizado entre regla y waveforms.
- Botones de transporte con tamaño fijo para evitar cambios de forma visual.
- Evitado spam de logs al arrastrar volumen.
- Preparado para que la duración sea dinámica cuando entren stems reales.


## v36.7 - Stem transport row realignment
- Transporte y timeline en una sola fila, justo encima de las waveforms.
- Botón play/pause con los iconos del reproductor.
- Stop con icono y tamaño fijo.
- Eliminado el salto visual de la regla arriba separada.


## v36.7.1 - Fix Stem Results duration

Cambios:
- Corregido error al mostrar resultados de stems:
  - `StemResultsPanel object has no attribute duration`.
- `StemResultsPanel` ahora inicializa duración desde el constructor.
- Se mantiene layout v36.7:
  - timeline inline;
  - iconos play/pause;
  - stop fijo;
  - resultados cargando correctamente.


## v36.7.2 - Stem timeline alignment + icon fallback

Cambios:
- La regla/timeline empieza exactamente donde empiezan las waveforms.
- Play/Stop quedan dentro de la columna izquierda del mixer, no desplazando la regla.
- Corregido desalineado del playhead entre regla y pistas.
- Play/Pause intenta usar iconos del pack y conserva fallback visible para evitar botones vacíos.
- Stop igual: icono si carga, fallback visible si no.


## v36.7.3 - Stem mixer compact visual polish

Cambios:
- Mixer más compacto y pegado visualmente.
- Filas de stems con altura fija para evitar huecos grandes.
- Transporte y regla más cerca de las pistas.
- Botones play/pause y stop con iconos visibles estables, evitando botones vacíos.
- Mantiene alineación entre timeline y waveforms.


## v36.7.4 - Stem icons + compact spacing fix

Cambios:
- Play/Pause vuelve a usar PNG reales del pack de iconos del reproductor.
- Stop usa PNG real si está disponible.
- Se guarda referencia de los iconos para evitar botones vacíos en CTk/Tk.
- Eliminada la nota visual bajo la regla para quitar hueco.
- Regla/timeline más pegada a las filas de stems.
- Mantiene tamaño compacto de pistas/waveform de v36.7.3.


## v36.7.5 - Stem mixer iconbutton + compact gap

Cambios:
- Play/Pause y Stop usan `IconButton`, el mismo enfoque robusto que evita iconos invisibles en CTk.
- Transporte con altura fija para quitar huecos invisibles.
- Timeline más pegado a la primera pista.
- Filas de stems algo más compactas manteniendo el tamaño visual de waveforms.


## v36.7.6 - Stem timeline sync fix

Cambios:
- Corregida desincronización visual entre la regla superior y las waveforms.
- La timeline tenía unos píxeles más de ancho que las waveforms.
- Añadido margen derecho equivalente al margen real de las filas de stems.
- Playhead de regla y playhead de pistas ahora recorren exactamente la misma anchura.


## v36.8 - Demucs backend foundation

Cambios:
- Añadido `src/stem_separator/backends/demucs_backend.py`.
- Añadido `DemucsBackend`.
- Añadido `DemucsProbeResult`.
- Detecta:
  - módulo Python `demucs`;
  - ejecutable `demucs`;
  - PyTorch;
  - CUDA/GPU.
- Añadida función para construir el comando real de Demucs.
- Añadido botón `Comprobar Demucs` en el panel de stems.
- La ejecución real de Demucs sigue desactivada en esta versión para evitar cambios pesados sin validar.


## v36.8.1 - Player/editor button fluency

Cambios:
- Reproductor inferior:
  - iconos Play/Pause precargados;
  - cambio visual mediante `IconButton.set_icon()`;
  - evita reconfigurar el botón completo al reproducir/pausar.
- Editor de audio:
  - mismo sistema ultraligero para Play/Pause.
- Objetivo:
  - que el botón responda tan fluido como el del mixer de stems.
- Mantiene v36.8 Demucs foundation.


## v36.8.2 - Optimistic transport buttons

Cambios:
- Reproductor inferior:
  - el icono Play/Pause cambia antes de ejecutar pygame;
  - la acción real se agenda con `after(1)`;
  - sensación visual más parecida al mixer de stems.
- Editor de audio:
  - mismo sistema optimista;
  - pausa/reproducción cambian el icono al instante;
  - se mantiene toda la lógica actual de audio, foco y loop.
- Mantiene v36.8 Demucs foundation.


## v36.8.3 - Fast canvas transport buttons

Cambios:
- Nuevo componente `FastTransportButton`.
- Reproductor inferior:
  - Play/Pause ya no usa CTkImage para el icono principal;
  - dibuja Play/Pause vectorial en Canvas;
  - repinta solo ese Canvas pequeño inmediatamente.
- Editor:
  - mismo botón vectorial para Play/Pause.
- Mantiene funcionalidades actuales:
  - foco de audio;
  - play/pause/resume;
  - seek;
  - loops;
  - estados disabled/normal.
- Objetivo: fluidez visual real al pulsar rápido.


## v36.9 - Demucs real execution

Cambios:
- El modelo `Demucs htdemucs (real)` ya puede lanzar Demucs si está instalado.
- Ejecuta Demucs en TaskManager, sin bloquear la UI.
- Usa CPU o CUDA/GPU según detección.
- Normaliza los WAV generados a:
  - `vocals.wav`
  - `drums.wav`
  - `bass.wav`
  - `other.wav`
- Mantiene el mixer visual de stems.
- Si Demucs no está instalado, devuelve error claro sin romper la app.


## v36.9.1 - Demucs TorchCodec preflight

Cambios:
- El botón `Comprobar Demucs` ahora también detecta TorchCodec/AudioEncoder.
- Si falta TorchCodec, la app avisa antes de lanzar una separación larga.
- Mensaje de error más claro:
  `TorchCodec falta o no carga el encoder de audio`.
- Comando Demucs ajustado con `--filename "{stem}.{ext}"` para simplificar la salida.


## v36.9.2 - Demucs external environment support

Cambios:
- La app ahora busca automáticamente un entorno dedicado: `.venv_demucs/Scripts/python.exe`.
- Si existe, lo prefiere para ejecutar Demucs.
- Esto evita depender del Python 3.14 de la app, que en Windows está dando problemas con TorchCodec.
- TorchCodec solo se exige si la versión de torchaudio realmente lo necesita.
- Estado `Comprobar Demucs` muestra si usa `venv_demucs` o `venv app`.


## v36.10 - Real stem waveforms

Cambios:
- El mixer de stems ahora busca los WAV reales generados por Demucs:
  - `vocals.wav`
  - `drums.wav`
  - `bass.wav`
  - `other.wav`
- Las waveforms ya no son solo simuladas cuando existen WAV reales.
- Duración del mixer calculada desde el primer WAV real encontrado.
- El manifest incluye `engine` y `stem_files`.
- Textos cambiados de "demo finalizada" a "stems finalizados".


## v36.10.1 - Real waveform status/debug

Cambios:
- El mixer muestra junto al título si está usando `WAV reales` u `ondas demo`.
- Log extra: `[STEMS] Mixer waveforms: reales=X/Y duracion=...`
- Log extra de normalización Demucs por cada stem copiado.
- Mantiene v36.10 con waveforms reales desde WAV.


## v36.10.2 - Stem playhead performance

Cambios:
- Las waveforms reales se dibujan una vez y ya no se redibujan completas en cada tick.
- El playhead se mueve actualizando solo una línea por canvas.
- Timeline optimizada igual: ticks estáticos + playhead móvil.
- Menos lag al hacer scroll mientras el mixer visual está en play.
- Mantiene estilo de barras minimalistas de la demo, usando amplitud real si hay WAV.
- Logs del mixer renombrados de `demo` a `visual`.


## v36.10.3 - Stem seek + global playhead fix

Cambios:
- Arreglado error `StemTimelineCanvas has no attribute x_to_ratio`.
- Restaurados métodos de compatibilidad `x_to_ratio()` y `set_playhead()`.
- El seek/click en la línea de tiempo vuelve a funcionar.
- El play/pause del mixer visual vuelve a responder.
- Se sustituye el playhead local por pista por una línea global única que cruza timeline + todas las waveforms.
- Al terminar una separación nueva, el panel destruye correctamente lo anterior y vuelve a pintar el resultado nuevo.


## v36.10.5 - Per-track playheads restored

Cambios:
- Revertida la línea global continua: no quedaba visualmente limpia.
- Vuelve el sistema estable:
  - una línea en la timeline;
  - una línea por cada pista/waveform;
  - todas sincronizadas por el mismo ratio.
- Las líneas de cada pista ahora ocupan todo el alto del canvas de waveform.
- Eliminados los overlays/bridges globales que podían generar comportamiento raro.
- Mantiene optimización: no se redibuja la waveform completa en cada tick, solo se mueve la línea.


## v36.10.6 - Playhead visibility fix

Cambios:
- Arreglado playhead invisible en las pistas del mixer.
- Causa:
  - `draw_static()` borraba el item `playhead` del Canvas;
  - pero conservaba el id antiguo en `self.playhead_item`;
  - después `coords()` intentaba mover un item ya borrado y no se repintaba.
- Solución:
  - reset de `self.playhead_item = None` tras borrar;
  - playhead dibujado como rectángulo blanco de 2 px para mejor visibilidad con escalado DPI.
- Se mantiene el sistema estable:
  - una línea en timeline;
  - una línea por pista;
  - todas sincronizadas.
- Inicializado `player_loop_after_id` en `Player.__init__`.


## v36.10.7 - Stability cleanup before commit

Cambios:
- Confirmado/inicializado `player_loop_after_id` en `Player.__init__`.
- `FastTransportButton.set_icon()` queda ASCII-only (`play`, `pause`, `stop`) para evitar mojibake.
- Demucs real queda seleccionable, pero visualmente tratado como dependiente de comprobación de entorno.
- `StemService` permite lanzar Demucs aunque el registro indique `installed=False`; el backend valida `.venv_demucs`.
- `.gitignore` ampliado para:
  - `.venv/`
  - `.venv_demucs/`
  - builds
  - logs
  - stems/salidas generadas
  - instaladores Python locales.


## v36.10.7.1 - FastTransportButton ASCII cleanup

Cambios:
- Eliminadas comparaciones con glifos Unicode en `FastTransportButton.configure()`.
- `FastTransportButton` usa tokens ASCII internos: `play`, `pause`, `stop`.


## v36.10.8 - Stability precommit pass

Cambios:
- Garantizado `self.player_loop_after_id = None` en `Player.__init__`.
- Corregido `_model_requires_demucs_check()`:
  - usa `self.model_map`;
  - no `self.model_by_label`.
- Demucs backend:
  - cancelación/finalización de proceso más robusta;
  - `terminate()` seguido de `wait()`;
  - fallback a `kill()` si no termina.
- Descripción del modelo Demucs aclara que requiere comprobar `.venv_demucs`.
- Añadido `docs/PRECOMMIT_STEMS_CHECKLIST.md`.


## v36.11.0 - Reproducción real del mixer de stems

Cambios:
- Añadido motor `StemStreamMixer`:
  - prepara stems WAV reales a PCM s16;
  - mezcla chunks en Python;
  - reproduce el resultado por `pygame.mixer.Channel`;
  - soporta play/pause/stop/seek;
  - aplica mute, solo y volumen por pista.
- Audio focus:
  - si suena el mixer y se pulsa play en reproductor/editor, se para el mixer;
  - si suena reproductor/editor y se pulsa play en mixer, se paran los otros.
- El playhead visual sigue sincronizado con la reproducción real de stems.


## v36.11.1 - Fix stream corto en mixer de stems

Cambios:
- Arreglado corte del audio tras pocos segundos.
- Causas probables corregidas:
  - los `pygame.mixer.Sound` de chunks no conservaban referencia viva;
  - un chunk silencioso se interpretaba como final de canción.
- Ahora el motor:
  - conserva referencias de los últimos chunks;
  - solo termina cuando todos los WAV llegan a EOF;
  - permite silencios reales sin parar la reproducción.
- Chunk aumentado a 180 ms para reducir underruns.


## v36.11.3 - Codex fluency pass vetted

Base: versión optimizada por Codex sobre v36.11.1.

Validado y ajustado:
- Comprobar Demucs en hilo de fondo.
- Botón Cancelar en separación de stems.
- Preparación de audio del mixer en segundo plano con estado `Audio: preparando/listo`.
- Mixer con ruta rápida `numpy` si está disponible.
- Progreso de descarga limitado para no saturar Tkinter.
- `FastTransportButton` en el mixer.
- Cancelación más robusta:
  - bloquea controles durante proceso;
  - restaura controles al completar, fallar o cancelar;
  - limpia `current_job_id`.
- `StemStreamMixer.prepare()` evita reprocesar si el audio ya está preparado.


## v36.13.0 - Waveform pro + zoom avanzado revisado

Versión interna: `0.6.13.0-waveform-pro`.

Cambios principales revisados:
- Editor con zoom avanzado:
  - botones `-`, `+`, `Fit`;
  - Ctrl + rueda para zoom centrado en cursor;
  - Shift + rueda y arrastre con botón derecho/central para pan horizontal;
  - Follow playback mientras reproduce;
  - seek, IN/OUT y tooltip respetan el viewport visible.
- Mixer de stems con zoom sincronizado:
  - timeline y waveforms comparten el mismo rango visible;
  - seek dentro del tramo visible;
  - playhead oculto si queda fuera del viewport.
- Waveforms visuales mejoradas:
  - análisis por bandas low/mid/high;
  - render coloreado tipo herramienta DJ;
  - caché de waveform coloreada;
  - modo RGB/Blue en editor.
- Stems:
  - carga/detección de stems existentes;
  - presets Full mix, Instrumental, Acapella, Drums + Bass;
  - exportación de mezcla respetando solo/mute/volumen;
  - preparación de audio en segundo plano;
  - mezcla rápida con numpy si está disponible.
- Build portable:
  - `build_portable.ps1` actualizado para usar PyInstaller directamente.
- Limpieza menor:
  - corregidos textos mojibake `Beat aquí` y `1.1 aquí`.
