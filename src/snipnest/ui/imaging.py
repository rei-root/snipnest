"""Перевод картинки в другой формат средствами Qt.

Модуль знает про Qt: перекодировкой занимается именно он. Ядро загрузки о Qt
не знает — оно получает готовую функцию подставкой. Сама перекодировка живёт
в convert/images.py: там же ею пользуется вкладка конвертера.
"""

from __future__ import annotations

from pathlib import Path

from ..convert.images import IMAGE_QUALITY, convert_image_format

__all__ = ["IMAGE_QUALITY", "convert_image"]


def convert_image(source: Path, extension: str) -> Path | None:
    """Перевести картинку в другой формат.

    Вернуть путь к готовому файлу или None, если перевести не вышло.
    Если исходный файл уже в нужном формате, вернуть его же.
    """
    return convert_image_format(source, extension)
