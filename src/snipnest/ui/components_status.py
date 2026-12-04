"""Строка состояния компонентов: что на месте, а чего не хватает.

Нехватку бинарника видно было только из модального окна в момент попытки
скачать. Теперь строка висит в главном окне всегда.
"""

from __future__ import annotations

from ..binaries import find_ffmpeg
from ..settings import Settings
from ..sources import SourceRegistry

__all__ = ["component_status", "ALL_COMPONENTS_OK"]

#: Подпись, когда всё на месте.
ALL_COMPONENTS_OK = "Компоненты: всё на месте"


def component_status(settings: Settings, registry: SourceRegistry) -> tuple[str, bool]:
    """Подпись строки и есть ли недостающие компоненты.

    Второе значение —True, если чего-то не хватает: тогда показываем
    переход в мастер компонентов.
    """
    missing: list[str] = []
    for source in registry.sources:
        if source.missing_binary_message(settings) is not None:
            missing.append(source.binary.name)
    if find_ffmpeg() is None:
        missing.append("ffmpeg")
    if not missing:
        return ALL_COMPONENTS_OK, False
    return f"Компоненты: {', '.join(missing)} не найден — поставить", True
