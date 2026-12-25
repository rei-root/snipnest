"""Исполнитель загрузки для Яндекс.Музыки.

Раскладывает треки по папкам, собирает имя файла из отмеченных владельцем
частей, пишет теги и, если владелец выбрал формат, перекодирует файл через
ffmpeg.

Правило раскладки — как у Pinterest: одиночный трек лежит прямо в выбранной
папке, альбом и плейлист — в подпапке с названием.
"""

from __future__ import annotations

import dataclasses
import re
import subprocess
import threading
from collections.abc import Callable
from pathlib import Path

from .binaries import find_ffmpeg
from .downloader import DownloadEvent, DownloadEventKind, DownloadResult
from .formats import AudioFormat
from .music_tags import write_tags
from .yandex_music import (
    AudioSource,
    Collection,
    TrackInfo,
    YandexMusicError,
    YandexMusicLink,
    parse_yandex_music_link,
)
from .yandex_music_client import YandexMusicClient

__all__ = ["MusicNameOptions", "YandexMusicRunner"]

#: Знаки, которые нельзя оставлять в имени файла.
_ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

#: Кодек ffmpeg для каждого формата, в который переводится трек.
_FFMPEG_CODECS: dict[str, tuple[str, ...]] = {
    "mp3": ("-c:a", "libmp3lame", "-b:a", "192k"),
    "m4a": ("-c:a", "aac", "-b:a", "192k"),
    "opus": ("-c:a", "libopus", "-b:a", "160k"),
    "flac": ("-c:a", "flac"),
    "wav": ("-c:a", "pcm_s16le"),
}


@dataclasses.dataclass(frozen=True)
class MusicNameOptions:
    """Из каких частей собирается имя файла.

    Каждая часть включается отдельно: владелец сам решает, что писать в
    имени — исполнителя, название трека, альбом или номер трека.
    """

    artist: bool = True
    title: bool = True
    album: bool = False
    track_number: bool = False

    def file_name(self, track: TrackInfo) -> str:
        """Имя файла трека без расширения."""
        parts: list[str] = []
        if self.artist and track.artist:
            parts.append(track.artist)
        if self.title and track.title:
            parts.append(track.title)
        if self.album and track.album:
            parts.append(track.album)
        if self.track_number and track.track_number is not None:
            parts.append(str(track.track_number))
        name = sanitize_name(" - ".join(parts))
        return name or f"track-{track.track_id}"


def sanitize_name(name: str) -> str:
    """Имя без знаков, которые нельзя оставить в файле."""
    cleaned = _ILLEGAL.sub("_", name).strip().rstrip(". ")
    return cleaned[:180]


