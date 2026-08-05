import json
import sys
from pathlib import Path

from app.video_info import VideoInfoError, get_video_info


def write_result(
    output_path: Path,
    result: dict
) -> None:
    """
    escribir el resultado en un archivo json
    """

    # guardar respuesta completa
    output_path.write_text(
        json.dumps(
            result,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )


def main() -> int:
    """
    consultar metadatos y devolver json
    """

    # comprobar argumentos
    if len(sys.argv) < 3:
        return 2

    # obtener enlace y ruta de salida
    url = sys.argv[1]
    output_path = Path(
        sys.argv[2]
    )

    try:
        # consultar informacion
        video_data = get_video_info(
            url
        )

        # escribir resultado correcto
        write_result(
            output_path,
            {
                "ok": True,
                "data": video_data
            }
        )

        return 0

    except VideoInfoError as error:
        # escribir error controlado
        write_result(
            output_path,
            {
                "ok": False,
                "error": str(error)
            }
        )

        return 1

    except Exception as error:
        # escribir error inesperado
        write_result(
            output_path,
            {
                "ok": False,
                "error": f"unexpected worker error: {error}"
            }
        )

        return 1


if __name__ == "__main__":
    raise SystemExit(
        main()
    )
