"""Именованные наборы параметров конвертации.

Набор — это то, что владелец говорит «хочу как обычно»: «WebP, качество 80»
или «MP3, 192 кбит/с». Список виден в панели параметров, выбор применяет
набор целиком.
"""

from __future__ import annotations

import dataclasses

from ..convert.targets import MediaKind

__all__ = ["Preset", "PRESETS"]


@dataclasses.dataclass(frozen=True)
class Preset:
    """Набор параметров под именем."""

    id: str
    title: str
    kind: MediaKind
    target: str
    quality: int | None = None
    crf: int | None = None
    bitrate: int | None = None


PRESETS: tuple[Preset, ...] = (
    Preset(
        id="webp-80",
        title="WebP, качество 80",
        kind=MediaKind.IMAGE,
        target="webp",
        quality=80,
    ),
    Preset(
        id="jpeg-90",
        title="JPEG, качество 90",
        kind=MediaKind.IMAGE,
        target="jpeg",
        quality=90,
    ),
    Preset(id="png", title="PNG без потерь", kind=MediaKind.IMAGE, target="png"),
    Preset(
        id="mp3-192",
        title="MP3, 192 кбит/с",
        kind=MediaKind.AUDIO,
        target="mp3",
        bitrate=192,
    ),
    Preset(id="flac", title="FLAC без потерь", kind=MediaKind.AUDIO, target="flac"),
    Preset(id="mp4-23", title="MP4, CRF 23", kind=MediaKind.VIDEO, target="mp4", crf=23),
    Preset(id="webm-23", title="WebM, CRF 23", kind=MediaKind.VIDEO, target="webm", crf=23),
)


def preset_by_id(preset_id: str) -> Preset | None:
    """Набор по идентификатору или None, если такого нет."""
    for preset in PRESETS:
        if preset.id == preset_id:
            return preset
    return None
