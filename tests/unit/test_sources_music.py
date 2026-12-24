"""Источник Яндекс.Музыки в реестре: какие ссылки он берёт и куда их кладёт.

Требования, которые закрывают эти проверки:

* R3 — функциональные требования: ссылка Яндекс.Музыки распознаётся как
  третий источник, у каждого источника своя папка;
* R4 — бизнес-правила: папка у каждого источника своя, ffmpeg у Яндекс.Музыки
  необязателен.
"""

from __future__ import annotations

from pathlib import Path

from snipnest.settings import (
    DEFAULT_DESTINATION,
    DEFAULT_MUSIC_DESTINATION,
    DEFAULT_VIDEOS_DESTINATION,
    Settings,
)
from snipnest.sources import SourceKind, SourceRegistry


def test_реестр_знает_три_источника() -> None:
    registry = SourceRegistry()
    assert [source.title for source in registry.sources] == [
        "Pinterest",
        "YouTube",
        "Яндекс.Музыка",
    ]
    assert registry.sources[2].kind is SourceKind.YANDEX_MUSIC


def test_ссылки_яндекс_музыки_распознаются() -> None:
    registry = SourceRegistry()
    for url in (
        "https://music.yandex.ru/album/3935392/track/32307659",
        "https://music.yandex.ru/track/32307659",
        "https://music.yandex.ru/album/3935392",
        "https://music.yandex.ru/users/music.partners/playlists/1245",
        "https://music.yandex.ru/playlists/2aadd961-715d-adbf-9e53-0afbc8ffd871",
        "https://music.yandex.ru/artist/617526/tracks",
    ):
        assert registry.find(url) is not None, url


def test_у_каждого_источника_своя_папка(tmp_path: Path) -> None:
    """Картинки, видео и музыка лежат в разных местах."""
    settings = Settings(config_path=tmp_path / "settings.json")
    registry = SourceRegistry()
    assert registry.find("https://pin.it/abc").destination(settings) == settings.destination
    assert registry.find("https://youtu.be/dQw4w9WgXcQ").destination(settings) == (
        settings.videos_destination
    )
    assert registry.find("https://music.yandex.ru/album/1").destination(settings) == (
        settings.music_destination
    )


def test_папки_по_умолчанию_у_каждого_свое_место(tmp_path: Path) -> None:
    """Новый конфиг: у каждого источника своя папка по умолчанию."""
    settings = Settings(config_path=tmp_path / "settings.json")
    assert settings.destination == str(DEFAULT_DESTINATION)
    assert settings.videos_destination == str(DEFAULT_VIDEOS_DESTINATION)
    assert settings.music_destination == str(DEFAULT_MUSIC_DESTINATION)


def test_ffmpeg_яндекс_музыки_необязателен(tmp_path: Path) -> None:
    """Скачать трек можно и без ffmpeg: он нужен только для перекодировки."""
    settings = Settings(config_path=tmp_path / "settings.json")
    registry = SourceRegistry()
    source = registry.find("https://music.yandex.ru/album/1")
    assert source is not None
    assert source.missing_binary_message(settings) is None


def test_источник_яндекс_музыки_не_считается_чужим_сайтом() -> None:
    registry = SourceRegistry()
    assert registry.find("https://example.com/album/1/track/2") is None
    assert registry.find("https://www.tiktok.com/@user/video/1234567890") is None
