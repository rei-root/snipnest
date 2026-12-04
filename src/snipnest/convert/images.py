"""Перевод картинок средствами Qt.

Картинки приложение переводит само: внешняя программа для этого не нужна.
Здесь же — изменение размера, качество сжатия и текстовые метаданные.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QImageWriter, QPainter

from .plan import QT_METADATA_KEYS, ConversionPlan, scaled_dimensions

__all__ = ["IMAGE_QUALITY", "convert_image_file", "convert_image_format", "on_white"]

#: Качество JPEG и WebP: 90 — без заметной потери и в разы меньше веса.
IMAGE_QUALITY = 90

#: Форматы, которыми приложение умеет писать картинки. Ключ — расширение.
_QT_FORMATS = {
    "jpg": "JPEG",
    "jpeg": "JPEG",
    "png": "PNG",
    "webp": "WEBP",
    "bmp": "BMP",
    "tif": "TIFF",
    "tiff": "TIFF",
}


def on_white(image: QImage) -> QImage:
    """Положить картинку на белый фон.

    Прозрачные места при записи в JPEG иначе стали бы чёрными.
    """
    background = QImage(image.size(), QImage.Format.Format_RGB32)
    background.fill(Qt.GlobalColor.white)
    painter = QPainter(background)
    painter.drawImage(0, 0, image)
    painter.end()
    return background


def _scaled(image: QImage, width: int, height: int) -> QImage:
    """Изменить размер сглаживанием."""
    return image.scaled(
        width,
        height,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


def convert_image_format(
    source: Path,
    extension: str,
    quality: int = IMAGE_QUALITY,
) -> Path | None:
    """Перевести картинку в другой формат.

    Вернуть путь к готовому файлу или None, если перевести не вышло.
    Если исходный файл уже в нужном формате, вернуть его же.
    """
    qt_format = _QT_FORMATS.get(extension.lower())
    if qt_format is None:
        return None
    target = source.with_suffix("." + extension.lower())
    if target == source:
        return source
    image = QImage(str(source))
    if image.isNull():
        return None
    if qt_format == "JPEG":
        image = on_white(image)
    writer = QImageWriter(str(target))
    writer.setFormat(qt_format.encode("ascii"))
    writer.setQuality(quality)
    if not writer.write(image):
        return None
    return target


def convert_image_file(plan: ConversionPlan) -> Path | None:
    """Перевести картинку по плану: размер, качество, метаданные.

    Вернуть путь к готовому файлу или None, если перевести не вышло.
    """
    image = QImage(str(plan.source))
    if image.isNull():
        return None

    size = scaled_dimensions(plan)
    if size is not None:
        image = _scaled(image, size[0], size[1])

    if plan.target.ffmpeg_codec == "mjpeg":
        image = on_white(image)

    for key, value in plan.options.metadata.items():
        qt_key = QT_METADATA_KEYS.get(key)
        if qt_key is None or not value.strip():
            continue
        image.setText(qt_key, value.strip())

    target_path = plan.output
    writer = QImageWriter(str(target_path))
    writer.setFormat(plan.target.qt_format.encode("ascii"))
    writer.setQuality(max(1, min(100, plan.options.quality)))
    if not writer.write(image):
        return None
    return target_path
