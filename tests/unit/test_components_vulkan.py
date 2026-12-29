"""Vulkan: есть ли в системе общая библиотека и что сказать, если её нет.

Требования, которые закрывают эти проверки:

* R4 — бизнес-правила: без Vulkan движок не поедет, и приложение говорит
  об этом прямо, а не молча переходит на обычное увеличение;
* AC1 — критерии приёмки: на машине без Vulkan приложение говорит, что
  нужен Vulkan.
"""

from __future__ import annotations

import ctypes.util

from snipnest.components import vulkan
from snipnest.components.vulkan import (
    VULKAN_SONAME,
    find_vulkan_library,
    vulkan_available,
    vulkan_missing_message,
)


def test_библиотека_vulkan_ищется_по_имени() -> None:
    """R4: ищем именно libvulkan.so.1 — её требуют ncnn-движки."""
    assert VULKAN_SONAME == "libvulkan.so.1"


def test_если_библиотеки_нет_vulkan_не_доступен(monkeypatch) -> None:
    """R4: нет библиотеки — значит, Vulkan в системе нет."""
    monkeypatch.setattr(ctypes.util, "find_library", lambda name: None)
    monkeypatch.setattr(vulkan, "_library_dirs", lambda: [])
    find_vulkan_library.cache_clear()

    assert vulkan_available() is False

    find_vulkan_library.cache_clear()


def test_если_библиотека_есть_vulkan_доступен(monkeypatch) -> None:
    """R4: библиотека на месте — Vulkan есть."""
    monkeypatch.setattr(ctypes.util, "find_library", lambda name: "libvulkan.so.1")
    find_vulkan_library.cache_clear()

    assert vulkan_available() is True

    find_vulkan_library.cache_clear()


def test_сообщение_о_vulkan_говорит_что_его_не_хватает() -> None:
    """R4, AC1: человек должен понять, что нужен Vulkan, а не картинка хуже."""
    message = vulkan_missing_message()

    assert "Vulkan" in message
    assert "драйвер" in message


def test_поиск_библиотеки_не_ложит_на_отсутствие(monkeypatch, tmp_path) -> None:
    """R4: если ldconfig молчит, каталоги библиотек всё равно смотрят.

    Иначе на системе без ``ldconfig`` на PATH движок сочли бы ненужным
    там, где он работает.
    """
    library = tmp_path / VULKAN_SONAME
    library.write_bytes(b"\x7fELF")
    monkeypatch.setattr(ctypes.util, "find_library", lambda name: None)
    monkeypatch.setattr(vulkan, "_library_dirs", lambda: [tmp_path])
    find_vulkan_library.cache_clear()

    found = find_vulkan_library()

    find_vulkan_library.cache_clear()
    assert found == str(library)
