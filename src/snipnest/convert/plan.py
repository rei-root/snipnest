"""План конвертации: что переводим, во что и с какими параметрами.

План — это описание работы без побочных эффектов: из него собирается
команда ffmpeg или пишется картинка. Поэтому его можно проверить в тестах
без запуска внешних программ.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from pathlib import Path

from .targets import MediaKind, TargetFormat, extension_of

__all__ = [
    "FFMPEG_METADATA_KEYS",
    "MEDIA_METADATA_FIELDS",
    "PHOTO_METADATA_FIELDS",
    "QT_METADATA_KEYS",
    "ConversionOptions",
    "ConversionPlan",
    "ScaleSpec",
    "conversion_supported",
    "image_encoder_args",
    "resolve_output_path",
    "scaled_dimensions",
    "unsupported_reason",
    "uses_ffmpeg",
    "video_quality_args",
]

#: Поля метаданных для звука и видео: ключ ffmpeg и подпись в интерфейсе.
MEDIA_METADATA_FIELDS: tuple[tuple[str, str], ...] = (
    ("title", "Название"),
    ("artist", "Исполнитель"),
    ("album", "Альбом"),
    ("date", "Дата"),
    ("genre", "Жанр"),
    ("comment", "Комментарий"),
    ("track", "Номер трека"),
)

#: Поля метаданных для фото: ключ Qt и подпись в интерфейсе.
PHOTO_METADATA_FIELDS: tuple[tuple[str, str], ...] = (
    ("description", "Описание"),
    ("author", "Автор"),
    ("date", "Дата съёмки"),
    ("copyright", "Копирайт"),
)

FFMPEG_METADATA_KEYS: dict[str, str] = {
    "title": "title",
    "artist": "artist",
    "album": "album",
    "date": "date",
    "genre": "genre",
    "comment": "comment",
    "track": "track",
}

QT_METADATA_KEYS: dict[str, str] = {
    "description": "Description",
    "author": "Author",
    "date": "CreationTime",
    "copyright": "Copyright",
}


@dataclasses.dataclass(frozen=True)
class ScaleSpec:
    """Как меняется разрешение.

    ``mode``: ``asis`` — не менять, ``factor`` — во столько раз, ``width`` —
    по ширине в пикселях (высота считается по пропорциям).

    ``engine``: чем увеличивают — ``plain`` (интерполяция средствами Qt),
    ``span`` или ``waifu2x`` (нейросеть отдельным процессом). Нейросеть
    работает только с фото.

    ``factor`` — во сколько раз увеличивают, от 1 до 4. Единица — размер
    прежний: картинку не трогают, а файл переводят в выбранный формат.
    """

    mode: str = "asis"
    factor: float = 2.0
    width: int = 0
    engine: str = "plain"

    def size(self, width: int, height: int) -> tuple[int, int] | None:
        """Новый размер или None, если разрешение не меняется."""
        if self.mode == "factor" and abs(self.factor - 1.0) > 1e-6 and self.factor > 0:
            return (max(1, round(width * self.factor)), max(1, round(height * self.factor)))
        if self.mode == "width" and self.width > 0 and width > 0:
            return (self.width, max(1, round(height * self.width / width)))
        return None


@dataclasses.dataclass(frozen=True)
class ConversionOptions:
    """Параметры, которые владелец выбрал в интерфейсе.

    Целевого формата здесь нет: он свой у каждого вида файла, и план
    конвертации знает, в какой файл переводится.
    """

    quality: int = 90
    crf: int = 23
    audio_bitrate: int = 192
    sample_rate: int = 0
    volume_db: float = 0.0
    normalize_loudness: bool = False
    scale: ScaleSpec = dataclasses.field(default_factory=ScaleSpec)
    metadata: Mapping[str, str] = dataclasses.field(default_factory=dict)
    output_dir: Path | None = None


@dataclasses.dataclass(frozen=True)
class ConversionPlan:
    """Одна конвертация: исходник, цель и параметры."""

    source: Path
    source_kind: MediaKind
    target: TargetFormat
    options: ConversionOptions
    output: Path
    width: int = 0
    height: int = 0
    duration: float = 0.0


def conversion_supported(source_kind: MediaKind, target_kind: MediaKind) -> bool:
    """Можно ли перевести файл такого типа в такой формат.

    Перекрёстно разрешено из видео: звук и отдельный кадр. Фото в звук или
    видео не переводится — это уже не конвертация файла.
    """
    if source_kind is target_kind:
        return True
    return source_kind is MediaKind.VIDEO


def unsupported_reason(source_kind: MediaKind, target_kind: MediaKind) -> str:
    """Почему такой перевод невозможен — текстом для владельца."""
    source = {
        MediaKind.IMAGE: "фото",
        MediaKind.AUDIO: "звук",
        MediaKind.VIDEO: "видео",
    }[source_kind]
    target = {
        MediaKind.IMAGE: "фото",
        MediaKind.AUDIO: "звук",
        MediaKind.VIDEO: "видео",
    }[target_kind]
    return f"Из {source} нельзя сделать {target}: перевод разрешён внутри одного типа"


def scaled_dimensions(plan: ConversionPlan) -> tuple[int, int] | None:
    """Размер, в который переводится картинка или видео. None — не меняем."""
    if plan.width <= 0 or plan.height <= 0:
        return None
    size = plan.options.scale.size(plan.width, plan.height)
    if size is None:
        return None
    width, height = size
    if plan.target.kind is MediaKind.VIDEO:
        # Кодеки h264/vp9 требуют чётных размеров.
        width = max(2, width - width % 2)
        height = max(2, height - height % 2)
    return width, height


def resolve_output_path(
    source: Path,
    target: TargetFormat,
    options: ConversionOptions,
    reserved: frozenset[Path] = frozenset(),
) -> Path:
    """Путь готового файла.

    Рядом с оригиналом, если папка результата не задана. Занятое имя не
    перезаписывается: к имени добавляется _2, _3 и так далее. ``reserved`` —
    пути, которые уже заняты текущей пачкой конвертации.
    """
    directory = options.output_dir or source.parent
    extension = target.extension
    candidate = directory / f"{source.stem}.{extension}"
    index = 2
    while candidate.exists() or candidate in reserved:
        candidate = directory / f"{source.stem}_{index}.{extension}"
        index += 1
    return candidate


def uses_ffmpeg(plan: ConversionPlan) -> bool:
    """Перевод делает ffmpeg (True) или приложение само, средствами Qt."""
    if plan.source_kind is not MediaKind.IMAGE:
        return True
    if extension_of(plan.source) == "gif":
        # Анимированный GIF Qt читает только как один кадр: переводит его ffmpeg.
        return True
    return plan.target.kind is not MediaKind.IMAGE


def image_encoder_args(target: TargetFormat, quality: int) -> tuple[str, ...]:
    """Ключи ffmpeg для записи картинки в заданном качестве."""
    codec = target.ffmpeg_codec
    if codec == "mjpeg":
        return ("-c:v", "mjpeg", "-q:v", str(_qscale(quality)))
    if codec == "libwebp":
        return ("-c:v", "libwebp", "-quality", str(max(1, min(100, quality))))
    if not codec:
        return ()
    return ("-c:v", codec)


def video_quality_args(target: TargetFormat, crf: int, quality: int) -> tuple[str, ...]:
    """Ключи ffmpeg для качества видео: CRF у h264/vp9, qscale у mpeg4."""
    codec = target.video_args[1] if len(target.video_args) > 1 else ""
    if codec in ("libx264", "libx265"):
        return ("-crf", str(max(0, min(51, crf))))
    if codec == "libvpx-vp9":
        return ("-crf", str(max(0, min(63, crf))), "-b:v", "0")
    if codec == "mpeg4":
        return ("-q:v", str(_qscale(quality)))
    return ()


def _qscale(quality: int) -> int:
    """Качество 1..100 в qscale ffmpeg: 31 — худшее, 2 — лучшее."""
    bounded = max(1, min(100, quality))
    return round(31 - (bounded - 1) * 29 / 99)
