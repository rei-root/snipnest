"""Проверки границ задачи: что приложение локальное и что в него не входит.

Требования, которые закрывают эти проверки:

* R2 — стейкхолдеры и пользователи: единственный пользователь — владелец,
  приложение личное и локальное, запускается на его машине; скачивание
  делает внешний системный gallery-dl или yt-dlp, а свой клиент есть только
  у Яндекс.Музыки;
* R6 — границы: кроме Pinterest, YouTube и Яндекс.Музыки другие соцсети не
  поддерживаются, в задачу не входят поиск, планировщик и авторизация по
  логину/паролю.
"""

from __future__ import annotations

from pathlib import Path

from snipnest.settings import CONFIG_DIR, DEFAULT_DESTINATION
from snipnest.sources import SourceKind, SourceRegistry

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src" / "snipnest"

#: Сетевые клиенты и серверные frameworks, которых в приложении быть не должно.
FORBIDDEN_IMPORTS = (
    "requests",
    "httpx",
    "aiohttp",
    "asyncio",
    "flask",
    "fastapi",
    "uvicorn",
)

#: Модули, которым положено ходить в сеть: клиент Яндекс.Музыки.
NETWORK_MODULES = ("yandex_music.py", "yandex_music_client.py")

#: Импорты сети: допустимы только в модулях выше.
NETWORK_IMPORTS = ("urllib.request", "http.client", "socket")


def test_приложение_локальное_и_однопользовательское() -> None:
    """R2: личный инструмент владельца — локальный, без сервера и без сети."""
    assert CONFIG_DIR.is_relative_to(Path.home())
    assert DEFAULT_DESTINATION.is_relative_to(Path.home())

    for path in sorted(SRC_DIR.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for name in FORBIDDEN_IMPORTS:
            assert f"import {name}" not in text, f"{path.name} импортирует {name}"


def test_в_сеть_ходит_только_клиент_яндекс_музыки() -> None:
    """R2: свой сетевой клиент есть только у Яндекс.Музыки."""
    for path in sorted(SRC_DIR.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for name in NETWORK_IMPORTS:
            if path.name in NETWORK_MODULES:
                continue
            assert f"import {name}" not in text, f"{path.name} импортирует {name}"


def test_поддерживаются_pinterest_youtube_и_яндекс_музыка() -> None:
    """R6: кроме трёх источников другие соцсети в задачу не входят."""
    registry = SourceRegistry()

    assert [source.title for source in registry.sources] == [
        "Pinterest",
        "YouTube",
        "Яндекс.Музыка",
    ]
    assert registry.sources[0].kind is SourceKind.PINTEREST
    assert registry.sources[1].kind is SourceKind.YOUTUBE
    assert registry.sources[2].kind is SourceKind.YANDEX_MUSIC

    for url in (
        "https://youtu.be/dQw4w9WgXcQ",
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://www.youtube.com/shorts/dQw4w9WgXcQ",
        "https://music.yandex.ru/album/3935392/track/32307659",
        "https://music.yandex.ru/playlists/2aadd961-715d-adbf-9e53-0afbc8ffd871",
    ):
        assert registry.find(url) is not None, f"{url} должен поддерживаться"

    for url in (
        "https://www.tiktok.com/@user/video/1234567890",
        "https://vk.com/video-1_2",
        "https://example.com/pin/123456/",
    ):
        assert registry.find(url) is None, f"{url} не должен поддерживаться"


def test_плейлист_youtube_не_поддерживается() -> None:
    """R6: плейлисты в задачу не входят — одна ссылка означает одно видео."""
    registry = SourceRegistry()
    assert registry.find("https://www.youtube.com/playlist?list=PL123") is None
