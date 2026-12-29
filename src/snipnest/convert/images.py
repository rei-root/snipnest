"""Перевод картинок средствами Qt.

Картинки приложение переводит само: внешняя программа для этого не нужна.
Здесь же — изменение размера, качество сжатия и текстовые метаданные.

Нейросетевое увеличение — исключение: там нужна внешняя программа (движок),
поэтому здесь же только подготовка картинки для неё и сборка результата
обратно: прозрачность модель не возвращает, её считает приложение.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage, QImageWriter, QPainter

from .plan import QT_METADATA_KEYS, ConversionPlan, scaled_dimensions

__all__ = [
    "IMAGE_QUALITY",
    "apply_alpha",
    "convert_image_file",
    "convert_image_format",
    "load_image",
    "on_white",
    "prepare_engine_input",
    "read_engine_result",
    "scale_alpha",
    "scale_image",
    "split_transparency",
    "write_image",
]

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


def scale_image(image: QImage, width: int, height: int) -> QImage:
    """Изменить размер картинки сглаживанием."""
    return _scaled(image, width, height)


def load_image(plan: ConversionPlan) -> QImage | None:
    """Исходная картинка. None, если файл не читается."""
    image = QImage(str(plan.source))
    if image.isNull():
        return None
    return image


def write_image(plan: ConversionPlan, image: QImage) -> Path | None:
    """Записать готовую картинку в целевой формат: качество и метаданные."""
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


def split_transparency(image: QImage) -> tuple[QImage, QImage | None]:
    """Картинка для движка и её альфа-канал.

    Модели работают только по цвету: прозрачность уходит отдельным каналом,
    который приложение считает само. Прозрачности нет — альфой будет None.
    """
    if not image.hasAlphaChannel():
        return image, None
    alpha = image.convertToFormat(QImage.Format.Format_Alpha8)
    return image.convertToFormat(QImage.Format.Format_RGB32), alpha


def scale_alpha(alpha: QImage, size: QSize) -> QImage:
    """Альфа-канал нового размера.

    Сглаживанием, а не lanczos: альфа — мягкая маска, и разница между
    интерполяциями на ней глазом не видна, а зависимость от ffmpeg ради
    одной маски заставила бы перевод фото требовать ffmpeg.
    """
    return alpha.scaled(
        size,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


def apply_alpha(image: QImage, alpha: QImage) -> QImage:
    """Наложить альфа-канал на картинку."""
    result = QImage(image)
    result.setAlphaChannel(alpha)
    return result


def prepare_engine_input(image: QImage, path: Path) -> tuple[bool, QImage | None]:
    """Подготовить картинку для движка: цвет без прозрачности, PNG без потерь.

    Вернуть (готово, альфа-канал): прозрачность движок не возвращает, её
    считает приложение.
    """
    rgb, alpha = split_transparency(image)
    # Формат задаёт расширение файла: движок понимает png, jpg и webp.
    if not rgb.save(str(path)):
        return False, None
    return True, alpha


def read_engine_result(
    path: Path,
    alpha: QImage | None,
    size: tuple[int, int] | None = None,
) -> QImage | None:
    """Результат движка: картинка нужного размера с возвращённой прозрачностью.

    Движок увеличивает на целое число (два или четыре), а владелец мог
    попросить в полтора раза: лишнее уменьшаем — детали от этого не пропадают.
    """
    result = QImage(str(path))
    if result.isNull():
        return None
    if size is not None and (result.width(), result.height()) != size:
        result = result.scaled(
            QSize(size[0], size[1]),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    if alpha is None:
        return result
    return apply_alpha(result, scale_alpha(alpha, result.size()))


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
    image = load_image(plan)
    if image is None:
        return None

    size = scaled_dimensions(plan)
    if size is not None:
        image = scale_image(image, size[0], size[1])

    return write_image(plan, image)
