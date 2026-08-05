# Voidloader

Voidloader es una aplicacion de escritorio desarrollada en Python para analizar y descargar contenido de YouTube mediante una interfaz grafica oscura inspirada en herramientas de terminal.

El proyecto permite consultar la informacion de un video antes de descargarlo, seleccionar la calidad disponible y guardar el contenido como video MP4, audio MP3 o imagen de miniatura.

La aplicacion utiliza `yt-dlp` para obtener y descargar los recursos de YouTube, mientras que `FFmpeg` se encarga de combinar las pistas de video y audio sin recodificar innecesariamente el archivo.

---

## Caracteristicas principales

- Analisis de enlaces de YouTube.
- Obtencion de titulo, canal, duracion y miniatura.
- Deteccion de resoluciones disponibles.
- Descarga de videos en formato MP4.
- Priorizacion de video H.264 y audio AAC.
- Descarga de audio en formato MP3.
- Descarga de miniaturas en formato JPG.
- Seleccion personalizada de carpeta de destino.
- Barra de progreso con velocidad y tiempo restante.
- Registro interno de actividad y errores.
- Reintentos automaticos ante errores temporales.
- Continuacion de descargas interrumpidas.
- Manejo de errores HTTP 403, 429 y problemas de conexion.
- Analisis de metadatos mediante un proceso independiente.
- Carga asincrona de miniaturas sin bloquear la interfaz.

---

## Captura de la aplicacion

Puedes agregar una captura dentro de una carpeta llamada `assets`:

```text
assets/voidloader-interface.png
```

Luego mostrarla en este README con:

```markdown
![Interfaz de Voidloader](assets/voidloader-interface.png)
```

---

## Tecnologias utilizadas

| Tecnologia | Funcion |
|---|---|
| Python | Lenguaje principal del proyecto |
| CustomTkinter | Creacion de la interfaz grafica |
| yt-dlp | Extraccion de informacion y descarga de contenido |
| FFmpeg | Union de pistas y conversion de audio |
| Pillow | Procesamiento y visualizacion de miniaturas |
| Requests | Descarga directa de imagenes |
| Deno | Ejecucion de JavaScript requerida por yt-dlp |
| Threading | Descargas y tareas secundarias |
| Subprocess | Ejecucion aislada del analizador de metadatos |

---

## Estructura del proyecto

```text
voidloader/
├── app/
│   ├── __init__.py
│   ├── downloader.py
│   ├── interface.py
│   ├── video_info.py
│   └── video_info_worker.py
├── downloads/
├── main.py
├── requirements.txt
├── .gitignore
└── README.md
```

### `main.py`

Es el punto de entrada de la aplicacion.

Su unica responsabilidad es crear la ventana principal e iniciar el ciclo de eventos de CustomTkinter.

```python
from app.interface import YouTubeDownloaderApp


def main() -> None:
    app = YouTubeDownloaderApp()
    app.mainloop()


if __name__ == "__main__":
    main()
```

---

## Partes principales del codigo

### `interface.py`

Contiene la clase principal de la interfaz:

```python
class YouTubeDownloaderApp(ctk.CTk):
```

Este archivo controla:

- la ventana principal
- los campos de entrada
- los botones
- la miniatura
- los selectores de formato y calidad
- la barra de progreso
- el registro de actividad
- los estados de analisis y descarga

La interfaz esta dividida en varias secciones:

```text
source_url
media_metadata
output_configuration
execution
runtime_log
```

Cada seccion se crea mediante metodos separados, lo que facilita modificar el diseño sin afectar la logica general.

---

### Analisis de videos

Cuando el usuario introduce una URL y presiona `analyze_source`, la interfaz inicia un proceso independiente:

```powershell
python -m app.video_info_worker URL RUTA_JSON
```

Esto evita que una consulta bloqueada de `yt-dlp` congele toda la aplicacion.

La interfaz revisa periodicamente si el proceso termino:

```python
self.after(
    100,
    self.poll_analysis_process,
    request_id
)
```

Si el proceso supera el tiempo establecido, se elimina automaticamente:

