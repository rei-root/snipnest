"""Целевые форматы конвертера: во что приложение умеет переводить файлы.

Каталог один на три типа файлов: фото, звук и видео. У формата есть
расширение (имя файла на диске) и ключи ffmpeg; картинки приложение переводит
само, средствами Qt, — им нужен ещё и формат Qt.
"""

from __future__ import annotations

import dataclasses
import enum
from pathlib import Path

__all__ = [
    "AUDIO_EXTENSIONS",
    "AUDIO_TARGETS",
    "IMAGE_EXTENSIONS",
    "IMAGE_TARGETS",
    "VIDEO_EXTENSIONS",
    "VIDEO_TARGETS",
    "MediaKind",
    "TargetFormat",
    "detect_kind",
    "extension_of",
    "target_by_id",
    "targets_for",
]


class MediaKind(enum.Enum):
    """Тип файла: фото, звук или видео."""

    IMAGE = "image"
    AUDIO = "audio"
    VIDEO = "video"


@dataclasses.dataclass(frozen=True)
class TargetFormat:
    """Формат, в который переводится файл.

    ``video_args`` — ключи ffmpeg для видеоряда и для картинок (кадр из
    видео, анимированный GIF); ``audio_args`` — ключи ffmpeg для звука;
    ``qt_format`` — имя формата для Qt: картинки приложение переводит само.
    """

    id: str
    title: str
    extension: str
    kind: MediaKind
    video_args: tuple[str, ...] = ()
    audio_args: tuple[str, ...] = ()
    qt_format: str = ""
    ffmpeg_codec: str = ""
    lossless: bool = False
    animated: bool = False


IMAGE_TARGETS: tuple[TargetFormat, ...] = (
    TargetFormat(
        "jpeg",
        "JPEG (.jpg)",
        "jpg",
        MediaKind.IMAGE,
        qt_format="JPEG",
        ffmpeg_codec="mjpeg",
    ),
    TargetFormat(
        "png",
        "PNG (.png)",
        "png",
        MediaKind.IMAGE,
        qt_format="PNG",
        ffmpeg_codec="png",
    ),
    TargetFormat(
        "webp",
        "WebP (.webp)",
        "webp",
        MediaKind.IMAGE,
        qt_format="WEBP",
        ffmpeg_codec="libwebp",
        animated=True,
    ),
    TargetFormat(
        "bmp",
        "BMP (.bmp)",
        "bmp",
        MediaKind.IMAGE,
        qt_format="BMP",
        ffmpeg_codec="bmp",
    ),
    TargetFormat(
        "tiff",
        "TIFF (.tiff)",
        "tiff",
        MediaKind.IMAGE,
        qt_format="TIFF",
        ffmpeg_codec="tiff",
    ),
)

AUDIO_TARGETS: tuple[TargetFormat, ...] = (
    TargetFormat(
        "mp3",
        "MP3 (.mp3)",
        "mp3",
        MediaKind.AUDIO,
        audio_args=("-c:a", "libmp3lame"),
    ),
    TargetFormat(
        "m4a",
        "M4A / AAC (.m4a)",
        "m4a",
        MediaKind.AUDIO,
        audio_args=("-c:a", "aac"),
    ),
    TargetFormat(
        "opus",
        "Opus (.opus)",
        "opus",
        MediaKind.AUDIO,
        audio_args=("-c:a", "libopus"),
    ),
    TargetFormat(
        "flac",
        "FLAC — без потерь (.flac)",
        "flac",
        MediaKind.AUDIO,
        audio_args=("-c:a", "flac"),
        lossless=True,
    ),
    TargetFormat(
        "wav",
        "WAV — без потерь (.wav)",
        "wav",
        MediaKind.AUDIO,
        audio_args=("-c:a", "pcm_s16le"),
        lossless=True,
    ),
    TargetFormat(
        "ogg",
        "OGG Vorbis (.ogg)",
        "ogg",
        MediaKind.AUDIO,
        audio_args=("-c:a", "libvorbis"),
    ),
)

VIDEO_TARGETS: tuple[TargetFormat, ...] = (
    TargetFormat(
        "mp4",
        "MP4 — H.264 + AAC (.mp4)",
        "mp4",
        MediaKind.VIDEO,
        video_args=("-c:v", "libx264", "-pix_fmt", "yuv420p"),
        audio_args=("-c:a", "aac"),
    ),
    TargetFormat(
        "webm",
        "WebM — VP9 + Opus (.webm)",
        "webm",
        MediaKind.VIDEO,
        video_args=("-c:v", "libvpx-vp9", "-pix_fmt", "yuv420p"),
        audio_args=("-c:a", "libopus"),
    ),
    TargetFormat(
        "mkv",
        "MKV — любые кодеки (.mkv)",
        "mkv",
        MediaKind.VIDEO,
        video_args=("-c:v", "libx264", "-pix_fmt", "yuv420p"),
        audio_args=("-c:a", "aac"),
    ),
    TargetFormat(
        "mov",
        "MOV — QuickTime (.mov)",
        "mov",
        MediaKind.VIDEO,
        video_args=("-c:v", "libx264", "-pix_fmt", "yuv420p"),
        audio_args=("-c:a", "aac"),
    ),
    TargetFormat(
        "avi",
        "AVI (.avi)",
        "avi",
        MediaKind.VIDEO,
        video_args=("-c:v", "mpeg4"),
        audio_args=("-c:a", "libmp3lame"),
    ),
)

#: Расширения файлов, которые приложение умеет конвертировать.
IMAGE_EXTENSIONS = frozenset({"jpg", "jpeg", "png", "webp", "bmp", "tif", "tiff", "gif"})
AUDIO_EXTENSIONS = frozenset({"mp3", "m4a", "mp4a", "aac", "opus", "flac", "wav", "ogg", "oga"})
VIDEO_EXTENSIONS = frozenset(
    {"mp4", "m4v", "webm", "mkv", "mov", "avi", "mpg", "mpeg", "ts", "flv", "wmv", "3gp"}
)


def extension_of(path: Path) -> str:
    """Расширение файла без точки, в нижнем регистре."""
    return path.suffix.lower().lstrip(".")


def detect_kind(path: Path) -> MediaKind | None:
    """Тип файла по расширению. None, если расширение знакомое не всем."""
    extension = extension_of(path)
    if extension in IMAGE_EXTENSIONS:
        return MediaKind.IMAGE
    if extension in AUDIO_EXTENSIONS:
        return MediaKind.AUDIO
    if extension in VIDEO_EXTENSIONS:
        return MediaKind.VIDEO
    return None


def targets_for(kind: MediaKind) -> tuple[TargetFormat, ...]:
    """Форматы, в которые можно перевести файл этого типа."""
    if kind is MediaKind.IMAGE:
        return IMAGE_TARGETS
    if kind is MediaKind.AUDIO:
        return AUDIO_TARGETS
    return VIDEO_TARGETS


def target_by_id(format_id: str) -> TargetFormat | None:
    """Формат по идентификатору или None, если такого нет."""
    for target in (*IMAGE_TARGETS, *AUDIO_TARGETS, *VIDEO_TARGETS):
        if target.id == format_id:
            return target
    return None
