"""Яндекс.Музыка: разбор ссылок и клиент мобильного API.

Яндекс.Музыка — третий источник ссылок приложения. Скачивает её не внешний
бинарник, а этот модуль: у yt-dlp нет рабочего экстрактора Яндекс.Музыки
(старый веб-API Яндекс снёс в мае 2026), поэтому приложение говорит с
Яндексом напрямую — по мобильному API ``api.music.yandex.net`` с
OAuth-токеном владельца.

Модуль ничего не знает про Qt: он ходит в сеть, разбирает ответы и отдаёт
сведения о треках. Исполнитель загрузки — в соседнем модуле.

Виды ссылок, которые понимаются: трек (``/album/<альбом>/track/<трек>`` и
``/track/<трек>``), альбом (``/album/<альбом>``), плейлист (старый
``/users/<владелец>/playlists/<id>`` и новый ``/playlists/<uuid>``) и
страница артиста (``/artist/<id>/tracks``).
"""

from __future__ import annotations

import base64
import dataclasses
import enum
import hashlib
import hmac
import re
import urllib.parse
from collections.abc import Mapping
from typing import Any, Protocol

__all__ = [
    "API_BASE",
    "AudioSource",
    "Collection",
    "HttpResponse",
    "MOBILE_CLIENT",
    "OAUTH_URL",
    "TrackInfo",
    "Transport",
    "UrllibTransport",
    "YandexMusicError",
    "YandexMusicLink",
    "YandexMusicLinkKind",
    "extract_access_token",
    "lossless_sign",
    "mp3_sign",
    "parse_yandex_music_link",
]

#: Мобильный API Яндекс.Музыки.
API_BASE = "https://api.music.yandex.net"

#: Страница входа Яндекса, выдающая токен: приложение открывает её в браузере.
OAUTH_URL = "https://oauth.yandex.ru/authorize?response_type=token&client_id=23cabbbdc6cd418abb4b39c32c41195d"

#: Заголовок мобильного клиента: без него Яндекс не отдаёт lossless.
MOBILE_CLIENT = "YandexMusicAndroid/24023621"

#: Соль подписи ссылки на mp3.
SIGN_SALT = "XGRlBW9FXlekgbPrRHuSiA"

#: Ключ подписи lossless-запроса.
LOSSLESS_KEY = b"p93jhgh689SBReK6ghtw62"

#: Кодеки lossless-запроса: Яндекс отдаёт лучший из доступных.
LOSSLESS_CODECS = "flac,flac-mp4,mp3,aac,he-aac,aac-mp4,he-aac-mp4"

#: Транспорт lossless-потока.
TRANSPORTS = "encraw"

#: Домены Яндекс.Музыки.
_HOSTS = frozenset(
    {
        "music.yandex.ru",
        "music.yandex.com",
        "music.yandex.kz",
        "music.yandex.by",
        "music.yandex.ua",
    }
)

_TRACK_IN_ALBUM = re.compile(r"^/album/(\d+)/track/(\d+)$")
_TRACK = re.compile(r"^/track/(\d+)$")
_ALBUM = re.compile(r"^/album/(\d+)$")
_OWNER_PLAYLIST = re.compile(r"^/users/([^/]+)/playlists/(\d+)$")
_UUID_PLAYLIST = re.compile(r"^/playlists/([0-9a-z.-]{8,64})$", re.IGNORECASE)
_ARTIST = re.compile(r"^/artist/(\d+)(?:/(tracks))?$")
_ARTIST_ALBUMS = re.compile(r"^/artist/(\d+)/albums$")


class YandexMusicLinkKind(enum.Enum):
    """Вид ссылки Яндекс.Музыки."""

    TRACK = "track"
    ALBUM = "album"
    PLAYLIST = "playlist"
    ARTIST = "artist"


@dataclasses.dataclass(frozen=True)
class YandexMusicLink:
    """Разобранная ссылка Яндекс.Музыки."""

    kind: YandexMusicLinkKind
    url: str
    track_id: str = ""
    album_id: str = ""
    owner: str = ""
    playlist_id: str = ""
    artist_id: str = ""


@dataclasses.dataclass(frozen=True)
class TrackInfo:
    """Сведения о треке."""

    track_id: str
    title: str = ""
    artist: str = ""
    album: str = ""
    album_artist: str = ""
    year: int | None = None
    track_number: int | None = None
    track_total: int | None = None
    disc_number: int | None = None
    duration_ms: int | None = None
    cover_uri: str = ""
    available: bool = True


@dataclasses.dataclass(frozen=True)
class Collection:
    """Список треков и название собрания.

    У одиночного трека название пустое: он идёт прямо в папку, без подпапки.
    """

    title: str = ""
    tracks: tuple[TrackInfo, ...] = ()


@dataclasses.dataclass(frozen=True)
class AudioSource:
    """Готовый к скачиванию поток.

    ``key`` — шестнадцатеричный ключ расшифровки: поток lossless приходит
    зашифрованным, и без расшифровки файл нечитаем. Пустой ключ — поток
    открытый.
    """

    url: str
    codec: str = "mp3"
    bitrate: int | None = None
    key: str = ""
    extension: str = "mp3"


class YandexMusicError(RuntimeError):
    """Яндекс.Музыка отказала или ответила не тем, чего ждали."""


@dataclasses.dataclass(frozen=True)
class HttpResponse:
    """Ответ сервера."""

    status: int
    body: bytes
    headers: Mapping[str, str] = dataclasses.field(default_factory=dict)


