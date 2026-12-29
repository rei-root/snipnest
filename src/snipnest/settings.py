"""Настройки приложения: папки сохранения, токены, форматы.

Пути хранятся в конфиге рядом с другими настройками. Токены — в системном
хранилище (keyring), а не в открытом файле.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import keyring

from .formats import (
    DEFAULT_AUDIO_FORMAT,
    DEFAULT_IMAGE_FORMAT,
    DEFAULT_MUSIC_FORMAT,
    DEFAULT_VIDEO_FORMAT,
)

__all__ = [
    "Settings",
    "DEFAULT_CONVERTER_PARALLEL",
    "DEFAULT_DESTINATION",
    "DEFAULT_MUSIC_DESTINATION",
    "DEFAULT_THEME",
    "DEFAULT_VIDEOS_DESTINATION",
    "DEFAULT_WINDOW_HEIGHT",
    "DEFAULT_WINDOW_POSITION",
    "DEFAULT_WINDOW_WIDTH",
    "KeyringStore",
    "FileSecretStore",
    "CONFIG_DIR",
    "CONFIG_FILE",
    "KEYRING_SERVICE",
    "KEYRING_USERNAME",
    "YANDEX_MUSIC_KEYRING_USERNAME",
    "parse_splitter_sizes",
]

DEFAULT_DESTINATION = Path.home() / "Изображения" / "Pinterest"
DEFAULT_VIDEOS_DESTINATION = Path.home() / "Видео" / "youtube"
DEFAULT_MUSIC_DESTINATION = Path.home() / "Музыка" / "Яндекс.Музыка"

#: Тема по умолчанию: пока владелец не выбрал, приложение следует системе.
DEFAULT_THEME = "system"

#: Размер окна по умолчанию: пока владелец не менял, берём эти.
DEFAULT_WINDOW_WIDTH = 940
DEFAULT_WINDOW_HEIGHT = 700

#: Положение окна по умолчанию: -1 — «не задано», окно откроется по центру.
DEFAULT_WINDOW_POSITION = -1

#: Сколько файлов конвертировать одновременно по умолчанию: по числу ядер.
DEFAULT_CONVERTER_PARALLEL = max(1, os.cpu_count() or 1)

CONFIG_DIR = Path.home() / ".config" / "snipnest"
CONFIG_FILE = CONFIG_DIR / "settings.json"

KEYRING_SERVICE = "snipnest"
KEYRING_USERNAME = "pinterest-token"
YANDEX_MUSIC_KEYRING_USERNAME = "yandex-music-token"


class KeyringStore:
    """Хранение секрета в системном хранилище (libsecret / kwallet)."""

    def __init__(self, service: str = KEYRING_SERVICE, username: str = KEYRING_USERNAME) -> None:
        self._service = service
        self._username = username

    def get(self) -> str | None:
        return keyring.get_password(self._service, self._username)

    def set(self, secret: str) -> None:
        keyring.set_password(self._service, self._username, secret)

    def delete(self) -> None:
        try:
            keyring.delete_password(self._service, self._username)
        except keyring.errors.PasswordDeleteError:
            return


class FileSecretStore:
    """Запасное хранилище: файл с правами 600. Используется, если keyring недоступен."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path or (CONFIG_DIR / "secret")

    def get(self) -> str | None:
        try:
            return self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None

    def set(self, secret: str) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(self._path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(descriptor, secret.encode("utf-8"))
        finally:
            os.close(descriptor)
        os.chmod(self._path, 0o600)

    def delete(self) -> None:
        try:
            self._path.unlink()
        except FileNotFoundError:
            return


def parse_splitter_sizes(text: str) -> list[int]:
    """Пропорции сплиттера из сохранённой строки: «700,200» → [700, 200].

    Мусор в строке пропускается: лучше открыть окно с разумными пропорциями,
    чем не открыть его вовсе.
    """
    parts = [chunk.strip() for chunk in text.split(",")]
    return [int(chunk) for chunk in parts if chunk.isdigit()]


class Settings:
    """Настройки приложения: папка сохранения, пути к бинарникам, токен."""

    def __init__(
        self,
        config_path: Path | None = None,
        secret_store: KeyringStore | FileSecretStore | None = None,
        music_secret_store: KeyringStore | FileSecretStore | None = None,
    ) -> None:
        self._config_path = config_path or CONFIG_FILE
        self._secret_store = secret_store or KeyringStore()
        self._music_secret_store = music_secret_store or KeyringStore(
            username=YANDEX_MUSIC_KEYRING_USERNAME
        )
        self.destination: str = str(DEFAULT_DESTINATION)
        self.videos_destination: str = str(DEFAULT_VIDEOS_DESTINATION)
        self.music_destination: str = str(DEFAULT_MUSIC_DESTINATION)
        self.gallery_dl_path: str = ""
        self.yt_dlp_path: str = ""
        self.cookies_browser: str = ""
        self.cookies_file: str = ""
        self.image_format: str = DEFAULT_IMAGE_FORMAT
        self.video_format: str = DEFAULT_VIDEO_FORMAT
        self.audio_format: str = DEFAULT_AUDIO_FORMAT
        self.music_format: str = DEFAULT_MUSIC_FORMAT
        self.music_name_artist: bool = True
        self.music_name_title: bool = True
        self.music_name_album: bool = False
        self.music_name_track_number: bool = False
        self.music_cover: bool = True
        self.music_lyrics: bool = True
        self.theme: str = DEFAULT_THEME
        self.converter_image_target: str = "jpeg"
        self.converter_audio_target: str = "mp3"
        self.converter_video_target: str = "mp4"
        self.converter_quality: int = 90
        self.converter_crf: int = 23
        self.converter_audio_bitrate: int = 192
        self.converter_scale_mode: str = "asis"
        self.converter_scale_factor: float = 2.0
        self.converter_scale_width: int = 1920
        self.converter_scale_engine: str = "plain"
        self.converter_output_dir: str = ""
        self.converter_parallel: int = DEFAULT_CONVERTER_PARALLEL
        self.window_width: int = DEFAULT_WINDOW_WIDTH
        self.window_height: int = DEFAULT_WINDOW_HEIGHT
        self.window_x: int = DEFAULT_WINDOW_POSITION
        self.window_y: int = DEFAULT_WINDOW_POSITION
        self.splitter_sizes: str = ""
        self.log_expanded: bool = True
        self.load()

    def load(self) -> None:
        """Прочитать настройки из конфига. Отсутствие конфига — не ошибка."""
        try:
            data = json.loads(self._config_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return
        if not isinstance(data, dict):
            return
        destination = data.get("destination")
        if isinstance(destination, str) and destination:
            self.destination = destination
        videos_destination = data.get("videos_destination")
        if isinstance(videos_destination, str) and videos_destination:
            self.videos_destination = videos_destination
        music_destination = data.get("music_destination")
        if isinstance(music_destination, str) and music_destination:
            self.music_destination = music_destination
        gallery_dl_path = data.get("gallery_dl_path")
        if isinstance(gallery_dl_path, str):
            self.gallery_dl_path = gallery_dl_path
        yt_dlp_path = data.get("yt_dlp_path")
        if isinstance(yt_dlp_path, str):
            self.yt_dlp_path = yt_dlp_path
        cookies_browser = data.get("cookies_browser")
        if isinstance(cookies_browser, str):
            self.cookies_browser = cookies_browser
        cookies_file = data.get("cookies_file")
        if isinstance(cookies_file, str):
            self.cookies_file = cookies_file
        image_format = data.get("image_format")
        if isinstance(image_format, str) and image_format:
            self.image_format = image_format
        video_format = data.get("video_format")
        if isinstance(video_format, str) and video_format:
            self.video_format = video_format
        audio_format = data.get("audio_format")
        if isinstance(audio_format, str) and audio_format:
            self.audio_format = audio_format
        music_format = data.get("music_format")
        if isinstance(music_format, str) and music_format:
            self.music_format = music_format
        self._load_music_options(data)
        theme = data.get("theme")
        if isinstance(theme, str) and theme:
            self.theme = theme
        self._load_window_state(data)
        self._load_converter(data)

    def _load_window_state(self, data: dict[str, object]) -> None:
        """Прочитать состояние окна: размер, положение, сплиттер, лог.

        Числа читаются осторожно: в конфиге может лежать строка или мусор —
        такое значение состояние окна не ломает, а просто не применяется.
        """
        for name, low, high in (
            ("window_width", 320, 10000),
            ("window_height", 240, 10000),
            ("window_x", -1, 10000),
            ("window_y", -1, 10000),
        ):
            value = data.get(name)
            if isinstance(value, bool):
                continue
            if isinstance(value, int) and low <= value <= high:
                setattr(self, name, value)
            elif isinstance(value, str) and value.lstrip("-").isdigit():
                number = int(value)
                if low <= number <= high:
                    setattr(self, name, number)
        sizes = data.get("splitter_sizes")
        if isinstance(sizes, str):
            self.splitter_sizes = sizes
        expanded = data.get("log_expanded")
        if isinstance(expanded, bool):
            self.log_expanded = expanded

    def _load_music_options(self, data: dict[str, object]) -> None:
        """Прочитать настройки Яндекс.Музыки: имя файла, обложку и текст песни.

        Галочки читаются по отдельности: значение «не то» не должно ломать
        настройки — молча остаётся то, что стояло.
        """
        for name in (
            "music_name_artist",
            "music_name_title",
            "music_name_album",
            "music_name_track_number",
            "music_cover",
            "music_lyrics",
        ):
            value = data.get(name)
            if isinstance(value, bool):
                setattr(self, name, value)

    def _load_converter(self, data: dict[str, object]) -> None:
        """Прочитать настройки конвертера.

        Числа читаются осторожно: в конфиге может лежать строка или мусор —
        такое значение настройку не ломает, а просто не применяется.
        """
        for name in (
            "converter_image_target",
            "converter_audio_target",
            "converter_video_target",
            "converter_scale_mode",
            "converter_scale_engine",
            "converter_output_dir",
        ):
            value = data.get(name)
            if isinstance(value, str) and value:
                setattr(self, name, value)
        for name, low, high in (
            ("converter_quality", 1, 100),
            ("converter_crf", 0, 51),
            ("converter_audio_bitrate", 32, 320),
            ("converter_scale_width", 16, 16384),
            ("converter_parallel", 1, 64),
        ):
            value = data.get(name)
            if isinstance(value, bool):
                continue
            if isinstance(value, int) and low <= value <= high:
                setattr(self, name, value)
            elif isinstance(value, str) and value.isdigit():
                number = int(value)
                if low <= number <= high:
                    setattr(self, name, number)
        factor = data.get("converter_scale_factor")
        if (
            isinstance(factor, (int, float))
            and not isinstance(factor, bool)
            and 1.0 <= float(factor) <= 10.0
        ):
            self.converter_scale_factor = float(factor)

    def save(self) -> None:
        """Записать настройки в конфиг."""
        self._config_path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "destination": self.destination,
            "videos_destination": self.videos_destination,
            "music_destination": self.music_destination,
            "gallery_dl_path": self.gallery_dl_path,
            "yt_dlp_path": self.yt_dlp_path,
            "cookies_browser": self.cookies_browser,
            "cookies_file": self.cookies_file,
            "image_format": self.image_format,
            "video_format": self.video_format,
            "audio_format": self.audio_format,
            "music_format": self.music_format,
            "music_name_artist": self.music_name_artist,
            "music_name_title": self.music_name_title,
            "music_name_album": self.music_name_album,
            "music_name_track_number": self.music_name_track_number,
            "music_cover": self.music_cover,
            "music_lyrics": self.music_lyrics,
            "theme": self.theme,
            "converter_image_target": self.converter_image_target,
            "converter_audio_target": self.converter_audio_target,
            "converter_video_target": self.converter_video_target,
            "converter_quality": self.converter_quality,
            "converter_crf": self.converter_crf,
            "converter_audio_bitrate": self.converter_audio_bitrate,
            "converter_scale_mode": self.converter_scale_mode,
            "converter_scale_factor": self.converter_scale_factor,
            "converter_scale_width": self.converter_scale_width,
            "converter_scale_engine": self.converter_scale_engine,
            "converter_output_dir": self.converter_output_dir,
            "converter_parallel": self.converter_parallel,
            "window_width": self.window_width,
            "window_height": self.window_height,
            "window_x": self.window_x,
            "window_y": self.window_y,
            "splitter_sizes": self.splitter_sizes,
            "log_expanded": self.log_expanded,
        }
        self._config_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    @property
    def token(self) -> str | None:
        """Токен Pinterest из системного хранилища."""
        try:
            return self._secret_store.get()
        except Exception:
            return None

    def set_token(self, token: str) -> None:
        """Сохранить токен Pinterest в системном хранилище."""
        try:
            self._secret_store.set(token)
        except Exception:
            fallback = FileSecretStore(self._config_path.parent / "secret")
            fallback.set(token)
            self._secret_store = fallback

    def clear_token(self) -> None:
        """Удалить токен Pinterest."""
        try:
            self._secret_store.delete()
        except Exception:
            return

    @property
    def yandex_music_token(self) -> str | None:
        """Токен Яндекс.Музыки из системного хранилища.

        Если системного хранилища нет, токен лежит рядом с настройками в
        файле с правами 0600 — как это сделано для токена Pinterest.
        """
        try:
            value = self._music_secret_store.get()
        except Exception:
            value = None
        if value:
            return value
        return FileSecretStore(self._config_path.parent / "secret-music").get()

    def set_yandex_music_token(self, token: str) -> None:
        """Сохранить токен Яндекс.Музыки."""
        try:
            self._music_secret_store.set(token)
        except Exception:
            fallback = FileSecretStore(self._config_path.parent / "secret-music")
            fallback.set(token)
            self._music_secret_store = fallback

    def clear_yandex_music_token(self) -> None:
        """Удалить токен Яндекс.Музыки."""
        try:
            self._music_secret_store.delete()
        except Exception:
            return
