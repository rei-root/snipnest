"""Vulkan: без него ncnn-движки не поедут.

Движки на ncnn обращаются к Vulkan через общую библиотеку
``libvulkan.so.1``. Если её нет в системе, движок не запустится — и молчать
об этом нельзя: человек должен знать, что поставить, а не получать картинку
непонятного качества вместо обещанного.
"""

from __future__ import annotations

import ctypes.util
import sysconfig
from functools import lru_cache
from pathlib import Path

__all__ = [
    "VULKAN_SONAME",
    "find_vulkan_library",
    "vulkan_available",
    "vulkan_missing_message",
]

#: Имя общей библиотеки Vulkan, которую ищут ncnn-движки.
VULKAN_SONAME = "libvulkan.so.1"

#: Корни, где живут общие библиотеки.
_LIBRARY_BASES = ("/usr/lib", "/usr/lib64", "/lib", "/lib64")


def _library_dirs() -> list[Path]:
    """Каталоги общих библиотек, включая многоархитектурный подкаталог."""
    dirs: list[Path] = []
    multiarch = sysconfig.get_config_var("MULTIARCH")
    for base in _LIBRARY_BASES:
        dirs.append(Path(base))
        if multiarch:
            dirs.append(Path(base) / multiarch)
    return dirs


@lru_cache(maxsize=1)
def find_vulkan_library() -> str | None:
    """Общая библиотека Vulkan в системе или None, если её нет.

    Сначала спрашивается загрузчик (``ldconfig``), потом обыскаются
    каталоги библиотек: на части систем ``ldconfig`` не на PATH, и без
    второго шага движок сочли бы ненужным там, где он работает.
    """
    found = ctypes.util.find_library("vulkan")
    if found:
        return found
    for directory in _library_dirs():
        candidate = directory / VULKAN_SONAME
        if candidate.is_file():
            return str(candidate)
    return None


def vulkan_available() -> bool:
    """Есть ли в системе Vulkan."""
    return find_vulkan_library() is not None


def vulkan_missing_message() -> str:
    """Что сказать человеку, если Vulkan нет."""
    return (
        "Нужен Vulkan: поставьте драйвер видеокарты — без него нейросетевое увеличение не работает"
    )
