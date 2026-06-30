import os
import time
from typing import Callable

from yt_dlp import YoutubeDL

from .config import get_ffmpeg_location, VALID_MEDIA_EXTENSIONS
from .utils import get_media_files, detect_new_file, ensure_dir


ProgressHook = Callable[[dict], None]


class DownloaderEngine:
    """
    Capa encargada solo de descargar y convertir.
    No sabe nada de la interfaz gráfica.

    v4:
    - Ya NO separa YouTube/SoundCloud en subcarpetas.
    - Descarga todo directamente en la carpeta seleccionada por el usuario.
    - Intenta resolver el archivo actual de forma robusta para reproductor/análisis.
    """

    @staticmethod
    def validate_url(platform: str, url: str) -> bool:
        url_lower = url.lower()

        if platform == "YouTube":
            return any(domain in url_lower for domain in [
                "youtube.com",
                "youtu.be",
                "music.youtube.com"
            ])

        if platform == "SoundCloud":
            return any(domain in url_lower for domain in [
                "soundcloud.com",
                "on.soundcloud.com"
            ])

        return False

    @staticmethod
    def build_ydl_options(
        platform: str,
        output_template: str,
        selected_format: str,
        progress_hook: ProgressHook,
    ) -> dict:
        common_opts = {
            "outtmpl": output_template,
            "noplaylist": True,
            "progress_hooks": [progress_hook],
            "postprocessor_hooks": [progress_hook],
            "windowsfilenames": True,
            "ignoreerrors": False,
            "retries": 5,
            "fragment_retries": 5,
            "continuedl": True,
            "quiet": False,
            "no_warnings": False,
        }

        ffmpeg_location = get_ffmpeg_location()
        if ffmpeg_location:
            common_opts["ffmpeg_location"] = ffmpeg_location

        if platform == "SoundCloud":
            common_opts["http_headers"] = {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                ),
                "Referer": "https://soundcloud.com/",
            }

        if selected_format == "MP4":
            return {
                **common_opts,
                "format": "bv*+ba/b",
                "merge_output_format": "mp4",
            }

        if selected_format == "Mejor audio original":
            return {
                **common_opts,
                "format": "bestaudio/best",
            }

        if selected_format == "MP3 320":
            return {
                **common_opts,
                "format": "bestaudio/best",
                "postprocessors": [
                    {
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": "mp3",
                        "preferredquality": "320",
                    }
                ],
            }

        audio_format = selected_format.lower()

        return {
            **common_opts,
            "format": "bestaudio/best",
            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": audio_format,
                    "preferredquality": "0",
                }
            ],
        }

    def download(
        self,
        platform: str,
        url: str,
        selected_format: str,
        output_folder: str,
        progress_hook: ProgressHook,
    ) -> tuple[str | None, str]:
        output_path = output_folder
        ensure_dir(output_path)

        start_time = time.time()
        before_files = get_media_files(output_path)

        output_template = os.path.join(
            output_path,
            "%(title).180s.%(ext)s"
        )

        ydl_opts = self.build_ydl_options(
            platform=platform,
            output_template=output_template,
            selected_format=selected_format,
            progress_hook=progress_hook,
        )

        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)

            if info and info.get("_type") == "playlist":
                entries = [entry for entry in info.get("entries", []) if entry]
                info = entries[0] if entries else info

            downloaded_file = self.resolve_downloaded_file(
                ydl=ydl,
                info=info,
                selected_format=selected_format,
                output_path=output_path,
                start_time=start_time,
                before_files=before_files,
            )

        return downloaded_file, output_path

    def resolve_downloaded_file(
        self,
        ydl: YoutubeDL,
        info: dict | None,
        selected_format: str,
        output_path: str,
        start_time: float,
        before_files: dict[str, float],
    ) -> str | None:
        candidates = []

        if info:
            requested_downloads = info.get("requested_downloads") or []
            for item in requested_downloads:
                for key in ["filepath", "filename", "final_filepath"]:
                    value = item.get(key)
                    if value and isinstance(value, str):
                        candidates.append(value)

            for key in ["filepath", "filename", "_filename"]:
                value = info.get(key)
                if value and isinstance(value, str):
                    candidates.append(value)

            try:
                prepared = ydl.prepare_filename(info)
                if prepared:
                    candidates.append(prepared)
                    root, old_ext = os.path.splitext(prepared)

                    for ext in self.get_possible_final_extensions(selected_format, old_ext):
                        candidates.append(root + ext)
            except Exception:
                pass

        for candidate in candidates:
            if candidate and os.path.exists(candidate) and os.path.isfile(candidate):
                if candidate.lower().endswith(VALID_MEDIA_EXTENSIONS):
                    return candidate

        recent_files = self.get_files_modified_after(
            folder=output_path,
            timestamp=start_time - 3
        )

        if recent_files:
            return max(recent_files, key=lambda path: os.path.getmtime(path))

        after_files = get_media_files(output_path)
        new_file = detect_new_file(before_files, after_files)

        if new_file and os.path.getmtime(new_file) >= start_time - 3:
            return new_file

        return None

    @staticmethod
    def get_possible_final_extensions(selected_format: str, old_ext: str) -> list[str]:
        selected = selected_format.lower()

        if selected_format == "MP4":
            return [".mp4"]

        if selected_format == "Mejor audio original":
            return [old_ext]

        if selected == "mp3 320":
            return [".mp3"]

        if selected in ["m4a", "wav", "flac"]:
            return [f".{selected}"]

        return [old_ext]

    @staticmethod
    def get_files_modified_after(folder: str, timestamp: float) -> list[str]:
        if not os.path.exists(folder):
            return []

        recent = []

        for filename in os.listdir(folder):
            path = os.path.join(folder, filename)

            if not os.path.isfile(path):
                continue

            if not filename.lower().endswith(VALID_MEDIA_EXTENSIONS):
                continue

            try:
                if os.path.getmtime(path) >= timestamp:
                    recent.append(path)
            except OSError:
                pass

        return recent