class StreamResponse(Protocol):
    """Поток ответа: читается кусками."""

    @property
    def headers(self) -> Mapping[str, str]: ...

    def read(self, size: int) -> bytes: ...

    def close(self) -> None: ...


class Transport(Protocol):
    """Как модуль ходит в сеть.

    Отдельный протокол нужен, чтобы тесты проверяли клиент без сети: тест
    подставляет свою заглушку и отдаёт заготовленные ответы.
    """

    def request(
        self,
        method: str,
        url: str,
        *,
        body: bytes | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> HttpResponse: ...

    def stream(self, url: str, headers: Mapping[str, str]) -> StreamResponse: ...


class UrllibTransport:
    """Ходьба в сеть через стандартную библиотеку."""

    def __init__(self, timeout: float = 30.0) -> None:
        """Таймаут запроса, секунды."""
        self.timeout = timeout

    def request(
        self,
        method: str,
        url: str,
        *,
        body: bytes | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> HttpResponse:
        import urllib.error
        import urllib.request

        request = urllib.request.Request(url, data=body, method=method)
        for name, value in (headers or {}).items():
            request.add_header(name, value)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return HttpResponse(
                    status=response.status,
                    body=response.read(),
                    headers=dict(response.headers.items()),
                )
        except urllib.error.HTTPError as exc:
            return HttpResponse(status=exc.code, body=exc.read(), headers=dict(exc.headers.items()))

    def stream(self, url: str, headers: Mapping[str, str]) -> StreamResponse:
        import urllib.request

        request = urllib.request.Request(url)
        for name, value in headers.items():
            request.add_header(name, value)
        response = urllib.request.urlopen(request, timeout=self.timeout)
        return _UrllibStream(response)


class _UrllibStream:
    """Поток ответа urllib: куски и заголовки."""

    def __init__(self, response: Any) -> None:
        self._response = response
        self.headers = {str(key): str(value) for key, value in response.headers.items()}

    def read(self, size: int) -> bytes:
        chunk: bytes = self._response.read(size)
        return chunk

    def close(self) -> None:
        self._response.close()


def parse_yandex_music_link(url: str) -> YandexMusicLink | None:
    """Разобрать ссылку Яндекс.Музыки. None, если это не она.

    Метки в конце ссылки (``?utm_source=web``) на разбор не влияют.
    """
    normalized = url.strip()
    parsed = urllib.parse.urlparse(normalized)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or host not in _HOSTS:
        return None

    path = parsed.path.rstrip("/")
    match = _TRACK_IN_ALBUM.match(path)
    if match is not None:
        return YandexMusicLink(
            kind=YandexMusicLinkKind.TRACK,
            url=normalized,
            album_id=match.group(1),
            track_id=match.group(2),
        )
    match = _TRACK.match(path)
    if match is not None:
        return YandexMusicLink(
            kind=YandexMusicLinkKind.TRACK, url=normalized, track_id=match.group(1)
        )
    match = _ALBUM.match(path)
    if match is not None:
        return YandexMusicLink(
            kind=YandexMusicLinkKind.ALBUM, url=normalized, album_id=match.group(1)
        )
    match = _OWNER_PLAYLIST.match(path)
    if match is not None:
        return YandexMusicLink(
            kind=YandexMusicLinkKind.PLAYLIST,
            url=normalized,
            owner=match.group(1),
            playlist_id=match.group(2),
        )
    match = _UUID_PLAYLIST.match(path)
    if match is not None:
        return YandexMusicLink(
            kind=YandexMusicLinkKind.PLAYLIST, url=normalized, playlist_id=match.group(1)
        )
    match = _ARTIST.match(path)
    if match is not None:
        return YandexMusicLink(
            kind=YandexMusicLinkKind.ARTIST, url=normalized, artist_id=match.group(1)
        )
    if _ARTIST_ALBUMS.match(path) is not None:
        raise YandexMusicError(
            "Яндекс.Музыка не отдаёт альбомы артиста: ссылка вида /artist/<id>/albums "
            "не поддерживается, берите треки артиста — /artist/<id>/tracks"
        )
    return None


def extract_access_token(text: str) -> str:
    """Достать токен из того, что вставил владелец.

    Вставить можно и готовый токен, и ссылку, которой Яндекс закончил вход:
    токен лежит в её хвосте (``#access_token=...&token_type=bearer``). Строка
    вида ``TOKEN: y0_...`` — тоже: метка отбрасывается.
    Пустая строка — токена в тексте нет.
    """
    trimmed = text.strip()
    if not trimmed:
        return ""
    if "access_token=" in trimmed:
        tail = trimmed.split("access_token=", 1)[1]
        return tail.split("&", 1)[0].split("#", 1)[0].strip()
    for line in trimmed.splitlines():
        line = line.strip()
        if not line:
            continue
        if ":" in line and line.split(":", 1)[0].strip().upper() == "TOKEN":
            return line.split(":", 1)[1].strip()
        return line.split()[0] if line.split() else ""
    return ""


def lossless_sign(timestamp: int, track_id: str) -> str:
    """Подпись lossless-запроса: base64(HMAC-SHA256) без последнего символа."""
    message = f"{timestamp}{track_id}lossless{LOSSLESS_CODECS.replace(',', '')}{TRANSPORTS}"
    digest = hmac.new(LOSSLESS_KEY, message.encode("utf-8"), hashlib.sha256).digest()
    return base64.b64encode(digest).decode("ascii")[:-1]


def mp3_sign(path: str, salt: str) -> str:
    """Подпись ссылки на mp3: md5 от соли, пути и соли Яндекса."""
    return hashlib.md5((SIGN_SALT + path[1:] + salt).encode("utf-8")).hexdigest()
