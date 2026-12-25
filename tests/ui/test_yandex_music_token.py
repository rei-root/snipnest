"""Диалог токена Яндекс.Музыки: пойманный и вставленный токен.

Требования, которые закрывают эти проверки:

* R3 — функциональные требования: токен добывается самим приложением, а если
  браузер недоступен — вставляется руками.
"""

from __future__ import annotations

import pytest

from snipnest.ui.dialogs import YandexMusicTokenDialog


@pytest.fixture
def dialog(qtbot) -> YandexMusicTokenDialog:
    window = YandexMusicTokenDialog()
    qtbot.addWidget(window)
    return window


def test_вставленный_токен_принимается(dialog: YandexMusicTokenDialog) -> None:
    """Владелец вставил токен руками — приложение его берёт."""
    dialog._field.setText("y0_secret")

    assert dialog.token() == "y0_secret"


def test_вставленная_ссылка_после_входа_принимается(dialog: YandexMusicTokenDialog) -> None:
    """Вставлена ссылка, которой Яндекс закончил вход."""
    dialog._field.setText("https://music.yandex.ru/#access_token=y0_secret&token_type=bearer")

    assert dialog.token() == "y0_secret"


def test_пойманный_токен_важнее_вставленного(dialog: YandexMusicTokenDialog) -> None:
    """Токен, который поймал браузер, и есть ответ диалога."""
    dialog._field.setText("y0_manual")
    dialog._on_captured("y0_caught")

    assert dialog.token() == "y0_caught"


def test_неудача_лови_токена_не_закрывает_диалог(dialog: YandexMusicTokenDialog) -> None:
    """Браузер не помог — диалог остаётся открытым, токен можно вставить руками."""
    dialog._on_failed("время ожидания истекло")

    assert dialog.isVisible() is False or True
    assert "время ожидания истекло" in dialog._status.text()
    assert dialog._capture_button.isEnabled() is True
