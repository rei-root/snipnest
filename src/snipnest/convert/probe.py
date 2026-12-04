"""Свойства файла: что за файл, какого размера и сколько весит.

Читает их ffprobe — той же программой, что и ffmpeg. Если ffprobe недоступен,
приложение не падает: остаётся всё, что известно по расширению.
"""

from __future__ import annotations

import dataclasses
import json
import subprocess
from pathlib import Path

from ..binaries import build_child_env
from .targets import MediaKind, detect_kind

__all__ = ["MediaInfo", "parse_probe_payload", "probe_media"]

#: Кодеки, которыми ffprobe помечает неподвижные картинки.
_IMAGE_CODECS = frozenset({"png", "mjpeg", "gif", "webp", "bmp", "tiff", "ppm"})


@dataclasses.dataclass(frozen=True)
class MediaInfo:
    """Свойства файла, которые показывает конвертер."""

    kind: MediaKind
    width: int = 0
    height: int = 0
    duration: float = 0.0
    size: int = 0
    video_codec: str = ""
    audio_codec: str = ""

    @property
    def dimensions_label(self) -> str:
        """«1920×1080» для картинок и видео, пусто для звука."""
        if self.width <= 0 or self.height <= 0:
            return ""
        return f"{self.width}×{self.height}"

    @property
    def duration_label(self) -> str:
        """Длительность звука и видео: «мм:сс»."""
        if self.duration <= 0:
            return ""
        total = round(self.duration)
        return f"{total // 60}:{total % 60:02d}"


def _as_float(value: object) -> float:
    """Число из строки ffprobe: пустое и мусорное значение — ноль."""
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return 0.0


def _as_int(value: object) -> int:
    """Целое из строки ffprobe: пустое и мусорное значение — ноль."""
    try:
        return int(float(str(value)))
    except (TypeError, ValueError):
        return 0


def parse_probe_payload(payload: str) -> MediaInfo | None:
    """Разобрать вывод ffprobe в JSON. None, если разобрать не удалось."""
    try:
        data = json.loads(payload)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(data, dict):
        return None

    streams = data.get("streams")
    streams = streams if isinstance(streams, list) else []
    container = data.get("format")
    container = container if isinstance(container, dict) else {}

    width = 0
    height = 0
    video_codec = ""
    audio_codec = ""
    for stream in streams:
        if not isinstance(stream, dict):
            continue
        codec_type = str(stream.get("codec_type", ""))
        codec_name = str(stream.get("codec_name", ""))
        if codec_type == "video" and not video_codec:
            video_codec = codec_name
            width = _as_int(stream.get("width"))
            height = _as_int(stream.get("height"))
        elif codec_type == "audio" and not audio_codec:
            audio_codec = codec_name

    kind = MediaKind.VIDEO
    if video_codec and video_codec in _IMAGE_CODECS:
        kind = MediaKind.IMAGE
    elif not video_codec and audio_codec:
        kind = MediaKind.AUDIO

    return MediaInfo(
        kind=kind,
        width=width,
        height=height,
        duration=_as_float(container.get("duration")),
        size=_as_int(container.get("size")),
        video_codec=video_codec,
        audio_codec=audio_codec,
    )


def probe_media(path: Path, ffprobe_path: str | None) -> MediaInfo:
    """Свойства файла. Без ffprobe остаётся то, что известно по расширению."""
    size = 0
    try:
        size = path.stat().st_size
    except OSError:
        size = 0

    fallback_kind = detect_kind(path)
    if ffprobe_path is None:
        return MediaInfo(kind=fallback_kind or MediaKind.IMAGE, size=size)

    try:
        process = subprocess.run(
            [
                ffprobe_path,
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=build_child_env(),
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return MediaInfo(kind=fallback_kind or MediaKind.IMAGE, size=size)

    info = parse_probe_payload(process.stdout or "")
    if info is None:
        return MediaInfo(kind=fallback_kind or MediaKind.IMAGE, size=size)
    return dataclasses.replace(info, size=info.size or size)
