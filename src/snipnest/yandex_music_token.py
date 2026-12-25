"""Получение токена Яндекс.Музыки: приложение ловит его само.

Работает так же, как скрипт владельца: браузер открывает страницу входа,
человек входит в аккаунт, а приложение смотрит адрес страницы и вырезает из
него токен. Если браузером управлять нечем, токен можно вставить руками:
приложение принимает и готовый токен, и ссылку после входа.
"""

from __future__ import annotations

import contextlib
import os
import stat
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from .yandex_music import OAUTH_URL, YandexMusicError, extract_access_token

__all__ = ["CAPTURE_TIMEOUT", "CHECK_TRACK_ID", "capture_token", "verify_token"]

#: Сколько ждать входа, секунды.
CAPTURE_TIMEOUT = 300.0

#: Трек, по которому проверяют токен: он открыт всем, и без токена Яндекс
#: отдаёт по нему только тридцатисекундный отрывок.
CHECK_TRACK_ID = "4878838"


def _find_manager() -> Path | None:
    """Программа selenium-manager: ею selenium ищет драйвер браузера."""
    try:
        import selenium
    except ImportError:
        return None
    base = Path(selenium.__file__).parent / "webdriver" / "common"
    for candidate in (
        base / "selenium-manager",
        base / "linux-x86_64" / "selenium-manager",
    ):
        if candidate.is_file():
            return candidate
    return None


def _manager_without_stats() -> str | None:
    """Путь к selenium-manager, который не отправляет статистику.

    Сам selenium-manager отправляет сведения о версиях браузера и драйвера на
    сторонний сервис. Приложение своё ничего никуда не отправляет — и через
    эту программу тоже: обёртка добавляет ``--avoid-stats``.

    Пустая строка — обёртку сделать не удалось (тогда статистика уйдёт).
    """
    manager = _find_manager()
    if manager is None:
        return ""
    wrapper = Path(tempfile.gettempdir()) / f"snipnest-selenium-manager-{os.getuid()}.sh"
    try:
        wrapper.write_text(
            "#!/bin/sh\n"
            f'MANAGER="{manager}"\n'
            '[ -x "$MANAGER" ] || chmod +x "$MANAGER" 2>/dev/null\n'
            'exec "$MANAGER" --avoid-stats "$@"\n',
            encoding="utf-8",
        )
        wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    except OSError:
        return ""
    return str(wrapper)


def capture_token(
    *,
    timeout: float = CAPTURE_TIMEOUT,
    on_status: Callable[[str], None] | None = None,
) -> str:
    """Открыть страницу входа и поймать токен.

    Браузером управляет selenium: окно открывается у владельца, человек входит
    в аккаунт, а приложение читает адрес страницы и вырезает из него токен.
    """
    try:
        from selenium import webdriver
        from selenium.common.exceptions import WebDriverException
    except ImportError as exc:
        raise YandexMusicError(
            "в приложении нет selenium: браузером управлять нечем, вставьте токен вручную"
        ) from exc

    if on_status is not None:
        on_status("Браузер открыт: войдите в Яндекс.Музыку")
    wrapper = _manager_without_stats()
    if wrapper:
        os.environ["SE_MANAGER_PATH"] = wrapper
    driver = None
    try:
        driver = webdriver.Chrome()
        driver.get(OAUTH_URL)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            url = driver.current_url
            if "access_token=" in url:
                token = extract_access_token(url)
                if token:
                    return token
            time.sleep(0.2)
        raise YandexMusicError("время ожидания истекло: вход не завершён")
    except WebDriverException as exc:
        raise YandexMusicError(f"не удалось открыть браузер: {exc}") from exc
    finally:
        if driver is not None:
            # Браузер закрыть нужно в любом случае: иначе окно останется
            # висеть на экране.
            with contextlib.suppress(Exception):
                driver.quit()


def verify_token(token: str) -> bool:
    """True, если Яндекс принимает токен.

    Без токена (и с неверным) Яндекс отдаёт по треку только тридцатисекундный
    отрывок; с рабочим токеном — полный файл. Это и есть проверка.
    """
    if not token.strip():
        return False
    from .yandex_music import UrllibTransport
    from .yandex_music_client import YandexMusicClient

    client = YandexMusicClient(token, transport=UrllibTransport(timeout=10.0))
    try:
        options = client.download_options(CHECK_TRACK_ID)
    except YandexMusicError:
        return False
    return any(not item.get("preview") for item in options)