class YandexMusicRunner:
    """Качает треки, альбомы и плейлисты Яндекс.Музыки."""

    #: Имя исполнителя — оно попадает в сообщение об ошибке.
    name = "Яндекс.Музыка"

    def __init__(
        self,
        *,
        token: str,
        destination: Path,
        client: YandexMusicClient | None = None,
        target_format: AudioFormat | None = None,
        name_options: MusicNameOptions | None = None,
        with_cover: bool = True,
        with_lyrics: bool = True,
        ffmpeg_path: str | None = None,
        on_event: Callable[[DownloadEvent], None] | None = None,
    ) -> None:
        self._token = token
        self._destination = destination
        self._client = client if client is not None else YandexMusicClient(token)
        self._target_format = target_format
        self._name_options = name_options if name_options is not None else MusicNameOptions()
        self._with_cover = with_cover
        self._with_lyrics = with_lyrics
        # ffmpeg нужен только для перекодировки и для FLAC-в-MP4: без него файл
        # остаётся в контейнере, в котором его отдал Яндекс. Пустая строка —
        # «ffmpeg нет вовсе», None — «найти самому».
        found = ffmpeg_path if ffmpeg_path is not None else find_ffmpeg()
        self._ffmpeg_path = found or None
        self._on_event = on_event
        self._collection: Collection | None = None
        self._link: YandexMusicLink | None = None
        self._cancelled = False
        self._lock = threading.Lock()

    # -- исполнитель ---------------------------------------------------------

    def set_event_sink(self, on_event: Callable[[DownloadEvent], None] | None) -> None:
        """Подключить подписчика событий после создания исполнителя."""
        self._on_event = on_event

    def count_files(self, url: str) -> int:
        """Сколько файлов даст ссылка.

        Число узнаётся до загрузки: список треков Яндекс отдаёт сразу, и
        счётчик «скачано X из Y» работает как у Pinterest.
        """
        collection = self._collection_for(url)
        return len(collection.tracks)

    def run(self, url: str) -> DownloadResult:
        """Скачать треки по ссылке и дождаться итога."""
        collection = self._collection_for(url)
        directory = self._target_directory(collection)
        files: list[str] = []
        skipped: list[str] = []
        errors = 0
        total = len(collection.tracks)

        for index, track in enumerate(collection.tracks):
            if self._cancelled:
                break
            try:
                path = self._download_track(track, directory, index, total)
            except YandexMusicError as exc:
                errors += 1
                self._emit(DownloadEvent(DownloadEventKind.ERROR, text=str(exc)))
                continue
            if path is None:
                skipped.append(track.track_id)
                continue
            files.append(path)
            self._emit(DownloadEvent(DownloadEventKind.FILE_DOWNLOADED, path=path))

        return DownloadResult(
            downloaded=len(files),
            skipped=len(skipped),
            errors=errors,
            returncode=1 if errors else 0,
            files=tuple(files),
        )

    def cancel(self) -> bool:
        """Остановить загрузку. True, если остановлена."""
        with self._lock:
            self._cancelled = True
        return True

    # -- внутреннее ----------------------------------------------------------

    def _collection_for(self, url: str) -> Collection:
        """Собрание по ссылке. Спрашивается один раз и запоминается."""
        if self._collection is not None:
            return self._collection
        link = parse_yandex_music_link(url)
        if link is None:
            raise YandexMusicError(
                "ссылка не похожа на ссылку Яндекс.Музыки: "
                "поддерживаются трек, альбом, плейлист и страница артиста"
            )
        if not self._token:
            raise YandexMusicError(
                "токен Яндекс.Музыки не задан: получите его в настройках, раздел "
                "«Яндекс.Музыка», кнопка «Получить токен»"
            )
        self._link = link
        self._collection = self._client.collection(link)
        return self._collection

    def _target_directory(self, collection: Collection) -> Path:
        """Папка, куда лягут файлы: подпапка с названием или сама папка музыки."""
        if not collection.title:
            return self._destination
        folder = sanitize_name(collection.title) or "Яндекс.Музыка"
        return self._destination / folder

    def _download_track(
        self, track: TrackInfo, directory: Path, index: int, total: int
    ) -> str | None:
        """Скачать один трек. None — файл уже был на диске."""
        source = self._client.audio_source(track)
        extension = self._extension_for(source)
        name = self._name_options.file_name(track)
        final_path = directory / f"{name}.{extension}"
        if final_path.exists():
            self._emit(DownloadEvent(DownloadEventKind.FILE_SKIPPED, path=str(final_path)))
            return None

        directory.mkdir(parents=True, exist_ok=True)
        raw_path = directory / f".{name}.part"
        try:
            self._client.download(
                source,
                raw_path,
                on_chunk=lambda size: self._emit_chunk(index, total),
                cancelled=lambda: self._cancelled,
            )
            path = self._finish(raw_path, final_path, source)
        except YandexMusicError:
            # Загрузка сорвалась — временный файл тоже не должен остаться.
            raw_path.unlink(missing_ok=True)
            raise
        self._write_tags(path, track)
        return str(path)

    def _finish(self, raw_path: Path, final_path: Path, source: AudioSource) -> Path:
        """Привести скачанный файл к виду, который ждёт владелец.

        FLAC-в-MP4 пересобирается в нативный flac без перекодирования; если
        выбран другой формат — файл переводится ffmpeg.

        Временный файл убирается в любом случае: в папке остаются только
        готовые файлы, без мусора вида «Название.part».
        """
        try:
            path = self._remux_if_needed(raw_path, final_path, source)
            target = self._target_format
            if target is not None and target.extension:
                converted = final_path.with_suffix(f".{target.extension}")
                self._convert(path, converted, target)
                if converted != path:
                    path.unlink(missing_ok=True)
                path = converted
            elif path != final_path:
                path.replace(final_path)
                path = final_path
            return path
        finally:
            raw_path.unlink(missing_ok=True)

    def _remux_if_needed(self, raw_path: Path, final_path: Path, source: AudioSource) -> Path:
        """FLAC-в-MP4 пересобрать в нативный flac; остальное — как есть.

        Если пересборка не вышла, файл остаётся в контейнере, в котором его
        отдал Яндекс, — и называется по этому контейнеру.
        """
        if source.codec != "flac-mp4":
            return raw_path
        remuxed = self._remux_flac(raw_path, final_path)
        if remuxed != final_path:
            fallback = final_path.with_suffix(".m4a")
            raw_path.replace(fallback)
            return fallback
        return remuxed

    def _extension_for(self, source: AudioSource) -> str:
        """Расширение файла, который получится."""
        if source.codec == "flac":
            return "flac"
        if source.codec == "flac-mp4":
            return "flac" if self._ffmpeg_path else "m4a"
        return source.extension or "mp3"

    def _remux_flac(self, source: Path, target: Path) -> Path:
        """FLAC-в-MP4 → нативный flac: копия потока, без потери качества."""
        if not self._ffmpeg_path:
            return source
        command = [
            self._ffmpeg_path,
            "-y",
            "-hide_banner",
            "-nostdin",
            "-i",
            str(source),
            "-c:a",
            "copy",
            "-f",
            "flac",
            str(target),
        ]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            return source
        return target

    def _convert(self, source: Path, target: Path, target_format: AudioFormat) -> None:
        """Перекодировать трек в выбранный формат через ffmpeg."""
        if not self._ffmpeg_path:
            raise YandexMusicError(
                f"для формата {target_format.extension} нужен ffmpeg, а он не найден"
            )
        codec_args = _FFMPEG_CODECS.get(target_format.extension)
        if codec_args is None:
            raise YandexMusicError(f"формат {target_format.extension} не поддерживается")
        command = [
            self._ffmpeg_path,
            "-y",
            "-hide_banner",
            "-nostdin",
            "-i",
            str(source),
            "-vn",
            "-map",
            "0:a:0",
            *codec_args,
            str(target),
        ]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            message = (result.stderr or "").strip().splitlines()
            detail = message[-1] if message else "неизвестная ошибка"
            raise YandexMusicError(f"ffmpeg не перевёл файл в {target_format.extension}: {detail}")

    def _write_tags(self, path: Path, track: TrackInfo) -> None:
        """Записать теги, обложку и текст песни."""
        cover = None
        if self._with_cover and track.cover_uri:
            cover = self._client.cover(track.cover_uri)
        lyrics = ""
        if self._with_lyrics:
            lyrics = self._client.lyrics(track.track_id)
        try:
            write_tags(path, track, cover=cover, lyrics=lyrics)
        except Exception as exc:  # noqa: BLE001 — файл уже на диске
            self._emit(DownloadEvent(DownloadEventKind.LOG, text=f"теги не записаны: {exc}"))

    def _emit_chunk(self, index: int, total: int) -> None:
        """Сообщить о ходе загрузки: доля готовых треков."""
        percent = (index * 100.0) / max(1, total)
        self._emit(DownloadEvent(DownloadEventKind.PROGRESS, percent=percent))

    def _emit(self, event: DownloadEvent) -> None:
        """Отдать событие подписчику."""
        if self._on_event is not None:
            self._on_event(event)
