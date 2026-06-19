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
