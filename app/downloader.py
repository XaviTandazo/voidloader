from io import BytesIO
from pathlib import Path
from typing import Any, Callable
import re
import time

import requests
import yt_dlp
from PIL import Image
from yt_dlp.utils import DownloadError, sanitize_filename


ProgressCallback = Callable[
    [dict[str, Any]],
    None
]  # tipo de funcion usada para enviar cambios de progreso

LogCallback = Callable[
    [str],
    None
]  # tipo de funcion usada para enviar mensajes internos


class VideoDownloadError(Exception):
    """
    error generado durante la descarga
    """

    pass


class DownloadLogger:
    """
    enviar mensajes de yt-dlp a la aplicacion
    """

    def __init__(
        self,
        log_callback: LogCallback | None = None
    ) -> None:
        """
        constructor
        """

        # guardar la funcion que recibe mensajes
        self.log_callback = log_callback

    def debug(
        self,
        message: str
    ) -> None:
        """
        recibir mensajes informativos
        """

        # ignorar mensajes vacios
        if not message:
            return

        # ignorar mensajes de progreso interno
        if message.startswith("[download]"):
            return

        # enviar el mensaje limpio
        if self.log_callback:
            self.log_callback(
                self.clean_message(
                    message
                )
            )

    def warning(
        self,
        message: str
    ) -> None:
        """
        recibir advertencias
        """

        # enviar la advertencia
        if self.log_callback:
            self.log_callback(
                "warning: "
                + self.clean_message(
                    message
                )
            )

    def error(
        self,
        message: str
    ) -> None:
        """
        recibir errores
        """

        # enviar el error
        if self.log_callback:
            self.log_callback(
                "yt-dlp error: "
                + self.clean_message(
                    message
                )
            )

    def clean_message(
        self,
        message: str
    ) -> str:
        """
        eliminar codigos de color del mensaje
        """

        # eliminar secuencias ansi
        return re.sub(
            r"\x1b\[[0-9;]*m",
            "",
            message
        )