```python
self.analysis_timeout_ms = 30000
```

De esta forma, el usuario puede volver a intentar el analisis sin reiniciar la aplicacion.

---

### `video_info_worker.py`

Este archivo ejecuta el analisis de metadatos en un proceso separado.

Su funcion es:

1. recibir la URL
2. llamar a `get_video_info()`
3. guardar el resultado en un archivo JSON temporal
4. cerrar el proceso

Ejemplo de respuesta correcta:

```json
{
  "ok": true,
  "data": {
    "title": "nombre del video",
    "channel": "nombre del canal",
    "duration_text": "04:32",
    "thumbnail": "https://...",
    "formats": []
  }
}
```

El uso de un archivo JSON temporal evita bloqueos producidos por buffers de salida demasiado grandes.

---

### `video_info.py`

Este modulo consulta la informacion del video sin descargarlo.

La funcion principal es:

```python
def get_video_info(url: str) -> dict[str, Any]:
```

Devuelve un diccionario con:

```text
id
title
channel
duration
duration_text
thumbnail
webpage_url
view_count
formats
```

Tambien organiza las resoluciones disponibles y evita mostrar formatos que solo contienen audio.

Ejemplo de formato procesado:

```python
{
    "format_id": "137",
    "height": 1080,
    "resolution": "1080p",
    "extension": "mp4",
    "video_codec": "avc1",
    "audio_codec": "none",
    "file_size": 84000000
}
```

---

### `downloader.py`

Este archivo contiene toda la logica de descarga.

La clase principal es:

```python
class VideoDownloader:
```

El metodo general recibe el tipo de descarga seleccionado:

```python
def download(
    self,
    url: str,
    output_directory: str | Path,
    download_type: str,
    height: int | None = None,
    thumbnail_url: str | None = None,
    title: str | None = None
) -> dict[str, Any]:
```

Actualmente soporta:

```text
video mp4
audio mp3
miniatura
```

---

## Descarga de video MP4

Para los videos, Voidloader intenta priorizar:

```text
video H.264
audio AAC
contenedor MP4
```

Esta combinacion ofrece buena compatibilidad con reproductores y programas de edicion como Sony Vegas.

La seleccion de formato utiliza criterios de resolucion, FPS y codec:

```python
"format_sort": [
    f"res:{height}",
    "fps",
    "vcodec:h264",
    "acodec:aac"
]
```

El orden de prioridad es:

1. resolucion seleccionada
2. mayor cantidad de FPS
3. codec H.264
4. audio AAC

Cuando YouTube entrega video y audio como pistas separadas, FFmpeg las une sin recodificar:

```text
video H.264
+
audio AAC
=
archivo MP4 final
```

Esto permite mantener la calidad original y reduce considerablemente el tiempo de procesamiento.

---

## Reintentos automaticos

YouTube puede devolver ocasionalmente errores temporales como:

```text
HTTP Error 403: Forbidden
HTTP Error 429: Too Many Requests
connection reset
timeout
```

Voidloader detecta estos errores y repite automaticamente la extraccion completa.

```python
temporary_errors = (
    "403",
    "forbidden",
    "429",
    "too many requests",
    "timed out",
    "connection reset"
)
```

La aplicacion realiza hasta tres intentos antes de mostrar un error definitivo.

Durante cada intento se crea una nueva instancia de `yt-dlp`, permitiendo obtener una nueva URL temporal para el archivo.

---

## Descarga de audio MP3

La opcion `audio mp3` descarga la mejor pista de audio disponible y la convierte mediante FFmpeg:

```python
{
    "key": "FFmpegExtractAudio",
    "preferredcodec": "mp3",
    "preferredquality": "320"
}
```

El resultado se guarda como un archivo MP3 con calidad de hasta 320 kbps.

---

## Descarga de miniaturas

La miniatura se obtiene mediante `Requests` y se procesa con Pillow.

```python
response = requests.get(
    thumbnail_url,
    timeout=(5, 30)
)
```

Luego se convierte a RGB y se guarda como JPG:

```python
image.save(
    output_path,
    format="JPEG",
    quality=95
)
```

