import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
from io import BytesIO
from pathlib import Path
from tkinter import filedialog

import customtkinter as ctk
import requests
from PIL import Image

from app.downloader import VideoDownloadError, VideoDownloader


class YouTubeDownloaderApp(ctk.CTk):
    """
    ventana principal; ctk.ctk
    """

    def __init__(self) -> None:
        """
        constructor
        """

        super().__init__()

        self.video_data = None  # guarda la informacion del video
        self.thumbnail_image = None  # mantiene la miniatura en memoria
        self.download_directory = Path("downloads").resolve()  # carpeta inicial
        self.is_downloading = False  # controla el estado de descarga
        self.is_analyzing = False  # controla el estado de analisis
        self.analysis_request_id = 0  # identifica cada solicitud de analisis
        self.analysis_process = None  # guarda el proceso de metadatos
        self.analysis_result_path = None  # guarda el archivo temporal del resultado
        self.analysis_poll_job = None  # guarda la revision del proceso
        self.analysis_timeout_job = None  # guarda el limite del proceso
        self.analysis_timeout_ms = 30000  # limita el analisis a treinta segundos
        self.thumbnail_queue = queue.Queue()  # recibe miniaturas desde otro hilo
        self.thumbnail_poll_job = None  # guarda la revision de miniaturas
        self.progress_reset_job = None  # guarda el reinicio programado de la barra

        self.colors = {
            "background": "#090a0c",
            "panel": "#111318",
            "panel_alt": "#0d0f13",
            "border": "#292d35",
            "text": "#e5e7eb",
            "muted": "#777d86",
            "accent": "#a6e22e",
            "accent_hover": "#8fc51f",
            "warning": "#e6b450",
            "error": "#ff5f56",
            "blue": "#61afef"
        }  # paleta principal

        # crear una imagen vacia persistente para evitar referencias eliminadas
        empty_image = Image.new(
            "RGB",
            (1, 1),
            self.colors["panel_alt"]
        )

        self.empty_thumbnail_image = ctk.CTkImage(
            light_image=empty_image,
            dark_image=empty_image,
            size=(1, 1)
        )

        self.configure_theme()  # define el tema visual
        self.configure_window()  # configura la ventana
        self.create_widgets()  # crea los elementos de la interfaz

    def configure_theme(self) -> None:
        """
        configurar custom tkinter
        """

        ctk.set_appearance_mode("dark")  # activar modo oscuro
        ctk.set_default_color_theme("blue")  # tema base
        self.configure(
            fg_color=self.colors["background"]
        )  # configurar fondo principal

    def configure_window(self) -> None:
        """
        configurar propiedades de la ventana
        """

        self.title("~/voidloader")  # texto de la ventana
        self.geometry("1080x850")  # porte inicial
        self.minsize(980, 760)  # porte minimo

        self.grid_columnconfigure(
            0,
            weight=1
        )  # expandir columna principal

        self.grid_rowconfigure(
            1,
            weight=1
        )  # expandir contenido principal

        # cerrar procesos antes de salir
        self.protocol(
            "WM_DELETE_WINDOW",
            self.close_application
        )

    def create_widgets(self) -> None:
        """
        crear las secciones de la interfaz
        """

        self.create_header()  # encabezado superior
        self.create_main_container()  # contenedor principal
        self.create_footer()  # pie inferior

    def create_header(self) -> None:
        """
        crear el encabezado
        """

        # contenedor superior
        header_frame = ctk.CTkFrame(
            self,
            height=92,
            corner_radius=0,
            fg_color=self.colors["panel"],
            border_width=0
        )

        # posicionar encabezado
        header_frame.grid(
            row=0,
            column=0,
            sticky="ew"
        )

        # expandir columna izquierda
        header_frame.grid_columnconfigure(
            0,
            weight=1
        )

        # titulo principal
        title_label = ctk.CTkLabel(
            header_frame,
            text="~/voidloader",
            font=ctk.CTkFont(
                family="Consolas",
                size=27,
                weight="bold"
            ),
            text_color=self.colors["accent"]
        )

        # posicionar titulo
        title_label.grid(
            row=0,
            column=0,
            padx=28,
            pady=(17, 2),
            sticky="w"
        )

        # subtitulo tecnico
        subtitle_label = ctk.CTkLabel(
            header_frame,
            text="media extraction utility // build 0.2.0 // xavier gx",
            font=ctk.CTkFont(
                family="Consolas",
                size=13
            ),
            text_color=self.colors["muted"]
        )

        # posicionar subtitulo
        subtitle_label.grid(
            row=1,
            column=0,
            padx=28,
            pady=(0, 15),
            sticky="w"
        )

        # indicador de estado
        self.header_status_label = ctk.CTkLabel(
            header_frame,
            text="[ ready ]",
            font=ctk.CTkFont(
                family="Consolas",
                size=13,
                weight="bold"
            ),
            text_color=self.colors["accent"]
        )

        # posicionar indicador
        self.header_status_label.grid(
            row=0,
            column=1,
            rowspan=2,
            padx=28,
            pady=20,
            sticky="e"
        )

    def create_main_container(self) -> None:
        """
        crear el contenedor principal
        """

        # panel principal con desplazamiento
        self.main_container = ctk.CTkScrollableFrame(
            self,
            corner_radius=0,
            fg_color=self.colors["background"],
            scrollbar_button_color=self.colors["border"],
            scrollbar_button_hover_color=self.colors["muted"]
        )

        # posicionar panel principal
        self.main_container.grid(
            row=1,
            column=0,
            padx=24,
            pady=20,
            sticky="nsew"
        )

        # expandir columna principal
        self.main_container.grid_columnconfigure(
            0,
            weight=1
        )

        # crear secciones
        self.create_source_section()
        self.create_media_section()
        self.create_output_section()
        self.create_download_section()
        self.create_console_section()

    def create_source_section(self) -> None:
        """
        crear la seccion de enlace
        """

        # contenedor de la fuente
        source_frame = self.create_section_frame(
            row=0
        )

        # titulo de la seccion
        source_title = self.create_section_title(
            source_frame,
            "# source_url"
        )

        # posicionar titulo
        source_title.grid(
            row=0,
            column=0,
            columnspan=2,
            padx=22,
            pady=(18, 10),
            sticky="w"
        )

        # campo donde va la url
        self.url_entry = ctk.CTkEntry(
            source_frame,
            height=44,
            placeholder_text="https://youtube.com/watch?v=...",
            font=ctk.CTkFont(
                family="Consolas",
                size=13
            ),
            fg_color=self.colors["panel_alt"],
            border_color=self.colors["border"],
            text_color=self.colors["text"],
            placeholder_text_color=self.colors["muted"],
            corner_radius=5
        )

        # posicionar campo de url
        self.url_entry.grid(
            row=1,
            column=0,
            padx=(22, 12),
            pady=(0, 18),
            sticky="ew"
        )

        # analizar al presionar enter
        self.url_entry.bind(
            "<Return>",
            lambda event: self.analyze_url()
        )

        # boton para analizar
        self.analyze_button = ctk.CTkButton(
            source_frame,
            text="analyze_source >",
            width=170,
            height=44,
            command=self.analyze_url,
            font=ctk.CTkFont(
                family="Consolas",
                size=13,
                weight="bold"
            ),
            fg_color=self.colors["accent"],
            hover_color=self.colors["accent_hover"],
            text_color="#0a0c08",
            corner_radius=5
        )

        # posicionar boton
        self.analyze_button.grid(
            row=1,
            column=1,
            padx=(0, 22),
            pady=(0, 18),
            sticky="e"
        )

        # expandir campo de url
        source_frame.grid_columnconfigure(
            0,
            weight=1
        )

    def create_media_section(self) -> None:
        """
        crear la seccion de informacion del video
        """

        # contenedor de informacion
        self.media_frame = self.create_section_frame(
            row=1
        )

        # titulo de la seccion
        media_title = self.create_section_title(
            self.media_frame,
            "# media_metadata"
        )

        # posicionar titulo
        media_title.grid(
            row=0,
            column=0,
            columnspan=2,
            padx=22,
            pady=(18, 14),
            sticky="w"
        )

        # configurar columnas
        self.media_frame.grid_columnconfigure(
            0,
            weight=0
        )

        self.media_frame.grid_columnconfigure(
            1,
            weight=1
        )

        # contenedor de la miniatura
        self.thumbnail_container = ctk.CTkFrame(
            self.media_frame,
            width=320,
            height=180,
            corner_radius=5,
            fg_color=self.colors["panel_alt"],
            border_width=1,
            border_color=self.colors["border"]
        )

        # impedir cambio automatico de tamano
        self.thumbnail_container.grid_propagate(
            False
        )

        # posicionar miniatura
        self.thumbnail_container.grid(
            row=1,
            column=0,
            rowspan=5,
            padx=(22, 24),
            pady=(0, 22),
            sticky="nw"
        )

        # etiqueta de la miniatura
        self.thumbnail_label = ctk.CTkLabel(
            self.thumbnail_container,
            text="[ no thumbnail loaded ]",
            image=self.empty_thumbnail_image,
            compound="center",
            font=ctk.CTkFont(
                family="Consolas",
                size=12
            ),
            text_color=self.colors["muted"]
        )

        # centrar etiqueta
        self.thumbnail_label.place(
            relx=0.5,
            rely=0.5,
            anchor="center"
        )

        # etiqueta del titulo
        self.title_label = ctk.CTkLabel(
            self.media_frame,
            text="title      : no media analyzed",
            font=ctk.CTkFont(
                family="Consolas",
                size=17,
                weight="bold"
            ),
            text_color=self.colors["text"],
            justify="left",
            anchor="w",
            wraplength=600
        )

        # posicionar titulo
        self.title_label.grid(
            row=1,
            column=1,
            padx=(0, 22),
            pady=(2, 10),
            sticky="ew"
        )

        # etiqueta del canal
        self.channel_label = ctk.CTkLabel(
            self.media_frame,
            text="channel    : -",
            font=ctk.CTkFont(
                family="Consolas",
                size=13
            ),
            text_color=self.colors["muted"],
            anchor="w"
        )

        # posicionar canal
        self.channel_label.grid(
            row=2,
            column=1,
            padx=(0, 22),
            pady=4,
            sticky="ew"
        )

        # etiqueta de duracion
        self.duration_label = ctk.CTkLabel(
            self.media_frame,
            text="duration   : -",
            font=ctk.CTkFont(
                family="Consolas",
                size=13
            ),
            text_color=self.colors["muted"],
            anchor="w"
        )

        # posicionar duracion
        self.duration_label.grid(
            row=3,
            column=1,
            padx=(0, 22),
            pady=4,
            sticky="ew"
        )

        # etiqueta de formatos
        self.format_count_label = ctk.CTkLabel(
            self.media_frame,
            text="formats    : -",
            font=ctk.CTkFont(
                family="Consolas",
                size=13
            ),
            text_color=self.colors["muted"],
            anchor="w"
        )

        # posicionar cantidad de formatos
        self.format_count_label.grid(
            row=4,
            column=1,
            padx=(0, 22),
            pady=4,
            sticky="ew"
        )

        # etiqueta tecnica
        self.media_ready_label = ctk.CTkLabel(
            self.media_frame,
            text="> waiting for source",
            font=ctk.CTkFont(
                family="Consolas",
                size=13
            ),
            text_color=self.colors["warning"],
            anchor="w"
        )

        # posicionar etiqueta tecnica
        self.media_ready_label.grid(
            row=5,
            column=1,
            padx=(0, 22),
            pady=(12, 22),
            sticky="ew"
        )

    def create_output_section(self) -> None:
        """
        crear la seccion de configuracion de salida
        """

        # contenedor de configuracion
        output_frame = self.create_section_frame(
            row=2
        )

        # titulo de la seccion
        output_title = self.create_section_title(
            output_frame,
            "# output_configuration"
        )

        # posicionar titulo
        output_title.grid(
            row=0,
            column=0,
            columnspan=4,
            padx=22,
            pady=(18, 14),
            sticky="w"
        )

        # etiqueta del tipo
        type_label = self.create_field_label(
            output_frame,
            "output_mode"
        )

        # posicionar etiqueta
        type_label.grid(
            row=1,
            column=0,
            padx=(22, 10),
            pady=(0, 6),
            sticky="w"
        )

        # etiqueta de calidad
        quality_label = self.create_field_label(
            output_frame,
            "video_quality"
        )

        # posicionar etiqueta
        quality_label.grid(
            row=1,
            column=1,
            padx=10,
            pady=(0, 6),
            sticky="w"
        )

        # selector del tipo de descarga
        self.download_type_menu = ctk.CTkOptionMenu(
            output_frame,
            values=[
                "video mp4",
                "audio mp3",
                "miniatura"
            ],
            command=self.change_download_type,
            font=ctk.CTkFont(
                family="Consolas",
                size=13
            ),
            dropdown_font=ctk.CTkFont(
                family="Consolas",
                size=13
            ),
            fg_color=self.colors["panel_alt"],
            button_color=self.colors["border"],
            button_hover_color=self.colors["muted"],
            text_color=self.colors["text"],
            corner_radius=5
        )

        # posicionar selector
        self.download_type_menu.grid(
            row=2,
            column=0,
            padx=(22, 10),
            pady=(0, 18),
            sticky="ew"
        )

        # seleccionar opcion inicial
        self.download_type_menu.set(
            "video mp4"
        )

        # selector de calidad
        self.quality_menu = ctk.CTkOptionMenu(
            output_frame,
            values=["sin calidades"],
            state="disabled",
            font=ctk.CTkFont(
                family="Consolas",
                size=13
            ),
            dropdown_font=ctk.CTkFont(
                family="Consolas",
                size=13
            ),
            fg_color=self.colors["panel_alt"],
            button_color=self.colors["border"],
            button_hover_color=self.colors["muted"],
            text_color=self.colors["text"],
            corner_radius=5
        )

        # posicionar selector de calidad
        self.quality_menu.grid(
            row=2,
            column=1,
            padx=10,
            pady=(0, 18),
            sticky="ew"
        )

        # etiqueta de descripcion
        description_label = self.create_field_label(
            output_frame,
            "mode_description"
        )

        # posicionar etiqueta
        description_label.grid(
            row=1,
            column=2,
            columnspan=2,
            padx=(10, 22),
            pady=(0, 6),
            sticky="w"
        )

        # descripcion del modo
        self.mode_description_label = ctk.CTkLabel(
            output_frame,
            text="standard h264 video with aac audio",
            font=ctk.CTkFont(
                family="Consolas",
                size=12
            ),
            text_color=self.colors["muted"],
            anchor="w",
            justify="left"
        )

        # posicionar descripcion
        self.mode_description_label.grid(
            row=2,
            column=2,
            columnspan=2,
            padx=(10, 22),
            pady=(0, 18),
            sticky="ew"
        )

        # etiqueta de carpeta
        path_label = self.create_field_label(
            output_frame,
            "output_path"
        )

        # posicionar etiqueta
        path_label.grid(
            row=3,
            column=0,
            columnspan=4,
            padx=22,
            pady=(2, 6),
            sticky="w"
        )

        # campo de carpeta
        self.output_path_entry = ctk.CTkEntry(
            output_frame,
            height=42,
            font=ctk.CTkFont(
                family="Consolas",
                size=12
            ),
            fg_color=self.colors["panel_alt"],
            border_color=self.colors["border"],
            text_color=self.colors["text"],
            corner_radius=5
        )

        # posicionar campo de carpeta
        self.output_path_entry.grid(
            row=4,
            column=0,
            columnspan=3,
            padx=(22, 10),
            pady=(0, 20),
            sticky="ew"
        )

        # insertar carpeta inicial
        self.output_path_entry.insert(
            0,
            str(self.download_directory)
        )

        # boton para buscar carpeta
        browse_button = ctk.CTkButton(
            output_frame,
            text="browse_path",
            width=145,
            height=42,
            command=self.select_output_directory,
            font=ctk.CTkFont(
                family="Consolas",
                size=12,
                weight="bold"
            ),
            fg_color=self.colors["border"],
            hover_color=self.colors["muted"],
            text_color=self.colors["text"],
            corner_radius=5
        )

        # posicionar boton
        browse_button.grid(
            row=4,
            column=3,
            padx=(0, 22),
            pady=(0, 20),
            sticky="e"
        )

        # configurar columnas
        output_frame.grid_columnconfigure(
            0,
            weight=1
        )

        output_frame.grid_columnconfigure(
            1,
            weight=1
        )

        output_frame.grid_columnconfigure(
            2,
            weight=1
        )

        output_frame.grid_columnconfigure(
            3,
            weight=0
        )

    def create_download_section(self) -> None:
        """
        crear la seccion de descarga
        """

        # contenedor de descarga
        download_frame = self.create_section_frame(
            row=3
        )

        # titulo de la seccion
        download_title = self.create_section_title(
            download_frame,
            "# execution"
        )

        # posicionar titulo
        download_title.grid(
            row=0,
            column=0,
            columnspan=2,
            padx=22,
            pady=(18, 14),
            sticky="w"
        )

        # boton de descarga
        self.download_button = ctk.CTkButton(
            download_frame,
            text="download_selected_media",
            height=46,
            command=self.start_download,
            state="disabled",
            font=ctk.CTkFont(
                family="Consolas",
                size=14,
                weight="bold"
            ),
            fg_color=self.colors["accent"],
            hover_color=self.colors["accent_hover"],
            text_color="#0a0c08",
            corner_radius=5
        )

        # posicionar boton de descarga
        self.download_button.grid(
            row=1,
            column=0,
            padx=(22, 10),
            pady=(0, 18),
            sticky="ew"
        )

        # boton para abrir carpeta
        self.open_folder_button = ctk.CTkButton(
            download_frame,
            text="open_output_path",
            height=46,
            command=self.open_output_directory,
            font=ctk.CTkFont(
                family="Consolas",
                size=13,
                weight="bold"
            ),
            fg_color=self.colors["border"],
            hover_color=self.colors["muted"],
            text_color=self.colors["text"],
            corner_radius=5
        )

        # posicionar boton de carpeta
        self.open_folder_button.grid(
            row=1,
            column=1,
            padx=(10, 22),
            pady=(0, 18),
            sticky="ew"
        )

        # barra de progreso
        self.download_progress_bar = ctk.CTkProgressBar(
            download_frame,
            height=11,
            progress_color=self.colors["accent"],
            fg_color=self.colors["panel_alt"],
            corner_radius=2
        )

        # posicionar barra
        self.download_progress_bar.grid(
            row=2,
            column=0,
            columnspan=2,
            padx=22,
            pady=(0, 8),
            sticky="ew"
        )

        # iniciar barra en cero
        self.download_progress_bar.set(
            0
        )

        # etiqueta de porcentaje
        self.progress_label = ctk.CTkLabel(
            download_frame,
            text="0.00% // speed: - // eta: -",
            font=ctk.CTkFont(
                family="Consolas",
                size=12
            ),
            text_color=self.colors["muted"],
            anchor="w"
        )

        # posicionar porcentaje
        self.progress_label.grid(
            row=3,
            column=0,
            columnspan=2,
            padx=22,
            pady=(0, 18),
            sticky="ew"
        )

        # configurar columnas
        download_frame.grid_columnconfigure(
            0,
            weight=1
        )

        download_frame.grid_columnconfigure(
            1,
            weight=1
        )

    def create_console_section(self) -> None:
        """
        crear la consola de estado
        """

        # contenedor de consola
        console_frame = self.create_section_frame(
            row=4
        )

        # titulo de consola
        console_title = self.create_section_title(
            console_frame,
            "# runtime_log"
        )

        # posicionar titulo
        console_title.grid(
            row=0,
            column=0,
            padx=22,
            pady=(18, 10),
            sticky="w"
        )

        # caja de texto de consola
        self.console_text = ctk.CTkTextbox(
            console_frame,
            height=150,
            font=ctk.CTkFont(
                family="Consolas",
                size=12
            ),
            fg_color=self.colors["panel_alt"],
            border_width=1,
            border_color=self.colors["border"],
            text_color=self.colors["text"],
            corner_radius=5,
            activate_scrollbars=True
        )

        # posicionar consola
        self.console_text.grid(
            row=1,
            column=0,
            padx=22,
            pady=(0, 20),
            sticky="ew"
        )

        # bloquear edicion manual
        self.console_text.configure(
            state="disabled"
        )

        # registrar estado inicial
        self.add_log(
            "system initialized"
        )

        self.add_log(
            "waiting for source url"
        )

        # expandir columna
        console_frame.grid_columnconfigure(
            0,
            weight=1
        )

    def create_footer(self) -> None:
        """
        crear el pie de la app
        """

        # contenedor inferior
        footer_frame = ctk.CTkFrame(
            self,
            height=38,
            corner_radius=0,
            fg_color=self.colors["panel"]
        )

        # posicionar pie
        footer_frame.grid(
            row=2,
            column=0,
            sticky="ew"
        )

        # expandir columna
        footer_frame.grid_columnconfigure(
            0,
            weight=1
        )

        # etiqueta de tecnologias
        footer_label = ctk.CTkLabel(
            footer_frame,
            text="python // customtkinter // yt-dlp // ffmpeg",
            font=ctk.CTkFont(
                family="Consolas",
                size=11
            ),
            text_color=self.colors["muted"]
        )

        # posicionar etiqueta
        footer_label.grid(
            row=0,
            column=0,
            padx=24,
            pady=10,
            sticky="w"
        )

        # indicador inferior
        self.footer_status_label = ctk.CTkLabel(
            footer_frame,
            text="ready |",
            font=ctk.CTkFont(
                family="Consolas",
                size=11,
                weight="bold"
            ),
            text_color=self.colors["accent"]
        )

        # posicionar indicador inferior
        self.footer_status_label.grid(
            row=0,
            column=1,
            padx=24,
            pady=10,
            sticky="e"
        )

    def create_section_frame(
        self,
        row: int
    ) -> ctk.CTkFrame:
        """
        crear un panel de seccion
        """

        # crear contenedor
        section_frame = ctk.CTkFrame(
            self.main_container,
            corner_radius=5,
            fg_color=self.colors["panel"],
            border_width=1,
            border_color=self.colors["border"]
        )

        # posicionar contenedor
        section_frame.grid(
            row=row,
            column=0,
            pady=(0, 16),
            sticky="ew"
        )

        return section_frame

    def create_section_title(
        self,
        parent: ctk.CTkFrame,
        text: str
    ) -> ctk.CTkLabel:
        """
        crear un titulo de seccion
        """

        return ctk.CTkLabel(
            parent,
            text=text,
            font=ctk.CTkFont(
                family="Consolas",
                size=14,
                weight="bold"
            ),
            text_color=self.colors["accent"]
        )

    def create_field_label(
        self,
        parent: ctk.CTkFrame,
        text: str
    ) -> ctk.CTkLabel:
        """
        crear una etiqueta de campo
        """

        return ctk.CTkLabel(
            parent,
            text=text,
            font=ctk.CTkFont(
                family="Consolas",
                size=12,
                weight="bold"
            ),
            text_color=self.colors["muted"]
        )

    def analyze_url(self) -> None:
        """
        validar el enlace e iniciar su analisis
        """

        # evitar analizar durante una descarga
        if self.is_downloading:
            self.show_error(
                "wait until the current download finishes"
            )
            return

        # cancelar un analisis anterior
        if self.is_analyzing:
            self.cancel_analysis_process(
                log_message="previous metadata process cancelled"
            )

        # obtener el enlace
        url = self.url_entry.get().strip()

        # comprobar campo vacio
        if not url:
            self.show_error(
                "source url is empty"
            )
            return

        # comprobar enlace de youtube
        if "youtube.com" not in url and "youtu.be" not in url:
            self.show_error(
                "source does not look like a youtube url"
            )
            return

        # crear identificador para esta solicitud
        self.analysis_request_id += 1
        request_id = self.analysis_request_id

        # preparar interfaz
        self.start_analysis_loading()

        # crear archivo temporal para el resultado
        result_file = tempfile.NamedTemporaryFile(
            prefix="voidloader_metadata_",
            suffix=".json",
            delete=False
        )

        result_file.close()

        self.analysis_result_path = Path(
            result_file.name
        )

        # construir comando del proceso aislado
        command = [
            sys.executable,
            "-m",
            "app.video_info_worker",
            url,
            str(self.analysis_result_path)
        ]

        # ocultar consola adicional en windows
        creation_flags = 0

        if os.name == "nt":
            creation_flags = subprocess.CREATE_NO_WINDOW

        try:
            # iniciar proceso de metadatos sin usar pipes
            self.analysis_process = subprocess.Popen(
                command,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creation_flags
            )

        except OSError as error:
            # eliminar archivo temporal
            self.cleanup_analysis_result_file()

            # finalizar cuando el proceso no pueda iniciar
            self.finish_analysis_with_error(
                f"could not start metadata worker: {error}",
                request_id
            )
            return

        # programar revision del proceso
        self.analysis_poll_job = self.after(
            100,
            self.poll_analysis_process,
            request_id
        )

        # programar limite real del proceso
        self.analysis_timeout_job = self.after(
            self.analysis_timeout_ms,
            self.handle_analysis_timeout,
            request_id
        )

    def start_analysis_loading(self) -> None:
        """
        preparar la interfaz para el analisis
        """

        # activar estado de analisis
        self.is_analyzing = True

        # desactivar boton
        self.analyze_button.configure(
            state="disabled",
            text="fetching_metadata..."
        )

        # actualizar estados
        self.set_app_status(
            "working",
            self.colors["warning"]
        )

        self.media_ready_label.configure(
            text="> fetching metadata",
            text_color=self.colors["warning"]
        )

        # limpiar informacion anterior
        self.clear_video_info()

        # registrar proceso
        self.add_log(
            "metadata process started"
        )

    def poll_analysis_process(
        self,
        request_id: int
    ) -> None:
        """
        revisar el proceso de metadatos
        """

        # ignorar solicitudes antiguas
        if request_id != self.analysis_request_id:
            return

        # comprobar que exista un proceso
        if self.analysis_process is None:
            return

        # continuar esperando mientras siga activo
        if self.analysis_process.poll() is None:
            self.analysis_poll_job = self.after(
                100,
                self.poll_analysis_process,
                request_id
            )
            return

        # guardar codigo antes de limpiar
        return_code = self.analysis_process.returncode

        # limpiar proceso y temporizadores
        self.analysis_process = None
        self.cancel_analysis_jobs()

        # comprobar archivo temporal
        if (
            self.analysis_result_path is None
            or not self.analysis_result_path.exists()
        ):
            self.finish_analysis_with_error(
                "metadata worker returned no data",
                request_id
            )
            return

        try:
            # leer respuesta desde archivo
            result_text = self.analysis_result_path.read_text(
                encoding="utf-8"
            )

            # convertir respuesta json
            result = json.loads(
                result_text
            )

        except (OSError, json.JSONDecodeError) as error:
            self.cleanup_analysis_result_file()

            self.finish_analysis_with_error(
                f"invalid metadata response: {error}",
                request_id
            )
            return

        # eliminar archivo temporal
        self.cleanup_analysis_result_file()

        # mostrar error enviado por el worker
        if return_code != 0 or not result.get("ok"):
            self.finish_analysis_with_error(
                result.get(
                    "error",
                    "metadata worker failed"
                ),
                request_id
            )
            return

        # obtener datos organizados
        video_data = result.get(
            "data"
        )

        if not isinstance(video_data, dict):
            self.finish_analysis_with_error(
                "metadata worker returned invalid data",
                request_id
            )
            return

        # mostrar metadatos inmediatamente
        self.show_video_info(
            video_data,
            request_id
        )

        # cargar miniatura como proceso independiente
        self.start_thumbnail_loading(
            video_data.get("thumbnail"),
            request_id
        )

    def cleanup_analysis_result_file(
        self
    ) -> None:
        """
        eliminar el archivo temporal de metadatos
        """

        # salir cuando no exista ruta
        if self.analysis_result_path is None:
            return

        try:
            # eliminar archivo temporal
            self.analysis_result_path.unlink(
                missing_ok=True
            )

        except OSError:
            pass

        # limpiar referencia
        self.analysis_result_path = None

    def cancel_analysis_jobs(self) -> None:
        """
        cancelar temporizadores del analisis
        """

        # cancelar revision del proceso
        if self.analysis_poll_job is not None:
            try:
                self.after_cancel(
                    self.analysis_poll_job
                )
            except Exception:
                pass

            self.analysis_poll_job = None

        # cancelar limite del proceso
        if self.analysis_timeout_job is not None:
            try:
                self.after_cancel(
                    self.analysis_timeout_job
                )
            except Exception:
                pass

            self.analysis_timeout_job = None

    def cancel_analysis_process(
        self,
        log_message: str | None = None
    ) -> None:
        """
        terminar el proceso de metadatos
        """

        # cancelar temporizadores
        self.cancel_analysis_jobs()

        # terminar proceso activo
        if self.analysis_process is not None:
            if self.analysis_process.poll() is None:
                try:
                    self.analysis_process.kill()
                except OSError:
                    pass

            try:
                self.analysis_process.communicate(
                    timeout=1
                )
            except Exception:
                pass

            self.analysis_process = None

        # eliminar archivo temporal
        self.cleanup_analysis_result_file()

        # desactivar estado
        self.is_analyzing = False

        # registrar cancelacion
        if log_message:
            self.add_log(
                log_message
            )

    def stop_analysis_loading(self) -> None:
        """
        detener el estado de analisis
        """

        # cancelar temporizadores
        self.cancel_analysis_jobs()

        # desactivar estado de analisis
        self.is_analyzing = False

        # reactivar boton
        self.analyze_button.configure(
            state="normal",
            text="analyze_source >"
        )

    def clear_thumbnail(
        self,
        message: str
    ) -> None:
        """
        limpiar la miniatura sin eliminar una imagen activa
        """

        # cambiar primero la imagen visible
        self.thumbnail_label.configure(
            image=self.empty_thumbnail_image,
            text=message,
            compound="center"
        )

        # liberar la miniatura anterior despues del cambio
        self.thumbnail_image = None

    def start_thumbnail_loading(
        self,
        thumbnail_url: str | None,
        request_id: int
    ) -> None:
        """
        iniciar la carga independiente de miniatura
        """

        # mostrar estado de miniatura
        self.clear_thumbnail(
            "[ loading thumbnail ]"
        )

        # salir cuando no exista enlace
        if not thumbnail_url:
            self.clear_thumbnail(
                "[ thumbnail unavailable ]"
            )
            return

        # crear hilo que no modifica tkinter
        thumbnail_thread = threading.Thread(
            target=self.fetch_thumbnail,
            args=(
                thumbnail_url,
                request_id
            ),
            daemon=True
        )

        # iniciar hilo
        thumbnail_thread.start()

        # iniciar revision de la cola
        if self.thumbnail_poll_job is None:
            self.thumbnail_poll_job = self.after(
                100,
                self.poll_thumbnail_queue
            )

    def fetch_thumbnail(
        self,
        thumbnail_url: str,
        request_id: int
    ) -> None:
        """
        descargar miniatura sin modificar tkinter
        """

        try:
            # solicitar imagen
            response = requests.get(
                thumbnail_url,
                timeout=(5, 10)
            )

            # comprobar respuesta
            response.raise_for_status()

            # abrir imagen desde memoria
            thumbnail = Image.open(
                BytesIO(response.content)
            )

            # copiar imagen convertida
            thumbnail = thumbnail.convert(
                "RGB"
            ).copy()

            # enviar resultado a la cola
            self.thumbnail_queue.put(
                (
                    "success",
                    request_id,
                    thumbnail
                )
            )

        except Exception as error:
            # enviar error a la cola
            self.thumbnail_queue.put(
                (
                    "error",
                    request_id,
                    str(error)
                )
            )

    def poll_thumbnail_queue(self) -> None:
        """
        revisar resultados de miniaturas
        """

        # procesar todos los resultados disponibles
        while True:
            try:
                status, request_id, payload = self.thumbnail_queue.get_nowait()

            except queue.Empty:
                break

            # ignorar resultados antiguos
            if request_id != self.analysis_request_id:
                continue

            # mostrar miniatura valida
            if status == "success":
                self.show_thumbnail(
                    payload
                )

                self.add_log(
                    "thumbnail loaded"
                )

            # mostrar error sin bloquear metadatos
            else:
                self.clear_thumbnail(
                    "[ thumbnail unavailable ]"
                )

                self.add_log(
                    f"thumbnail request failed: {payload}"
                )

        # mantener revision mientras exista un analisis o miniatura pendiente
        if self.winfo_exists():
            self.thumbnail_poll_job = self.after(
                100,
                self.poll_thumbnail_queue
            )

    def show_video_info(
        self,
        video_data: dict,
        request_id: int
    ) -> None:
        """
        mostrar la informacion obtenida
        """

        # ignorar respuestas antiguas
        if request_id != self.analysis_request_id:
            return

        # guardar informacion
        self.video_data = video_data

        # mostrar titulo
        self.title_label.configure(
            text=(
                "title      : "
                f"{video_data.get('title', 'unknown title')}"
            )
        )

        # mostrar canal
        self.channel_label.configure(
            text=(
                "channel    : "
                f"{video_data.get('channel', '-')}"
            )
        )

        # mostrar duracion
        self.duration_label.configure(
            text=(
                "duration   : "
                f"{video_data.get('duration_text', '-')}"
            )
        )

        # obtener formatos
        formats = video_data.get(
            "formats",
            []
        )

        # mostrar cantidad de formatos
        self.format_count_label.configure(
            text=(
                "formats    : "
                f"{len(formats)} resolution entries"
            )
        )

        # mostrar calidades
        self.show_formats(
            formats
        )

        # activar descarga
        self.download_button.configure(
            state="normal"
        )

        # detener carga
        self.stop_analysis_loading()

        # actualizar estados
        self.media_ready_label.configure(
            text="> media stream found",
            text_color=self.colors["accent"]
        )

        self.set_app_status(
            "ready",
            self.colors["accent"]
        )

        # registrar resultado
        self.add_log(
            f"source analyzed: {video_data.get('title', '-')}"
        )

        self.add_log(
            f"formats found: {len(formats)}"
        )

    def show_thumbnail(
        self,
        thumbnail: Image.Image | None
    ) -> None:
        """
        mostrar la miniatura
        """

        # mostrar texto cuando no exista imagen
        if thumbnail is None:
            self.clear_thumbnail(
                "[ thumbnail unavailable ]"
            )
            return

        # crear imagen compatible
        self.thumbnail_image = ctk.CTkImage(
            light_image=thumbnail,
            dark_image=thumbnail,
            size=(320, 180)
        )

        # mostrar imagen
        self.thumbnail_label.configure(
            image=self.thumbnail_image,
            text="",
            compound="center"
        )

    def show_formats(
        self,
        formats: list[dict]
    ) -> None:
        """
        mostrar las calidades disponibles
        """

        # comprobar si existen formatos
        if not formats:
            self.quality_menu.configure(
                values=["sin calidades"],
                state="disabled"
            )

            self.quality_menu.set(
                "sin calidades"
            )
            return

        # obtener resoluciones sin repetir
        quality_values = list(
            dict.fromkeys(
                video_format["resolution"]
                for video_format in formats
                if video_format.get("resolution")
            )
        )

        # comprobar que existan resoluciones
        if not quality_values:
            self.quality_menu.configure(
                values=["sin calidades"],
                state="disabled"
            )

            self.quality_menu.set(
                "sin calidades"
            )
            return

        # actualizar selector
        self.quality_menu.configure(
            values=quality_values,
            state="normal"
        )

        # seleccionar mayor calidad
        self.quality_menu.set(
            quality_values[0]
        )

        # aplicar estado segun el modo
        self.change_download_type(
            self.download_type_menu.get()
        )

    def change_download_type(
        self,
        selected_type: str
    ) -> None:
        """
        actualizar la interfaz segun el tipo
        """

        # descripciones de cada modo
        descriptions = {
            "video mp4": "native h264 video with aac audio inside mp4",
            "audio mp3": "audio extraction encoded as mp3 320 kbps",
            "miniatura": "original thumbnail saved as jpg"
        }

        # actualizar descripcion
        self.mode_description_label.configure(
            text=descriptions.get(
                selected_type,
                "unknown output mode"
            )
        )

        # activar calidad para video
        if selected_type == "video mp4":
            if self.video_data and self.video_data.get("formats"):
                self.quality_menu.configure(
                    state="normal"
                )
            else:
                self.quality_menu.configure(
                    state="disabled"
                )

        # desactivar calidad para audio o miniatura
        else:
            self.quality_menu.configure(
                state="disabled"
            )

        # registrar cambio
        self.add_log(
            f"output mode selected: {selected_type}"
        )

    def select_output_directory(self) -> None:
        """
        seleccionar la carpeta de destino
        """

        # abrir selector de carpeta
        selected_directory = filedialog.askdirectory(
            initialdir=str(
                self.download_directory
            )
        )

        # salir si no se selecciona carpeta
        if not selected_directory:
            return

        # guardar carpeta seleccionada
        self.download_directory = Path(
            selected_directory
        )

        # actualizar campo
        self.output_path_entry.delete(
            0,
            "end"
        )

        self.output_path_entry.insert(
            0,
            str(self.download_directory)
        )

        # registrar cambio
        self.add_log(
            f"output path changed: {self.download_directory}"
        )

    def start_download(self) -> None:
        """
        iniciar la descarga seleccionada
        """

        # evitar descargas simultaneas
        if self.is_downloading:
            return

        # comprobar informacion del video
        if self.video_data is None:
            self.show_error(
                "analyze a source before downloading"
            )
            return

        # obtener enlace
        url = self.url_entry.get().strip()

        # obtener tipo seleccionado
        download_type = self.download_type_menu.get()

        # obtener carpeta
        output_directory = self.output_path_entry.get().strip()

        # comprobar carpeta
        if not output_directory:
            self.show_error(
                "output path is empty"
            )
            return

        # obtener altura cuando corresponda
        height = None

        if download_type == "video mp4":
            quality_value = self.quality_menu.get()

            # comprobar calidad
            if not quality_value.endswith("p"):
                self.show_error(
                    "select a valid video quality"
                )
                return

            # convertir calidad a entero
            try:
                height = int(
                    quality_value.removesuffix("p")
                )

            except ValueError:
                self.show_error(
                    "invalid video quality"
                )
                return

        # cancelar reinicio pendiente de la barra
        if self.progress_reset_job is not None:
            self.after_cancel(
                self.progress_reset_job
            )
            self.progress_reset_job = None

        # activar estado de descarga
        self.is_downloading = True

        # preparar controles
        self.download_button.configure(
            state="disabled",
            text="working..."
        )

        self.analyze_button.configure(
            state="disabled"
        )

        self.download_progress_bar.set(
            0
        )

        self.progress_label.configure(
            text="0.00% // speed: - // eta: -"
        )

        # actualizar estado
        self.set_app_status(
            "working",
            self.colors["warning"]
        )

        # registrar inicio
        self.add_log(
            f"download started: {download_type}"
        )

        # crear hilo de descarga
        download_thread = threading.Thread(
            target=self.execute_download,
            args=(
                url,
                output_directory,
                download_type,
                height
            ),
            daemon=True
        )

        # iniciar hilo
        download_thread.start()

    def execute_download(
        self,
        url: str,
        output_directory: str,
        download_type: str,
        height: int | None
    ) -> None:
        """
        ejecutar la descarga desde otro hilo
        """

        try:
            # crear descargador
            downloader = VideoDownloader(
                progress_callback=self.receive_download_progress,
                log_callback=self.receive_download_log
            )

            # ejecutar descarga
            result = downloader.download(
                url=url,
                output_directory=output_directory,
                download_type=download_type,
                height=height,
                thumbnail_url=self.video_data.get(
                    "thumbnail"
                ),
                title=self.video_data.get(
                    "title"
                )
            )

            # finalizar en hilo principal
            self.after(
                0,
                self.finish_download,
                result
            )

        except VideoDownloadError as error:
            # mostrar error controlado
            self.after(
                0,
                self.finish_download_with_error,
                str(error)
            )

        except Exception as error:
            # mostrar error inesperado
            self.after(
                0,
                self.finish_download_with_error,
                f"unexpected download error: {error}"
            )

    def receive_download_log(
        self,
        message: str
    ) -> None:
        """
        recibir mensajes internos del descargador
        """

        # enviar el mensaje al hilo principal
        self.after(
            0,
            self.add_log,
            message
        )

    def receive_download_progress(
        self,
        progress_data: dict
    ) -> None:
        """
        recibir progreso desde el descargador
        """

        # actualizar progreso en hilo principal
        self.after(
            0,
            self.update_download_progress,
            progress_data
        )

    def update_download_progress(
        self,
        progress_data: dict
    ) -> None:
        """
        actualizar la barra de progreso
        """

        # obtener valores
        percentage = float(
            progress_data.get(
                "percentage",
                0.0
            )
        )

        speed = progress_data.get(
            "speed"
        )

        eta = progress_data.get(
            "eta"
        )

        message = progress_data.get(
            "message"
        )

        status = progress_data.get(
            "status",
            "unknown"
        )

        # actualizar barra
        self.download_progress_bar.set(
            percentage / 100
        )

        # formatear velocidad
        speed_text = self.format_speed(
            speed
        )

        # formatear tiempo restante
        eta_text = self.format_eta(
            eta
        )

        # actualizar texto
        self.progress_label.configure(
            text=(
                f"{percentage:05.2f}%"
                f" // speed: {speed_text}"
                f" // eta: {eta_text}"
            )
        )

        # registrar mensajes manuales
        if message:
            self.media_ready_label.configure(
                text=f"> {message}",
                text_color=self.colors["warning"]
            )

            self.add_log(
                message
            )

        # actualizar estado visual
        elif status == "downloading":
            self.media_ready_label.configure(
                text="> downloading media stream",
                text_color=self.colors["warning"]
            )

        elif status == "finished":
            self.media_ready_label.configure(
                text="> stream download finished",
                text_color=self.colors["blue"]
            )

    def finish_download(
        self,
        result: dict
    ) -> None:
        """
        finalizar la descarga correctamente
        """

        # desactivar estado de descarga
        self.is_downloading = False

        # reactivar controles
        self.download_button.configure(
            state="normal",
            text="download_selected_media"
        )

        self.analyze_button.configure(
            state="normal"
        )

        # completar barra
        self.download_progress_bar.set(
            1
        )

        self.progress_label.configure(
            text="100.00% // file written successfully"
        )

        # actualizar estados
        self.media_ready_label.configure(
            text="> file written successfully",
            text_color=self.colors["accent"]
        )

        self.set_app_status(
            "ready",
            self.colors["accent"]
        )

        # registrar resultado
        self.add_log(
            f"file saved: {result.get('file_path', '-')}"
        )

        # reiniciar barra despues de dos segundos
        self.schedule_progress_reset()

    def finish_download_with_error(
        self,
        message: str
    ) -> None:
        """
        finalizar la descarga con error
        """

        # desactivar estado de descarga
        self.is_downloading = False

        # reactivar controles
        self.download_button.configure(
            state="normal",
            text="download_selected_media"
        )

        self.analyze_button.configure(
            state="normal"
        )

        # actualizar estado
        self.set_app_status(
            "error",
            self.colors["error"]
        )

        self.media_ready_label.configure(
            text=f"> {message}",
            text_color=self.colors["error"]
        )

        # registrar error
        self.add_log(
            f"error: {message}"
        )

        # reiniciar barra despues de dos segundos
        self.schedule_progress_reset()

    def schedule_progress_reset(
        self
    ) -> None:
        """
        programar el reinicio de la barra
        """

        # cancelar un reinicio anterior
        if self.progress_reset_job is not None:
            self.after_cancel(
                self.progress_reset_job
            )

        # programar reinicio
        self.progress_reset_job = self.after(
            2000,
            self.reset_download_progress
        )

    def reset_download_progress(
        self
    ) -> None:
        """
        reiniciar la barra de descarga
        """

        # reiniciar barra
        self.download_progress_bar.set(
            0
        )

        # reiniciar texto
        self.progress_label.configure(
            text="0.00% // speed: - // eta: -"
        )

        # limpiar referencia
        self.progress_reset_job = None

    def open_output_directory(self) -> None:
        """
        abrir la carpeta de destino
        """

        # obtener carpeta actual
        directory = Path(
            self.output_path_entry.get().strip()
        )

        # crear carpeta cuando no exista
        directory.mkdir(
            parents=True,
            exist_ok=True
        )

        try:
            # abrir carpeta en windows
            os.startfile(
                str(directory)
            )

        except OSError:
            # informar error
            self.show_error(
                "could not open output path"
            )

    def clear_video_info(self) -> None:
        """
        limpiar la informacion anterior
        """

        # eliminar informacion almacenada
        self.video_data = None

        # limpiar textos
        self.title_label.configure(
            text="title      : fetching..."
        )

        self.channel_label.configure(
            text="channel    : -"
        )

        self.duration_label.configure(
            text="duration   : -"
        )

        self.format_count_label.configure(
            text="formats    : -"
        )

        # limpiar miniatura
        self.clear_thumbnail(
            "[ loading thumbnail ]"
        )

        # desactivar calidad
        self.quality_menu.configure(
            values=["sin calidades"],
            state="disabled"
        )

        self.quality_menu.set(
            "sin calidades"
        )

        # desactivar descarga
        self.download_button.configure(
            state="disabled"
        )

    def finish_analysis_with_error(
        self,
        message: str,
        request_id: int
    ) -> None:
        """
        finalizar el analisis con error
        """

        # ignorar respuestas antiguas
        if request_id != self.analysis_request_id:
            return

        # detener carga
        self.stop_analysis_loading()

        # actualizar estado
        self.set_app_status(
            "error",
            self.colors["error"]
        )

        # mostrar error
        self.show_error(
            message
        )

        # registrar error
        self.add_log(
            f"metadata error: {message}"
        )

    def show_error(
        self,
        message: str
    ) -> None:
        """
        mostrar un mensaje de error
        """

        # mostrar mensaje en seccion de medios
        self.media_ready_label.configure(
            text=f"> error: {message}",
            text_color=self.colors["error"]
        )

        # actualizar estado general
        self.set_app_status(
            "error",
            self.colors["error"]
        )

        # registrar mensaje
        self.add_log(
            f"error: {message}"
        )

    def set_app_status(
        self,
        status: str,
        color: str
    ) -> None:
        """
        actualizar el estado general
        """

        # actualizar encabezado
        self.header_status_label.configure(
            text=f"[ {status} ]",
            text_color=color
        )

        # actualizar pie
        self.footer_status_label.configure(
            text=f"{status} |",
            text_color=color
        )

    def add_log(
        self,
        message: str
    ) -> None:
        """
        agregar una linea a la consola
        """

        # desbloquear consola
        self.console_text.configure(
            state="normal"
        )

        # agregar mensaje
        self.console_text.insert(
            "end",
            f"> {message}\n"
        )

        # mover vista al final
        self.console_text.see(
            "end"
        )

        # bloquear consola
        self.console_text.configure(
            state="disabled"
        )

    def format_speed(
        self,
        speed: int | float | None
    ) -> str:
        """
        convertir la velocidad a texto
        """

        # comprobar valor disponible
        if not speed:
            return "-"

        # convertir a mib por segundo
        speed_mib = speed / (
            1024 * 1024
        )

        # usar kib para velocidades bajas
        if speed_mib < 1:
            speed_kib = speed / 1024
            return f"{speed_kib:.2f} kib/s"

        # devolver velocidad en mib
        return f"{speed_mib:.2f} mib/s"

    def format_eta(
        self,
        eta: int | float | None
    ) -> str:
        """
        convertir el tiempo restante a texto
        """

        # comprobar valor disponible
        if eta is None:
            return "-"

        # convertir a segundos enteros
        total_seconds = int(
            eta
        )

        # calcular minutos
        minutes = total_seconds // 60

        # calcular segundos
        seconds = total_seconds % 60

        # devolver tiempo
        return f"{minutes:02d}:{seconds:02d}"

    def handle_analysis_timeout(
        self,
        request_id: int
    ) -> None:
        """
        terminar un proceso de metadatos bloqueado
        """

        # ignorar solicitudes antiguas
        if request_id != self.analysis_request_id:
            return

        # salir si el analisis ya termino
        if not self.is_analyzing:
            return

        # terminar proceso real
        self.cancel_analysis_process()

        # invalidar cualquier resultado tardio
        self.analysis_request_id += 1

        # reactivar boton
        self.analyze_button.configure(
            state="normal",
            text="analyze_source >"
        )

        # actualizar estado
        self.set_app_status(
            "error",
            self.colors["error"]
        )

        self.media_ready_label.configure(
            text="> metadata process timed out",
            text_color=self.colors["error"]
        )

        # registrar error
        self.add_log(
            "metadata process killed after 30 seconds"
        )

    def close_application(
        self
    ) -> None:
        """
        cerrar procesos y salir
        """

        # terminar proceso de metadatos
        self.cancel_analysis_process()

        # cancelar revision de miniaturas
        if self.thumbnail_poll_job is not None:
            try:
                self.after_cancel(
                    self.thumbnail_poll_job
                )
            except Exception:
                pass

            self.thumbnail_poll_job = None

        # cerrar ventana
        self.destroy()
