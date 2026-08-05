from typing import Any

import yt_dlp
from yt_dlp.utils import DownloadError


class VideoInfoError(Exception):
    """
    error generado al consultar informacion de un video
    """

    pass


def get_video_info(url: str) -> dict[str, Any]:
    """
    parametros:
    - link del video

    devuelve:
    - diccionario con informacion organizada del video
    """

    # configurar el comportamiento de yt-dlp
    ydl_options = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
        "socket_timeout": 15,
        "retries": 3,
        "extractor_retries": 3
    }

    try:
        with yt_dlp.YoutubeDL(ydl_options) as ydl: # crear una instancia temporal de yt-dlp

            # consultar el video sin descargar archivos
            raw_info = ydl.extract_info(
                url,
                download=False
            )

            # comprobar que yt-dlp devolvio informacion
            if raw_info is None:
                raise VideoInfoError(
                    "no se pudo obtener informacion del video"
                )
            
            sanitized_info = ydl.sanitize_info(raw_info) # convertir la informacion a una estructura segura

            # organizar solamente los datos necesarios
            video_info = {
                "id": sanitized_info.get("id"),
                "title": sanitized_info.get(
                    "title",
                    "titulo no disponible"
                ),
                "channel": get_channel_name(sanitized_info),
                "duration": sanitized_info.get("duration"),
                "duration_text": format_duration(
                    sanitized_info.get("duration")
                ),
                "thumbnail": sanitized_info.get("thumbnail"),
                "webpage_url": sanitized_info.get(
                    "webpage_url",
                    url
                ),
                "view_count": sanitized_info.get("view_count"),
                "formats": get_video_formats(sanitized_info)
            }

            return video_info # devolver la informacion organizada

    except DownloadError as error:
        # convertir el error interno en un error de la aplicacion
        raise VideoInfoError(
            "no se pudo analizar el enlace"
        ) from error

    except VideoInfoError:
        # mantener los errores creados por este archivo
        raise

    except Exception as error:
        # controlar cualquier error inesperado
        raise VideoInfoError(
            "ocurrio un error al consultar el video"
        ) from error


def get_channel_name(video_info: dict[str, Any]) -> str:
    """
    obtener el nombre del canal
    """

    channel = video_info.get("channel") # intentar obtener el nombre principal del canal

    if channel:
        return str(channel)

    uploader = video_info.get("uploader") # usar el nombre del autor como alternativa

    if uploader:
        return str(uploader)

    return "canal no disponible" # devolver un valor predeterminado


def format_duration(duration: Any) -> str:
    """
    convertir segundos a un formato legible
    """

    if not isinstance(duration, (int, float)): # comprobar que la duracion sea numerica
        return "duracion no disponible"

    total_seconds = int(duration) # convertir la duracion a segundos enteros

    hours = total_seconds // 3600 # calcular horas completas
    minutes = (total_seconds % 3600) // 60 # calcular minutos restantes
    seconds = total_seconds % 60 # calcular segundos restantes

    # incluir horas cuando el video dure una hora o mas
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

    return f"{minutes:02d}:{seconds:02d}" # devolver minutos y segundos


def get_video_formats(
    video_info: dict[str, Any]
) -> list[dict[str, Any]]:
    """
    obtener las calidades de video disponibles
    """

    
    raw_formats = video_info.get("formats", []) # obtener la lista completa de formatos
    available_formats: dict[int, dict[str, Any]] = {} # guardar las calidades sin repetir

    for video_format in raw_formats: # recorrer los formatos encontrados

        # ignorar elementos que no sean diccionarios
        if not isinstance(video_format, dict):
            continue
        height = video_format.get("height")  # obtener la altura del video

        # ignorar formatos que no tengan video
        if not isinstance(height, int):
            continue
        video_codec = video_format.get("vcodec") # obtener el codec de video

        # ignorar formatos que solo contengan audio
        if video_codec == "none":
            continue
        # crear la informacion simplificada del formato
        format_info = {
            "format_id": video_format.get("format_id"),
            "height": height,
            "resolution": f"{height}p",
            "extension": video_format.get("ext"),
            "video_codec": video_codec,
            "audio_codec": video_format.get("acodec"),
            "file_size": get_format_size(video_format)
        }

        # guardar una sola opcion por cada resolucion
        if height not in available_formats:
            available_formats[height] = format_info

    # ordenar las calidades desde la mayor a la menor
    sorted_formats = sorted(
        available_formats.values(),
        key=lambda item: item["height"],
        reverse=True
    )

    return sorted_formats # devolver la lista ordenada


def get_format_size(video_format: dict[str, Any]) -> Any:
    """
    obtener el tamano estimado de un formato
    """

    file_size = video_format.get("filesize") # intentar obtener el tamano exacto

    if file_size is not None:
        return file_size
    
    return video_format.get("filesize_approx") # usar el tamano aproximado como alternativa