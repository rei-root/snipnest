"""Разбор ссылок Яндекс.Музыки, подписи и имя файла.

Модули чистые: ни одной сетевой проверки, только разбор URL и подсчёты.
"""

from __future__ import annotations

import pytest

from snipnest.formats import MUSIC_FORMATS, music_format_by_id
from snipnest.yandex_music import (
    YandexMusicError,
    YandexMusicLinkKind,
    extract_access_token,
    lossless_sign,
    mp3_sign,
    parse_yandex_music_link,
)
from snipnest.yandex_music_runner import MusicNameOptions, sanitize_name

TRACK_URL = "https://music.yandex.ru/album/3935392/track/32307659"
PLAYLIST_UUID = "2aadd961-715d-adbf-9e53-0afbc8ffd871"


def test_трек_в_альбоме_распознаётся() -> None:
    link = parse_yandex_music_link(TRACK_URL)
    assert link is not None
    assert link.kind is YandexMusicLinkKind.TRACK
    assert link.track_id == "32307659"
    assert link.album_id == "3935392"


def test_трек_без_альбома_распознаётся() -> None:
    link = parse_yandex_music_link("https://music.yandex.ru/track/32307659")
    assert link is not None
    assert link.kind is YandexMusicLinkKind.TRACK
    assert link.track_id == "32307659"
    assert link.album_id == ""


def test_альбом_распознаётся() -> None:
    link = parse_yandex_music_link("https://music.yandex.ru/album/3935392")
    assert link is not None
    assert link.kind is YandexMusicLinkKind.ALBUM
    assert link.album_id == "3935392"


def test_старый_плейлист_распознаётся() -> None:
    link = parse_yandex_music_link("https://music.yandex.ru/users/music.partners/playlists/1245")
    assert link is not None
    assert link.kind is YandexMusicLinkKind.PLAYLIST
    assert link.owner == "music.partners"
    assert link.playlist_id == "1245"


def test_новый_плейлист_по_uuid_распознаётся() -> None:
    link = parse_yandex_music_link(f"https://music.yandex.ru/playlists/{PLAYLIST_UUID}")
    assert link is not None
    assert link.kind is YandexMusicLinkKind.PLAYLIST
    assert link.playlist_id == PLAYLIST_UUID


def test_артист_распознаётся() -> None:
    link = parse_yandex_music_link("https://music.yandex.ru/artist/617526/tracks")
    assert link is not None
    assert link.kind is YandexMusicLinkKind.ARTIST
    assert link.artist_id == "617526"


def test_метки_в_конце_ссылки_не_мешают() -> None:
    link = parse_yandex_music_link(f"{TRACK_URL}?utm_source=web&utm_medium=copy_link")
    assert link is not None
    assert link.track_id == "32307659"


def test_другие_домены_яндекса_понимаются() -> None:
    for host in ("music.yandex.com", "music.yandex.kz", "music.yandex.by", "music.yandex.ua"):
        link = parse_yandex_music_link(f"https://{host}/album/1/track/2")
        assert link is not None, host


def test_чужая_ссылка_не_распознаётся() -> None:
    assert parse_yandex_music_link("https://example.com/album/1/track/2") is None
    assert parse_yandex_music_link("https://music.yandex.ru.evil.example/album/1") is None
    assert parse_yandex_music_link("") is None


def test_альбомы_артиста_объясняют_отказ() -> None:
    """У Яндекса нет альбомов артиста: об этом лучше сказать прямо."""
    with pytest.raises(YandexMusicError) as error:
        parse_yandex_music_link("https://music.yandex.ru/artist/617526/albums")
    assert "альбомы артиста" in str(error.value)


def test_подпись_lossless_совпадает_с_ожидаемой() -> None:
    """Подпись — та же строка, что ждёт Яндекс."""
    assert lossless_sign(1700000000, "32307659") == "odrCkVhDliVwAmSYG62AIhPtPReC4Cr5Yox1Ve66RBY"


def test_подпись_mp3_считается_по_соли_и_пути() -> None:
    assert mp3_sign("/abc/def.mp3", "salty") == "c1b004bb845ccda5caf6bfd7e0c63a1d"


def test_токен_достаётся_из_ссылки_после_входа() -> None:
    url = "https://music.yandex.ru/#access_token=AQAAAsecret&token_type=bearer"
    assert extract_access_token(url) == "AQAAAsecret"


def test_токен_достаётся_из_голого_значения() -> None:
    assert extract_access_token("  AQAAAsecret  ") == "AQAAAsecret"


def test_пустой_ввод_не_даёт_токена() -> None:
    assert extract_access_token("") == ""
    assert extract_access_token("   ") == ""


def test_имя_файла_собирается_из_отмеченных_частей() -> None:
    """Каждая часть включается отдельно — как настроил владелец."""
    from snipnest.yandex_music import TrackInfo

    track = TrackInfo(
        track_id="1",
        title="For Whom The Bell Tolls",
        artist="Metallica",
        album="Ride The Lightning",
        track_number=2,
    )
    only_title = MusicNameOptions(artist=False, title=True)
    assert only_title.file_name(track) == "For Whom The Bell Tolls"

    only_artist = MusicNameOptions(artist=True, title=False)
    assert only_artist.file_name(track) == "Metallica"

    both = MusicNameOptions(artist=True, title=True)
    assert both.file_name(track) == "Metallica - For Whom The Bell Tolls"

    with_album = MusicNameOptions(artist=True, title=True, album=True, track_number=True)
    assert with_album.file_name(track) == (
        "Metallica - For Whom The Bell Tolls - Ride The Lightning - 2"
    )


def test_имя_файла_без_частей_не_пустое() -> None:
    from snipnest.yandex_music import TrackInfo

    track = TrackInfo(track_id="42")
    name = MusicNameOptions(artist=False, title=False).file_name(track)
    assert name == "track-42"


def test_в_имени_файла_нет_запрещённых_знаков() -> None:
    assert sanitize_name('AC/DC: "Rock" <live>?') == "AC_DC_ _Rock_ _live__"
    assert sanitize_name("  трек  ") == "трек"
    assert sanitize_name("имя.") == "имя"


def test_форматы_музыки_включают_вариант_как_отдал_яндекс() -> None:
    assert MUSIC_FORMATS[0].id == "native"
    assert MUSIC_FORMATS[0].extension == ""
    assert [fmt.id for fmt in MUSIC_FORMATS[1:]] == ["mp3", "m4a", "opus", "flac", "wav"]
    assert music_format_by_id("native") is not None
    assert music_format_by_id("flac") is not None
    assert music_format_by_id("нет-такого") is None
