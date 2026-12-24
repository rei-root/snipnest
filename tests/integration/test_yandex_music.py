"""Клиент Яндекс.Музыки против подставного сервера.

Сети здесь нет: подставной транспорт отдаёт заготовленные ответы Яндекса, и
проверяется разбор ответа, подписи и расшифровка потока.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from snipnest.yandex_music import (
    AudioSource,
    HttpResponse,
    TrackInfo,
    YandexMusicError,
    parse_yandex_music_link,
)
from snipnest.yandex_music_client import YandexMusicClient

TRACK = {
    "id": "32307659",
    "realId": "32307659",
    "title": "For Whom The Bell Tolls",
    "durationMs": 343000,
    "artists": [{"name": "Metallica"}],
    "albums": [
        {
            "id": "3935392",
            "title": "Ride The Lightning",
            "year": 1984,
            "artists": [{"name": "Metallica"}],
            "trackCount": 12,
            "trackPosition": {"index": 2, "volume": 1},
            "coverUri": "avatars.yandex.net/get-music/cover.jpg",
        }
    ],
}


class FakeStream:
    """Поток подставного сервера."""

    def __init__(self, data: bytes) -> None:
        self._data = data
        self.headers = {"Content-Length": str(len(data))}

    def read(self, size: int) -> bytes:
        chunk, self._data = self._data[:size], self._data[size:]
        return chunk

    def close(self) -> None:
        """Закрывать нечего."""


class FakeTransport:
    """Подставной сервер Яндекса: отвечает по куску адреса."""

    def __init__(self, responses: dict[str, Any], stream: bytes = b"") -> None:
        self.responses = responses
        self.stream_data = stream
        self.requests: list[tuple[str, str]] = []

    def request(
        self,
        method: str,
        url: str,
        *,
        body: bytes | None = None,
        headers: Any = None,
    ) -> HttpResponse:
        self.requests.append((method, url))
        for marker, payload in self.responses.items():
            if marker in url:
                if isinstance(payload, bytes):
                    return HttpResponse(200, payload)
                return HttpResponse(200, json.dumps(payload).encode("utf-8"))
        return HttpResponse(404, b'{"error": {"name": "not-found"}}')

    def stream(self, url: str, headers: Any) -> FakeStream:
        self.requests.append(("GET", url))
        return FakeStream(self.stream_data)


def _client(
    responses: dict[str, Any], stream: bytes = b""
) -> tuple[YandexMusicClient, FakeTransport]:
    transport = FakeTransport(responses, stream)
    return YandexMusicClient("token", transport=transport), transport


def test_альбом_даёт_собрание_с_названием_и_треками() -> None:
    client, _ = _client(
        {
            "/albums/3935392/with-tracks": {
                "result": {"title": "Ride The Lightning", "volumes": [[TRACK]]}
            }
        }
    )
    link = parse_yandex_music_link("https://music.yandex.ru/album/3935392")
    assert link is not None
    collection = client.collection(link)
    assert collection.title == "Ride The Lightning"
    assert len(collection.tracks) == 1
    track = collection.tracks[0]
    assert track.artist == "Metallica"
    assert track.album == "Ride The Lightning"
    assert track.year == 1984
    assert track.track_number == 2


def test_плейлист_по_uuid_даёт_свои_треки() -> None:
    client, _ = _client(
        {
            "/playlist/2aadd961-715d-adbf-9e53-0afbc8ffd871": {
                "result": {"title": "BreakCore", "tracks": [{"track": TRACK}]}
            }
        }
    )
    link = parse_yandex_music_link(
        "https://music.yandex.ru/playlists/2aadd961-715d-adbf-9e53-0afbc8ffd871"
    )
    assert link is not None
    collection = client.collection(link)
    assert collection.title == "BreakCore"
    assert len(collection.tracks) == 1


def test_старый_плейлист_берётся_у_владельца() -> None:
    client, transport = _client(
        {"/users/music.partners/playlists/1245": {"result": {"title": "Список", "tracks": []}}}
    )
    link = parse_yandex_music_link("https://music.yandex.ru/users/music.partners/playlists/1245")
    assert link is not None
    client.collection(link)
    assert any("/users/music.partners/playlists/1245" in url for _, url in transport.requests)


def test_треки_артиста_собираются_постранично() -> None:
    client, transport = _client(
        {
            "/artists/617526/tracks?page=0": {
                "result": {"pager": {"total": 3, "page": 0, "perPage": 2}, "tracks": [TRACK, TRACK]}
            },
            "/artists/617526/tracks?page=1": {
                "result": {"pager": {"total": 3, "page": 1, "perPage": 2}, "tracks": [TRACK]}
            },
            "/artists/617526": {"result": {"artist": {"name": "Артист"}}},
        }
    )
    link = parse_yandex_music_link("https://music.yandex.ru/artist/617526/tracks")
    assert link is not None
    collection = client.collection(link)
    assert collection.title == "Артист"
    assert len(collection.tracks) == 3
    assert any("page=1" in url for _, url in transport.requests)


def test_mp3_берётся_из_download_info_с_подписью() -> None:
    client, _ = _client(
        {
            "/tracks/32307659/download-info": {
                "result": [
                    {
                        "codec": "mp3",
                        "bitrateInKbps": 192,
                        "preview": False,
                        "downloadInfoUrl": "https://api.music.yandex.net/get-mp3/BLOB",
                    },
                    {
                        "codec": "mp3",
                        "bitrateInKbps": 320,
                        "preview": False,
                        "downloadInfoUrl": "https://api.music.yandex.net/get-mp3/BLOB",
                    },
                ]
            },
            "/get-mp3/BLOB": {
                "host": "storage.mds.yandex.net",
                "path": "/get-mp3/abc/track.mp3",
                "ts": "1700000000",
                "s": "salty",
            },
        }
    )
    track = TrackInfo(track_id="32307659")
    source = client.audio_source(track)
    assert source.codec == "mp3"
    assert source.bitrate == 320
    assert source.key == ""
    assert "/get-mp3/" in source.url
    assert source.url.startswith("https://storage.mds.yandex.net/get-mp3/")


def test_lossless_берётся_когда_яндекс_его_отдал() -> None:
    client, _ = _client(
        {
            "/get-file-info": {
                "result": {
                    "downloadInfo": {
                        "codec": "flac",
                        "bitrate": 1411,
                        "key": "00112233445566778899aabbccddeeff",
                        "urls": ["https://storage.yandex.net/stream.flac"],
                    }
                }
            }
        }
    )
    track = TrackInfo(track_id="32307659")
    source = client.audio_source(track)
    assert source.codec == "flac"
    assert source.key == "00112233445566778899aabbccddeeff"
    assert source.extension == "flac"


def test_отрывок_без_полного_трека_объясняется() -> None:
    """Превью — это не трек: об этом лучше сказать прямо."""
    client, _ = _client(
        {
            "/tracks/32307659/download-info": {
                "result": [
                    {
                        "codec": "mp3",
                        "bitrateInKbps": 192,
                        "preview": True,
                        "downloadInfoUrl": "https://api.music.yandex.net/get-mp3/BLOB",
                    }
                ]
            }
        }
    )
    with pytest.raises(YandexMusicError) as error:
        client.audio_source(TrackInfo(track_id="32307659"))
    assert "30-секундный" in str(error.value)


def test_отказ_яндекса_превращается_в_ошибку() -> None:
    transport = FakeTransport({})
    client = YandexMusicClient("token", transport=transport)
    with pytest.raises(YandexMusicError) as error:
        client.collection(parse_yandex_music_link("https://music.yandex.ru/album/1"))  # type: ignore[arg-type]
    assert "отказала" in str(error.value)


def test_зашифрованный_поток_расшифровывается(tmp_path: Path) -> None:
    """Поток lossless приходит зашифрованным: на диск ложится открытый файл."""
    from Crypto.Cipher import AES

    payload = b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x00" * 32
    key = bytes.fromhex("00112233445566778899aabbccddeeff")
    cipher = AES.new(key=key, nonce=bytes(12), mode=AES.MODE_CTR)
    encrypted = cipher.encrypt(payload)

    client, _ = _client({}, stream=encrypted)
    source = AudioSource(url="https://storage.yandex.net/stream", codec="flac", key=key.hex())
    target = tmp_path / "track.mp3"
    client.download(source, target)
    assert target.read_bytes() == payload


def test_текст_песни_берётся_из_дополнения() -> None:
    client, _ = _client(
        {"/tracks/32307659/supplement": {"result": {"lyrics": {"fullLyrics": "Слова песни"}}}}
    )
    assert client.lyrics("32307659") == "Слова песни"


def test_обложка_берётся_по_адресу() -> None:
    client, _ = _client({"avatars.yandex.net": b"\xff\xd8\xff\xe0jpeg"})
    cover = client.cover("avatars.yandex.net/get-music/cover.jpg")
    assert cover == b"\xff\xd8\xff\xe0jpeg"
