"""Ловля токена Яндекс.Музыки: браузер открыт, токен вырезан сам.

Проверяется то, как это делает скрипт владельца: браузер открывает страницу
входа, а приложение смотрит адрес страницы и вырезает из него токен.
"""

from __future__ import annotations

from typing import Any

import pytest

from snipnest.yandex_music import YandexMusicError
from snipnest.yandex_music_token import _manager_without_stats, capture_token, verify_token


class FakeDriver:
    """Подставной браузер: адрес страницы меняется сам."""

    def __init__(self, urls: list[str]) -> None:
        self._urls = list(urls)
        self._current = ""
        self.closed = False

    @property
    def current_url(self) -> str:
        """Адрес страницы: следующий заготовленный, когда они есть."""
        if self._urls:
            self._current = self._urls.pop(0)
        return self._current

    @current_url.setter
    def current_url(self, value: str) -> None:
        self._current = value

    def get(self, url: str) -> None:
        """Открыть страницу входа."""
        self._current = url

    def quit(self) -> None:
        """Закрыть браузер."""
        self.closed = True


def test_токен_ловится_из_адреса_страницы(monkeypatch: pytest.MonkeyPatch) -> None:
    """Браузер открыт, человек вошёл — приложение само вырезает токен."""
    from selenium import webdriver

    driver = FakeDriver(["https://music.yandex.ru/#access_token=y0_secret&token_type=bearer"])
    monkeypatch.setattr(webdriver, "Chrome", lambda *args, **kwargs: driver)

    token = capture_token(timeout=5.0)
    assert token == "y0_secret"
    assert driver.closed


def test_без_входа_время_ожидания_истёкает(monkeypatch: pytest.MonkeyPatch) -> None:
    """Человек не вошёл — приложение говорит об этом, а не молчит."""
    from selenium import webdriver

    driver = FakeDriver([])
    monkeypatch.setattr(webdriver, "Chrome", lambda *args, **kwargs: driver)

    with pytest.raises(YandexMusicError) as error:
        capture_token(timeout=0.5)
    assert "истекло" in str(error.value)
    assert driver.closed


def test_незапустившийся_браузер_даёт_понятную_ошибку(monkeypatch: pytest.MonkeyPatch) -> None:
    from selenium import webdriver
    from selenium.common.exceptions import WebDriverException

    def _boom(*args: Any, **kwargs: Any) -> Any:
        raise WebDriverException("драйвер не найден")

    monkeypatch.setattr(webdriver, "Chrome", _boom)

    with pytest.raises(YandexMusicError) as error:
        capture_token(timeout=1.0)
    assert "браузер" in str(error.value)


def test_обёртка_менеджера_выключает_статистику() -> None:
    """Selenium Manager шлёт анонимную статистику — обёртка её выключает."""
    wrapper = _manager_without_stats()
    if not wrapper:
        pytest.skip("selenium-manager не найден")
    from pathlib import Path

    path = Path(wrapper)
    assert path.is_file()
    body = path.read_text(encoding="utf-8")
    assert "--avoid-stats" in body
    assert path.stat().st_mode & 0o111


def test_пустой_токен_не_проходит_проверку() -> None:
    assert verify_token("") is False
    assert verify_token("   ") is False
