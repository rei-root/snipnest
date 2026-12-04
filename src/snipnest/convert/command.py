"""Команда ffmpeg для плана конвертации.

Сборка команды — чистая функция плана: её можно проверить в тестах, не
запуская ffmpeg. Сам запуск — в модуле runner.
"""

from __future__ import annotations

from .plan import (
    FFMPEG_METADATA_KEYS,
    ConversionPlan,
    image_encoder_args,
    scaled_dimensions,
    video_quality_args,
)
from .targets import MediaKind

__all__ = ["build_ffmpeg_args"]


def build_ffmpeg_args(plan: ConversionPlan, ffmpeg_path: str) -> list[str]:
    """Команда ffmpeg, которая переводит файл по плану."""
    target = plan.target
    options = plan.options
    args = [ffmpeg_path, "-y", "-hide_banner", "-nostdin", "-i", str(plan.source)]

    if target.kind is MediaKind.AUDIO:
        args.extend(["-vn", "-map", "0:a:0"])
        args.extend(target.audio_args)
        if not target.lossless:
            args.extend(["-b:a", f"{options.audio_bitrate}k"])
        args.extend(
            _audio_filters(options.sample_rate, options.volume_db, options.normalize_loudness),
        )
    elif target.kind is MediaKind.IMAGE:
        args.extend(_image_source_args(plan))
        args.extend(image_encoder_args(target, options.quality))
        args.extend(_scale_args(plan))
    else:
        args.extend(target.video_args)
        args.extend(video_quality_args(target, options.crf, options.quality))
        args.extend(target.audio_args)
        if not target.lossless:
            args.extend(["-b:a", f"{options.audio_bitrate}k"])
        args.extend(
            _audio_filters(options.sample_rate, options.volume_db, options.normalize_loudness),
        )
        args.extend(_scale_args(plan))

    for key, value in options.metadata.items():
        ffmpeg_key = FFMPEG_METADATA_KEYS.get(key)
        if ffmpeg_key is None or not value.strip():
            continue
        args.extend(["-metadata", f"{ffmpeg_key}={value.strip()}"])

    args.append(str(plan.output))
    return args


def _image_source_args(plan: ConversionPlan) -> list[str]:
    """Что взять из источника, когда цель — картинка.

    Из видео берётся один кадр; из анимированного GIF — все кадры, если цель
    умеет анимацию, иначе первый кадр.
    """
    target = plan.target
    if plan.source_kind is MediaKind.VIDEO:
        return ["-map", "0:v:0", "-an", "-frames:v", "1"]
    if target.animated:
        return []
    return ["-frames:v", "1"]


def _scale_args(plan: ConversionPlan) -> list[str]:
    """Фильтр изменения размера, если размер задан."""
    size = scaled_dimensions(plan)
    if size is None:
        return []
    width, height = size
    return ["-vf", f"scale={width}:{height}:flags=lanczos"]


def _audio_filters(sample_rate: int, volume_db: float, normalize_loudness: bool) -> list[str]:
    """Фильтры звука: частота дискретизации, громкость, нормализация."""
    filters: list[str] = []
    if normalize_loudness:
        filters.append("loudnorm=I=-16:TP=-1.5:LRA=11")
    if abs(volume_db) > 0.01:
        filters.append(f"volume={volume_db:g}dB")
    if not filters:
        return []
    args = ["-af", ",".join(filters)]
    if sample_rate > 0:
        args.extend(["-ar", str(sample_rate)])
    return args
