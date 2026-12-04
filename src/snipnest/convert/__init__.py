"""Конвертер: перевод файлов между форматами и изменение качества.

Слой не знает про Qt: планы собираются из целей и параметров, команда
ffmpeg — из плана, а интерфейс сам решает, как показать результат.
"""

from __future__ import annotations

from .command import build_ffmpeg_args
from .images import convert_image_file
from .plan import (
    FFMPEG_METADATA_KEYS,
    MEDIA_METADATA_FIELDS,
    PHOTO_METADATA_FIELDS,
    QT_METADATA_KEYS,
    ConversionOptions,
    ConversionPlan,
    ScaleSpec,
    conversion_supported,
    resolve_output_path,
    scaled_dimensions,
    unsupported_reason,
    uses_ffmpeg,
)
from .probe import MediaInfo, parse_probe_payload, probe_media
from .runner import (
    ConversionEvent,
    ConversionEventKind,
    ConversionOutcome,
    ConversionRunner,
    parse_progress_line,
)
from .targets import (
    AUDIO_TARGETS,
    IMAGE_TARGETS,
    VIDEO_TARGETS,
    MediaKind,
    TargetFormat,
    detect_kind,
    target_by_id,
    targets_for,
)

__all__ = [
    "AUDIO_TARGETS",
    "FFMPEG_METADATA_KEYS",
    "IMAGE_TARGETS",
    "MEDIA_METADATA_FIELDS",
    "PHOTO_METADATA_FIELDS",
    "QT_METADATA_KEYS",
    "VIDEO_TARGETS",
    "ConversionEvent",
    "ConversionEventKind",
    "ConversionOptions",
    "ConversionOutcome",
    "ConversionPlan",
    "ConversionRunner",
    "MediaInfo",
    "MediaKind",
    "ScaleSpec",
    "TargetFormat",
    "build_ffmpeg_args",
    "conversion_supported",
    "convert_image_file",
    "detect_kind",
    "parse_probe_payload",
    "parse_progress_line",
    "probe_media",
    "resolve_output_path",
    "scaled_dimensions",
    "target_by_id",
    "targets_for",
    "unsupported_reason",
    "uses_ffmpeg",
]