La miniatura se descarga de forma independiente, por lo que un error al cargar la imagen no bloquea el analisis del video.

---

## Requisitos

- Python 3.11 o superior
- Git
- FFmpeg
- Deno
- Dependencias de `requirements.txt`

---

## Instalacion

### 1. Clonar el repositorio

```powershell
git clone https://github.com/XaviTandazo/voidloader.git
cd voidloader
```

### 2. Crear el entorno virtual

```powershell
python -m venv venv
```

### 3. Activar el entorno

```powershell
.\venv\Scripts\Activate.ps1
```

### 4. Instalar las dependencias

```powershell
python -m pip install -r requirements.txt
```

### 5. Instalar FFmpeg

```powershell
winget install --id yt-dlp.FFmpeg --exact
```

Comprobar la instalacion:

```powershell
ffmpeg -version
ffprobe -version
```

### 6. Instalar Deno

```powershell
winget install --id DenoLand.Deno --exact
```

Comprobar la instalacion:

```powershell
deno --version
```

### 7. Ejecutar la aplicacion

```powershell
python main.py
```

---

## Uso

1. Pegar un enlace de YouTube en `source_url`.
2. Presionar `analyze_source`.
3. Esperar a que aparezcan los metadatos.
4. Seleccionar el tipo de descarga.
5. Seleccionar una calidad si se descarga video.
6. Elegir la carpeta de destino.
7. Presionar `download_selected_media`.
8. Revisar el progreso en `runtime_log`.

---

## Modos de descarga

### Video MP4

Descarga el video utilizando la resolucion seleccionada.

```text
video: H.264 preferido
audio: AAC preferido
contenedor: MP4
```

### Audio MP3

Extrae solamente la pista de audio.

```text
codec: MP3
calidad: hasta 320 kbps
```

### Miniatura

Guarda la imagen principal del video.

```text
formato: JPG
calidad: 95 %
```

---

## Registro de actividad

La seccion `runtime_log` muestra informacion sobre:

```text
analisis de metadatos
formatos detectados
carga de miniatura
seleccion del formato
progreso de descarga
errores de red
reintentos automaticos
union de pistas
ruta del archivo final
```

Ejemplo:

```text
> metadata process started
> source analyzed: Portishead - Glory Box
> formats found: 6
> thumbnail loaded
> download started: video mp4
> temporary error; retrying 2/3
> video mp4 generado
> file saved: downloads/Portishead - Glory Box.mp4
```

---

## Limitaciones actuales

- Solamente acepta enlaces compatibles con `yt-dlp`.
- Algunas descargas pueden requerir Deno para resolver los desafios JavaScript de YouTube.
- La disponibilidad de resoluciones depende del video.
- Algunos formatos de alta resolucion pueden estar disponibles solamente en VP9 o AV1.
- La aplicacion esta desarrollada y probada principalmente en Windows.
- No incluye descarga de listas de reproduccion.
- No incluye un instalador ejecutable por el momento.

---

## Posibles mejoras

- Crear un archivo ejecutable con PyInstaller.
- Agregar descarga de listas de reproduccion.
- Mostrar el tamaño estimado antes de descargar.
- Permitir cancelar una descarga activa.
- Agregar historial de descargas.
- Incorporar selector de idioma.
- Detectar automaticamente FFmpeg y Deno.
- Agregar notificaciones al finalizar.
- Implementar actualizaciones automaticas de `yt-dlp`.
- Agregar pruebas unitarias.

---

## Uso responsable

Este proyecto fue creado con fines educativos y personales.

El usuario es responsable de respetar:

- los derechos de autor
- los terminos de servicio de las plataformas
- las leyes aplicables en su pais
- los permisos relacionados con el contenido descargado

Se recomienda descargar solamente contenido propio, contenido con permiso del autor o material cuya licencia permita su descarga.

---

## Autor

Desarrollado por **Xavier Tandazo**.

GitHub: `XaviTandazo`

---

## Licencia

Este proyecto puede distribuirse bajo la licencia MIT.

Para incluirla, crea un archivo llamado `LICENSE` en la raiz del proyecto.
