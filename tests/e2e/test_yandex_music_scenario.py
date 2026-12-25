"""Сценарий целиком: ссылка Яндекс.Музыки превращается в файл на диске.

Требования, которые закрывают эти проверки:

* R3 — функциональные требования: трек ложится в папку музыки, альбом и
  плейлист — в подпапку с названием, имя файла собирается из отмеченных
  частей, число файлов известно заранее;
* R4 — бизнес-правила: у каждого источника своя папка, уже скачанный файл не
  перекачивается.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from snipnest.settings import FileSecretStore, Settings
from snipnest.ui.window import MainWindow
from snipnest.yandex_music import AudioSource, Collection, TrackInfo
from snipnest.yandex_music_runner import MusicNameOptions, YandexMusicRunner

TRACK = TrackInfo(
    track_id="32307659",
    title="For Whom The Bell Tolls",
    artist="Metallica",
    album="Ride The Lightning",
    album_artist="Metallica",
    year=1984,
    track_number=2,
    track_total=12,
    cover_uri="avatars.yandex.net/get-music/cover.jpg",
)

SECOND_TRACK = TrackInfo(
    track_id="21709897",
    title="Enter Sandman",
    artist="Metallica",
    album="Ride The Lightning",
)

#: Настоящий mp3-заголовок: теги потом допишет mutagen.
MP3_HEADER = b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x00" * 64


class FakeClient:
    """Подставной клиент Яндекс.Музыки: файлы пишутся на диск как есть."""

    def __init__(self, collection: Collection, codec: str = "mp3") -> None:
        self._collection = collection
        self.codec = codec
        self.downloaded: list[str] = []

    def collection(self, link: Any) -> Collection:
        """Собрание по ссылке."""
        return self._collection

    def audio_source(self, track: TrackInfo) -> AudioSource:
        """Ссылка на файл трека."""
        return AudioSource(
            url=f"https://music.yandex.ru/stream/{track.track_id}",
            codec=self.codec,
            extension="mp3",
        )

    def download(
        self,
        source: AudioSource,
        destination: Any,
        *,
        on_chunk: Any = None,
        cancelled: Any = None,
    ) -> Any:
        """Скачать трек: пишем mp3-заголовок."""
        Path(destination).write_bytes(MP3_HEADER)
        self.downloaded.append(str(destination))
        if on_chunk is not None:
            on_chunk(len(MP3_HEADER))
        return destination

    def cover(self, cover_uri: str) -> bytes | None:
        """Обложка трека."""
        return b"\xff\xd8\xff\xe0jpeg"

    def lyrics(self, track_id: str) -> str:
        """Текст песни."""
        return "Слова песни"


def _runner(tmp_path: Path, collection: Collection, **kwargs: Any) -> YandexMusicRunner:
    """Исполнитель с подставным клиентом."""
    return YandexMusicRunner(
        token="token",
        destination=tmp_path,
        client=FakeClient(collection),
        **kwargs,
    )


def test_трек_ложится_прямо_в_папку_музыки(tmp_path: Path) -> None:
    runner = _runner(tmp_path, Collection(tracks=(TRACK,)))
    result = runner.run("https://music.yandex.ru/album/3935392/track/32307659")

    assert result.downloaded == 1
    assert result.returncode == 0
    files = list(tmp_path.glob("*.mp3"))
    assert len(files) == 1
    assert files[0].name == "Metallica - For Whom The Bell Tolls.mp3"


def test_альбом_ложится_в_подпапку_с_названием(tmp_path: Path) -> None:
    collection = Collection(title="Ride The Lightning", tracks=(TRACK, SECOND_TRACK))
    runner = _runner(tmp_path, collection)
    result = runner.run("https://music.yandex.ru/album/3935392")

    assert result.downloaded == 2
    folder = tmp_path / "Ride The Lightning"
    assert folder.is_dir()
    assert len(list(folder.glob("*.mp3"))) == 2


def test_имя_файла_собирается_из_отмеченных_частей(tmp_path: Path) -> None:
    runner = _runner(
        tmp_path,
        Collection(tracks=(TRACK,)),
        name_options=MusicNameOptions(artist=False, title=True),
    )
    runner.run("https://music.yandex.ru/album/3935392/track/32307659")

    assert [path.name for path in tmp_path.glob("*.mp3")] == ["For Whom The Bell Tolls.mp3"]


def test_число_файлов_известно_до_загрузки(tmp_path: Path) -> None:
    """Счётчик «скачано X из Y» должен знать Y заранее."""
    collection = Collection(title="Ride The Lightning", tracks=(TRACK, SECOND_TRACK))
    runner = _runner(tmp_path, collection)
    assert runner.count_files("https://music.yandex.ru/album/3935392") == 2


def test_уже_скачанный_файл_не_перекачивается(tmp_path: Path) -> None:
    runner = _runner(tmp_path, Collection(tracks=(TRACK,)))
    runner.run("https://music.yandex.ru/album/3935392/track/32307659")

    second = _runner(tmp_path, Collection(tracks=(TRACK,)))
    result = second.run("https://music.yandex.ru/album/3935392/track/32307659")
    assert result.downloaded == 0
    assert result.skipped == 1


def test_в_файле_записаны_теги(tmp_path: Path) -> None:
    from mutagen.id3 import ID3

    runner = _runner(tmp_path, Collection(tracks=(TRACK,)))
    runner.run("https://music.yandex.ru/album/3935392/track/32307659")

    path = next(tmp_path.glob("*.mp3"))
    tags = ID3(path)
    assert tags["TIT2"].text == ["For Whom The Bell Tolls"]
    assert tags["TPE1"].text == ["Metallica"]
    lyrics = tags.getall("USLT")
    assert lyrics and lyrics[0].text == "Слова песни"


def test_временные_файлы_не_остаются_в_папке(tmp_path: Path) -> None:
    """После загрузки в папке остаются только готовые файлы.

    Временный файл, в который качается трек, убирается всегда: мусор вида
    «Название.part» в папке оставаться не должен.
    """
    runner = _runner(tmp_path, Collection(tracks=(TRACK,)))
    runner.run("https://music.yandex.ru/album/3935392/track/32307659")

    assert [path.name for path in tmp_path.iterdir()] == ["Metallica - For Whom The Bell Tolls.mp3"]
    assert not list(tmp_path.glob("*.part"))
    assert not list(tmp_path.glob(".*.part"))


def test_флэк_из_mp4_не_оставляет_временных_файлов(tmp_path: Path) -> None:
    """FLAC-в-MP4 без ffmpeg остаётся .m4a — и временных файлов нет."""
    client = FakeClient(Collection(tracks=(TRACK,)), codec="flac-mp4")
    runner = YandexMusicRunner(
        token="token",
        destination=tmp_path,
        client=client,
        ffmpeg_path="",
    )
    runner.run("https://music.yandex.ru/album/3935392/track/32307659")

    assert [path.name for path in tmp_path.iterdir()] == ["Metallica - For Whom The Bell Tolls.m4a"]
    assert not list(tmp_path.glob("*.part"))
    assert not list(tmp_path.glob(".*.part"))


def test_прерванная_загрузка_не_оставляет_временных_файлов(tmp_path: Path) -> None:
    """Загрузка сорвалась — временный файл тоже убирается."""
    from snipnest.yandex_music import YandexMusicError

    class FailingClient(FakeClient):
        """Клиент, который рвёт загрузку на полпути."""

        def download(self, source: Any, destination: Any, **kwargs: Any) -> Any:
            """Начать загрузку и упасть."""
            Path(destination).write_bytes(MP3_HEADER)
            raise YandexMusicError("загрузка сорвалась")

    runner = YandexMusicRunner(
        token="token",
        destination=tmp_path,
        client=FailingClient(Collection(tracks=(TRACK,))),
    )
    result = runner.run("https://music.yandex.ru/album/3935392/track/32307659")

    assert result.errors == 1
    assert list(tmp_path.iterdir()) == []


def test_без_токена_загрузка_объясняет_что_нужен_токен(tmp_path: Path) -> None:
    from snipnest.yandex_music import YandexMusicError

    runner = YandexMusicRunner(token="", destination=tmp_path)
    with pytest.raises(YandexMusicError) as error:
        runner.run("https://music.yandex.ru/album/3935392/track/32307659")
    assert "токен" in str(error.value)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        config_path=tmp_path / "settings.json",
        secret_store=FileSecretStore(tmp_path / "secret"),
    )


@pytest.fixture
def window(qtbot, settings: Settings) -> MainWindow:
    win = MainWindow(settings)
    qtbot.addWidget(win)
    return win


def test_в_окне_музыка_показывает_форматы_звука(window: MainWindow) -> None:
    """У музыки — свой список форматов."""
    window.link_text = "https://music.yandex.ru/album/3935392/track/32307659"

    assert window.format_selector.format_ids() == [
        "native",
        "mp3",
        "m4a",
        "opus",
        "flac",
        "wav",
    ]


def test_в_окне_музыка_показывает_папку_для_музыки(window: MainWindow) -> None:
    """Папка в шапке — та, куда уйдёт трек."""
    window.link_text = "https://music.yandex.ru/album/3935392/track/32307659"

    assert window.destination_text == window.settings.music_destination


def test_в_окне_видео_показывает_папку_для_видео(window: MainWindow) -> None:
    """У видео своя папка, у картинок — своя."""
    window.link_text = "https://youtu.be/dQw4w9WgXcQ"
    assert window.destination_text == window.settings.videos_destination

    window.link_text = "https://pin.it/abc"
    assert window.destination_text == window.settings.destination