class VideoDownloader:
    """
    controlar la descarga de archivos
    """

    def __init__(
        self,
        progress_callback: ProgressCallback | None = None,
        log_callback: LogCallback | None = None
    ) -> None:
        """
        constructor
        """

        # guardar la funcion que recibe el progreso
        self.progress_callback = progress_callback

        # guardar la funcion que recibe mensajes
        self.log_callback = log_callback

        # crear logger para yt-dlp
        self.logger = DownloadLogger(
            log_callback=log_callback
        )

    def download(
        self,
        url: str,
        output_directory: str | Path,
        download_type: str,
        height: int | None = None,
        thumbnail_url: str | None = None,
        title: str | None = None
    ) -> dict[str, Any]:
        """
        ejecutar el tipo de descarga seleccionado

        parametros:
        - link del video
        - carpeta de destino
        - tipo de descarga
        - calidad maxima del video
        - link de la miniatura
        - titulo del video

        devuelve:
        - informacion del archivo descargado
        """

        # convertir la carpeta a un objeto path
        destination = Path(
            output_directory
        )

        # crear la carpeta cuando no exista
        destination.mkdir(
            parents=True,
            exist_ok=True
        )

        # normalizar el tipo de descarga
        selected_type = download_type.strip().lower()

        # descargar video mp4
        if selected_type == "video mp4":
            return self.download_video_mp4(
                url=url,
                destination=destination,
                height=self.validate_height(
                    height
                )
            )

        # descargar audio mp3
        if selected_type == "audio mp3":
            return self.download_audio_mp3(
                url=url,
                destination=destination
            )

        # descargar miniatura
        if selected_type == "miniatura":
            return self.download_thumbnail(
                thumbnail_url=thumbnail_url,
                title=title,
                destination=destination
            )

        # informar tipo invalido
        raise VideoDownloadError(
            "el tipo de descarga seleccionado no es valido"
        )

    def download_video_mp4(
        self,
        url: str,
        destination: Path,
        height: int
    ) -> dict[str, Any]:
        """
        descargar video mp4 sin recodificar
        """

        # obtener opciones generales
        ydl_options = self.get_base_options(
            destination
        )

        # agregar opciones de video
        ydl_options.update(
            {
                "format": (
                    f"bestvideo[height<={height}]"
                    f"[vcodec^=avc1][ext=mp4]"
                    f"+bestaudio[acodec^=mp4a][ext=m4a]/"
                    f"best[height<={height}]"
                    f"[vcodec^=avc1][ext=mp4]/"
                    f"bestvideo[height<={height}]"
                    f"+bestaudio/"
                    f"best[height<={height}]"
                ),
                "format_sort": [
                    f"res:{height}",
                    "fps",
                    "vcodec:h264",
                    "acodec:aac"
                ],
                "merge_output_format": "mp4",
                "postprocessor_args": {
                    "Merger": [
                        "-movflags",
                        "+faststart"
                    ]
                }
            }
        )

        # ejecutar descarga con reintentos completos
        raw_info, video_info, file_path = self.download_video_with_retry(
            url=url,
            destination=destination,
            ydl_options=ydl_options,
            attempts=3
        )

        # informar finalizacion
        self.send_status(
            status="finished",
            percentage=100.0,
            message="video mp4 generado"
        )

        # devolver resultado
        return {
            "download_type": "video mp4",
            "title": video_info.get(
                "title",
                "titulo no disponible"
            ),
            "file_path": str(file_path),
            "directory": str(destination),
            "extension": file_path.suffix,
            "height": height,
            "format_id": raw_info.get(
                "format_id"
            )
        }

    def download_video_with_retry(
        self,
        url: str,
        destination: Path,
        ydl_options: dict[str, Any],
        attempts: int
    ) -> tuple[
        dict[str, Any],
        dict[str, Any],
        Path
    ]:
        """
        descargar video con reintentos completos
        """

        # guardar el ultimo error
        last_error: Exception | None = None

        # repetir toda la extraccion
        for attempt in range(
            1,
            attempts + 1
        ):
            try:
                # informar intento adicional
                if attempt > 1:
                    self.send_status(
                        status="retrying",
                        percentage=0.0,
                        message=(
                            f"reintentando descarga "
                            f"{attempt}/{attempts}"
                        )
                    )

                # crear una instancia nueva
                with yt_dlp.YoutubeDL(
                    ydl_options
                ) as ydl:

                    # extraer y descargar
                    raw_info = ydl.extract_info(
                        url,
                        download=True
                    )

                    # comprobar informacion
                    if raw_info is None:
                        raise VideoDownloadError(
                            "no se pudo obtener el resultado de la descarga"
                        )

                    # convertir informacion
                    video_info = ydl.sanitize_info(
                        raw_info
                    )

                    # obtener ruta final
                    file_path = self.get_video_file_path(
                        ydl=ydl,
                        raw_info=raw_info,
                        destination=destination
                    )

                    # devolver resultado correcto
                    return (
                        raw_info,
                        video_info,
                        file_path
                    )

            except DownloadError as error:
                # guardar error
                last_error = error

                # limpiar mensaje
                error_text = self.logger.clean_message(
                    str(error)
                )

                # registrar detalle
                self.send_log(
                    f"download error: {error_text}"
                )

                # comprobar si el error es temporal
                if not self.is_temporary_error(
                    error_text
                ):
                    raise VideoDownloadError(
                        "no se pudo descargar el video"
                    ) from error

                # salir cuando no queden intentos
                if attempt >= attempts:
                    break

                # registrar reintento
                self.send_log(
                    f"temporary error; retrying "
                    f"{attempt + 1}/{attempts}"
                )

                # eliminar archivos parciales del intento
                self.remove_partial_files(
                    destination
                )

                # esperar antes de repetir
                time.sleep(
                    1.5 * attempt
                )

            except VideoDownloadError:
                # mantener errores propios
                raise

            except Exception as error:
                # guardar error inesperado
                last_error = error

                # registrar error
                self.send_log(
                    f"unexpected error: {error}"
                )

                # salir sin repetir errores desconocidos
                raise VideoDownloadError(
                    "ocurrio un error durante la descarga"
                ) from error

        # informar fallo final
        if last_error is not None:
            raise VideoDownloadError(
                "no se pudo descargar el video despues de varios intentos"
            ) from last_error

        # controlar estado imposible
        raise VideoDownloadError(
            "no se pudo iniciar la descarga"
        )

    def download_audio_mp3(
        self,
        url: str,
        destination: Path
    ) -> dict[str, Any]:
        """
        descargar solamente el audio en mp3
        """

        # obtener opciones generales
        ydl_options = self.get_base_options(
            destination
        )

        # agregar opciones de audio
        ydl_options.update(
            {
                "format": "bestaudio/best",
                "postprocessors": [
                    {
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": "mp3",
                        "preferredquality": "320"
                    }
                ]
            }
        )

        # ejecutar descarga con reintentos completos
        audio_info, file_path = self.download_audio_with_retry(
            url=url,
            destination=destination,
            ydl_options=ydl_options,
            attempts=3
        )

        # informar finalizacion
        self.send_status(
            status="finished",
            percentage=100.0,
            message="audio mp3 generado"
        )

        # devolver resultado
        return {
            "download_type": "audio mp3",
            "title": audio_info.get(
                "title",
                "titulo no disponible"
            ),
            "file_path": str(file_path),
            "directory": str(destination),
            "extension": file_path.suffix,
            "height": None
        }

    def download_audio_with_retry(
        self,
        url: str,
        destination: Path,
        ydl_options: dict[str, Any],
        attempts: int
    ) -> tuple[
        dict[str, Any],
        Path
    ]:
        """
        descargar audio con reintentos completos
        """

        # guardar el ultimo error
        last_error: Exception | None = None

        # repetir toda la extraccion
        for attempt in range(
            1,
            attempts + 1
        ):
            try:
                # informar intento adicional
                if attempt > 1:
                    self.send_status(
                        status="retrying",
                        percentage=0.0,
                        message=(
                            f"reintentando audio "
                            f"{attempt}/{attempts}"
                        )
                    )

                # crear una instancia nueva
                with yt_dlp.YoutubeDL(
                    ydl_options
                ) as ydl:

                    # extraer y descargar
                    raw_info = ydl.extract_info(
                        url,
                        download=True
                    )

                    # comprobar informacion
                    if raw_info is None:
                        raise VideoDownloadError(
                            "no se pudo obtener el resultado de la descarga"
                        )

                    # convertir informacion
                    audio_info = ydl.sanitize_info(
                        raw_info
                    )

                    # obtener ruta final
                    file_path = self.get_audio_file_path(
                        ydl=ydl,
                        raw_info=raw_info,
                        destination=destination
                    )

                    # devolver resultado
                    return (
                        audio_info,
                        file_path
                    )

            except DownloadError as error:
                # guardar error
                last_error = error

                # limpiar mensaje
                error_text = self.logger.clean_message(
                    str(error)
                )

                # registrar detalle
                self.send_log(
                    f"download error: {error_text}"
                )

                # comprobar si el error es temporal
                if not self.is_temporary_error(
                    error_text
                ):
                    raise VideoDownloadError(
                        "no se pudo descargar el audio"
                    ) from error

                # salir cuando no queden intentos
                if attempt >= attempts:
                    break

                # registrar reintento
                self.send_log(
                    f"temporary error; retrying "
                    f"{attempt + 1}/{attempts}"
                )

                # eliminar archivos parciales
                self.remove_partial_files(
                    destination
                )

                # esperar antes de repetir
                time.sleep(
                    1.5 * attempt
                )

            except VideoDownloadError:
                # mantener errores propios
                raise

            except Exception as error:
                # guardar error inesperado
                last_error = error

                # registrar error
                self.send_log(
                    f"unexpected error: {error}"
                )

                # controlar error inesperado
                raise VideoDownloadError(
                    "ocurrio un error durante la descarga"
                ) from error

        # informar fallo final
        if last_error is not None:
            raise VideoDownloadError(
                "no se pudo descargar el audio despues de varios intentos"
            ) from last_error

        # controlar estado imposible
        raise VideoDownloadError(
            "no se pudo iniciar la descarga"
        )

    def download_thumbnail(
        self,
        thumbnail_url: str | None,
        title: str | None,
        destination: Path
    ) -> dict[str, Any]:
        """
        descargar la miniatura en formato jpg
        """

        # comprobar enlace de miniatura
        if not thumbnail_url:
            raise VideoDownloadError(
                "el video no tiene una miniatura disponible"
            )

        # crear nombre seguro
        safe_title = sanitize_filename(
            title or "miniatura",
            restricted=False
        )

        # crear ruta final
        output_path = destination / (
            f"{safe_title}_thumbnail.jpg"
        )

        try:
            # informar inicio
            self.send_status(
                status="downloading",
                percentage=0.0,
                message="descargando miniatura"
            )

            # solicitar imagen
            response = requests.get(
                thumbnail_url,
                timeout=(5, 30)
            )

            # comprobar respuesta
            response.raise_for_status()

            # abrir imagen
            image = Image.open(
                BytesIO(response.content)
            )

            # convertir a rgb
            image = image.convert(
                "RGB"
            )

            # guardar jpg
            image.save(
                output_path,
                format="JPEG",
                quality=95
            )

            # informar finalizacion
            self.send_status(
                status="finished",
                percentage=100.0,
                message="miniatura descargada"
            )

            # devolver resultado
            return {
                "download_type": "miniatura",
                "title": title or "miniatura",
                "file_path": str(output_path),
                "directory": str(destination),
                "extension": output_path.suffix,
                "height": None
            }

        except requests.RequestException as error:
            # controlar error de red
            raise VideoDownloadError(
                "no se pudo descargar la miniatura"
            ) from error

        except OSError as error:
            # controlar error de imagen
            raise VideoDownloadError(
                "no se pudo guardar la miniatura"
            ) from error

    def get_base_options(
        self,
        destination: Path
    ) -> dict[str, Any]:
        """
        crear las opciones generales de yt-dlp
        """

        # devolver opciones compartidas
        return {
            "outtmpl": str(
                destination / "%(title)s [%(id)s].%(ext)s"
            ),
            "noplaylist": True,
            "quiet": True,
            "no_warnings": False,
            "noprogress": True,
            "restrictfilenames": False,
            "windowsfilenames": True,
            "overwrites": False,
            "continuedl": True,
            "retries": 10,
            "fragment_retries": 10,
            "extractor_retries": 5,
            "file_access_retries": 5,
            "socket_timeout": 30,
            "concurrent_fragment_downloads": 4,
            "js_runtimes": {
                "deno": {}
            },
            "logger": self.logger,
            "progress_hooks": [
                self.progress_hook
            ]
        }

    def is_temporary_error(
        self,
        error_message: str
    ) -> bool:
        """
        comprobar si un error puede resolverse al repetir
        """

        # normalizar mensaje
        normalized_message = error_message.lower()

        # errores temporales conocidos
        temporary_errors = (
            "403",
            "forbidden",
            "429",
            "too many requests",
            "timed out",
            "timeout",
            "connection reset",
            "connection aborted",
            "connection refused",
            "remote end closed",
            "unable to download video data",
            "unable to download webpage",
            "temporary failure",
            "network is unreachable"
        )

        # comprobar coincidencias
        return any(
            error_text in normalized_message
            for error_text in temporary_errors
        )

    def remove_partial_files(
        self,
        destination: Path
    ) -> None:
        """
        eliminar archivos parciales antes de repetir
        """

        # extensiones temporales
        temporary_extensions = {
            ".part",
            ".ytdl"
        }

        # recorrer archivos de la carpeta
        for file_path in destination.iterdir():

            # ignorar carpetas
            if not file_path.is_file():
                continue

            # eliminar archivos temporales
            if file_path.suffix.lower() in temporary_extensions:
                try:
                    file_path.unlink()
                except OSError:
                    pass

    def progress_hook(
        self,
        progress_data: dict[str, Any]
    ) -> None:
        """
        recibir cambios del progreso de yt-dlp
        """

        # salir sin callback
        if self.progress_callback is None:
            return

        # obtener estado
        status = progress_data.get(
            "status",
            "unknown"
        )

        # organizar progreso
        formatted_progress = {
            "status": status,
            "percentage": self.calculate_percentage(
                progress_data
            ),
            "downloaded_bytes": progress_data.get(
                "downloaded_bytes",
                0
            ),
            "total_bytes": self.get_total_bytes(
                progress_data
            ),
            "speed": progress_data.get(
                "speed"
            ),
            "eta": progress_data.get(
                "eta"
            ),
            "filename": progress_data.get(
                "filename"
            ),
            "temporary_filename": progress_data.get(
                "tmpfilename"
            ),
            "message": None
        }

        # enviar progreso
        self.progress_callback(
            formatted_progress
        )

    def send_status(
        self,
        status: str,
        percentage: float = 0.0,
        message: str | None = None
    ) -> None:
        """
        enviar un estado manual a la interfaz
        """

        # salir sin callback
        if self.progress_callback is None:
            return

        # enviar estado
        self.progress_callback(
            {
                "status": status,
                "percentage": percentage,
                "downloaded_bytes": 0,
                "total_bytes": None,
                "speed": None,
                "eta": None,
                "filename": None,
                "temporary_filename": None,
                "message": message
            }
        )

    def send_log(
        self,
        message: str
    ) -> None:
        """
        enviar un mensaje al registro
        """

        # salir sin callback
        if self.log_callback is None:
            return

        # enviar mensaje limpio
        self.log_callback(
            self.logger.clean_message(
                message
            )
        )

    def calculate_percentage(
        self,
        progress_data: dict[str, Any]
    ) -> float:
        """
        calcular el porcentaje descargado
        """

        # obtener bytes descargados
        downloaded_bytes = progress_data.get(
            "downloaded_bytes",
            0
        )

        # obtener total
        total_bytes = self.get_total_bytes(
            progress_data
        )

        # marcar finalizado
        if progress_data.get("status") == "finished":
            return 100.0

        # evitar division por cero
        if not total_bytes:
            return 0.0

        # calcular porcentaje
        percentage = (
            downloaded_bytes / total_bytes
        ) * 100

        # limitar porcentaje
        return max(
            0.0,
            min(percentage, 100.0)
        )

    def get_total_bytes(
        self,
        progress_data: dict[str, Any]
    ) -> int | float | None:
        """
        obtener el tamano total de la descarga
        """

        # intentar valor exacto
        total_bytes = progress_data.get(
            "total_bytes"
        )

        if total_bytes:
            return total_bytes

        # usar estimacion
        return progress_data.get(
            "total_bytes_estimate"
        )

    def validate_height(
        self,
        height: int | None
    ) -> int:
        """
        validar la calidad seleccionada
        """

        # comprobar calidad existente
        if height is None:
            raise VideoDownloadError(
                "debes seleccionar una calidad"
            )

        # comprobar valor valido
        if height <= 0:
            raise VideoDownloadError(
                "la calidad seleccionada no es valida"
            )

        # devolver calidad
        return height

    def get_video_file_path(
        self,
        ydl: yt_dlp.YoutubeDL,
        raw_info: dict[str, Any],
        destination: Path
    ) -> Path:
        """
        obtener la ruta final del video
        """

        # preparar ruta original
        prepared_path = Path(
            ydl.prepare_filename(
                raw_info
            )
        )

        # crear rutas posibles
        possible_paths = [
            prepared_path.with_suffix(
                ".mp4"
            ),
            prepared_path
        ]

        # revisar rutas esperadas
        for file_path in possible_paths:
            if file_path.exists():
                return file_path

        # obtener identificador
        video_id = str(
            raw_info.get(
                "id",
                ""
            )
        )

        # buscar archivos relacionados
        matching_files = [
            file_path
            for file_path in destination.glob(
                "*.mp4"
            )
            if video_id
            and f"[{video_id}]" in file_path.name
        ]

        # devolver archivo mas reciente
        if matching_files:
            return max(
                matching_files,
                key=lambda file_path: file_path.stat().st_mtime
            )

        # informar archivo inexistente
        raise VideoDownloadError(
            "no se encontro el archivo mp4"
        )

    def get_audio_file_path(
        self,
        ydl: yt_dlp.YoutubeDL,
        raw_info: dict[str, Any],
        destination: Path
    ) -> Path:
        """
        obtener la ruta final del audio
        """

        # preparar ruta original
        prepared_path = Path(
            ydl.prepare_filename(
                raw_info
            )
        )

        # crear ruta mp3
        mp3_path = prepared_path.with_suffix(
            ".mp3"
        )

        # devolver ruta esperada
        if mp3_path.exists():
            return mp3_path

        # obtener identificador
        video_id = str(
            raw_info.get(
                "id",
                ""
            )
        )

        # buscar archivos mp3
        matching_files = [
            file_path
            for file_path in destination.glob(
                "*.mp3"
            )
            if video_id
            and f"[{video_id}]" in file_path.name
        ]

        # devolver archivo mas reciente
        if matching_files:
            return max(
                matching_files,
                key=lambda file_path: file_path.stat().st_mtime
            )

        # informar archivo inexistente
        raise VideoDownloadError(
            "no se encontro el archivo mp3"
        )