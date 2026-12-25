"""Клиент Яндекс.Музыки: сведения о треках, ссылка на файл, скачивание.

Отдельно от :mod:`snipnest.yandex_music`, где лежат разбор ссылки и подписи:
здесь только разговор с API — что спросить и что из ответа понять.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from collections.abc import Mapping
from typing import Any

from .yandex_music import (
    API_BASE,
    LOSSLESS_CODECS,
    MOBILE_CLIENT,
    TRANSPORTS,
    AudioSource,
    Collection,
    HttpResponse,
    TrackInfo,
    Transport,
    UrllibTransport,
    YandexMusicError,
    YandexMusicLink,
    YandexMusicLinkKind,
    lossless_sign,
    mp3_sign,
)

__all__ = ["YandexMusicClient"]


class YandexMusicClient:
    """Клиент Яндекс.Музыки: сведения о треках, ссылка на файл, скачивание."""

    def __init__(self, token: str, transport: Transport | None = None) -> None:
        self._token = token.strip()
        self._transport = transport if transport is not None else UrllibTransport()

    # -- сведения ------------------------------------------------------------

    def collection(self, link: YandexMusicLink) -> Collection:
        """Собрание по ссылке: треки и его название.

        У альбома, плейлиста и артиста есть название — по нему заводится
        подпапка. У одиночного трека названия нет.
        """
        if link.kind is YandexMusicLinkKind.TRACK:
            return Collection(tracks=(self.track(link.track_id, link.album_id),))
        if link.kind is YandexMusicLinkKind.ALBUM:
            data = self._get(f"/albums/{link.album_id}/with-tracks")
            tracks: list[TrackInfo] = []
            for volume in data.get("volumes") or []:
                for raw in volume:
                    track = _shape_track(raw, link.album_id)
                    if track.track_id:
                        tracks.append(track)
            return Collection(title=str(data.get("title") or ""), tracks=tuple(tracks))
        if link.kind is YandexMusicLinkKind.PLAYLIST:
            if link.owner:
                data = self._get(f"/users/{link.owner}/playlists/{link.playlist_id}")
            else:
                data = self._get(f"/playlist/{link.playlist_id}")
            tracks = [
                track
                for raw in (data.get("tracks") or [])
                for track in (_shape_track(raw.get("track") or raw),)
                if track.track_id
            ]
            return Collection(title=str(data.get("title") or ""), tracks=tuple(tracks))
        if link.kind is YandexMusicLinkKind.ARTIST:
            return self._artist_collection(link.artist_id)
        raise YandexMusicError(f"вид ссылки не поддерживается: {link.kind}")

    def _artist_collection(self, artist_id: str) -> Collection:
        """Треки артиста: их может быть много, поэтому страницами."""
        tracks: list[TrackInfo] = []
        page = 0
        while True:
            data = self._get(f"/artists/{artist_id}/tracks?page={page}")
            batch = [_shape_track(raw) for raw in (data.get("tracks") or [])]
            tracks.extend(track for track in batch if track.track_id)
            pager = data.get("pager") or {}
            total = int(pager.get("total") or 0)
            if not batch or len(tracks) >= total:
                break
            page += 1
        details = self._get(f"/artists/{artist_id}")
        return Collection(title=_artist_name(details), tracks=tuple(tracks))

    def track(self, track_id: str, album_id: str = "") -> TrackInfo:
        """Сведения об одном треке."""
        body = urllib.parse.urlencode({"track-ids": track_id}).encode("utf-8")
        data = self._post("/tracks", body)
        if not isinstance(data, list) or not data:
            raise YandexMusicError(f"Яндекс не отдал сведения о треке {track_id}")
        return _shape_track(data[0], album_id)

    def lyrics(self, track_id: str) -> str:
        """Текст песни. Пустая строка — текста нет или он не отдался."""
        try:
            data = self._get(f"/tracks/{track_id}/supplement")
        except YandexMusicError:
            return ""
        lyrics = data.get("lyrics")
        if not isinstance(lyrics, dict):
            return ""
        return str(lyrics.get("fullLyrics") or lyrics.get("lyrics") or "")

    def cover(self, cover_uri: str) -> bytes | None:
        """Обложка трека. None, если обложки нет."""
        if not cover_uri:
            return None
        url = cover_uri if cover_uri.startswith("http") else f"https://{cover_uri}"
        url = url.replace("%%", "600x600")
        try:
            response = self._transport.request("GET", url, headers=self._headers(authorized=False))
        except OSError:
            return None
        if response.status != 200 or not response.body:
            return None
        return response.body

    # -- файл ----------------------------------------------------------------

    def audio_source(self, track: TrackInfo) -> AudioSource:
        """Ссылка на файл трека: lossless, если Яндекс его отдал, иначе mp3."""
        lossless = self._lossless_source(track)
        if lossless is not None:
            return lossless
        return self._mp3_source(track)

    def download_options(self, track_id: str) -> list[dict[str, Any]]:
        """Варианты файла трека: кодеки, битрейты и ссылки.

        Отрывок (preview) — это не трек: без полного доступа Яндекс отдаёт
        только его.
        """
        options = self._get(f"/tracks/{track_id}/download-info")
        if not isinstance(options, list):
            return []
        return [item for item in options if isinstance(item, dict)]

    def _lossless_source(self, track: TrackInfo) -> AudioSource | None:
        """Lossless-поток, если он есть. None — мастера у трека нет."""
        import time

        timestamp = int(time.time())
        query = urllib.parse.urlencode(
            {
                "ts": timestamp,
                "trackId": track.track_id,
                "quality": "lossless",
                "codecs": LOSSLESS_CODECS,
                "transports": TRANSPORTS,
                "sign": lossless_sign(timestamp, track.track_id),
            }
        )
        try:
            data = self._get(f"/get-file-info?{query}")
        except YandexMusicError:
            return None
        info = data.get("downloadInfo") or {}
        codec = str(info.get("codec") or "").lower()
        urls = info.get("urls") or []
        key = str(info.get("key") or "")
        if codec not in {"flac", "flac-mp4"} or not urls or not key:
            return None
        bitrate = info.get("bitrate")
        return AudioSource(
            url=str(urls[0]),
            codec=codec,
            bitrate=int(bitrate) if isinstance(bitrate, int) else None,
            key=key,
            extension="flac",
        )

    def _mp3_source(self, track: TrackInfo) -> AudioSource:
        """Открытый mp3: лучший из доступных."""
        options = self.download_options(track.track_id)
        usable = [item for item in options if not item.get("preview")]
        if not usable:
            raise YandexMusicError(
                "Яндекс отдал для этого трека только 30-секундный отрывок: "
                "токен не даёт доступа к полному файлу (нужна подписка Плюс)"
            )
        best = max(usable, key=lambda item: int(item.get("bitrateInKbps") or 0))
        info_url = str(best.get("downloadInfoUrl") or "")
        if not info_url:
            raise YandexMusicError("Яндекс не отдал ссылку на файл трека")
        separator = "&" if "?" in info_url else "?"
        response = self._transport.request(
            "GET",
            f"{info_url}{separator}format=json",
            headers=self._headers(authorized=False),
        )
        if response.status != 200:
            raise YandexMusicError(f"Яндекс не отдал ссылку на файл трека (код {response.status})")
        details = _parse_file_details(response.body)
        sign = mp3_sign(details["path"], details["salt"])
        url = f"https://{details['host']}/get-mp3/{sign}/{details['timestamp']}{details['path']}"
        bitrate = best.get("bitrateInKbps")
        return AudioSource(
            url=url,
            codec="mp3",
            bitrate=int(bitrate) if isinstance(bitrate, int) else None,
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
        """Скачать поток в файл. Возвращает путь к файлу.

        Поток с ключом приходит зашифрованным: он расшифровывается на лету.
        """
        response = self._transport.stream(source.url, self._headers(authorized=False))
        cipher = _new_aes_ctr(source.key) if source.key else None
        try:
            with open(destination, "wb") as handle:
                while True:
                    if cancelled is not None and cancelled():
                        raise YandexMusicError("загрузка остановлена")
                    chunk = response.read(256 * 1024)
                    if not chunk:
                        break
                    handle.write(cipher.decrypt(chunk) if cipher is not None else chunk)
                    if on_chunk is not None:
                        on_chunk(len(chunk))
        finally:
            response.close()
        return destination

    # -- внутреннее ----------------------------------------------------------

    def _headers(self, *, authorized: bool = True) -> dict[str, str]:
        """Заголовки запроса к API."""
        headers = {
            "Accept": "application/json",
            "User-Agent": "snipnest",
            "X-Yandex-Music-Client": MOBILE_CLIENT,
        }
        if authorized and self._token:
            headers["Authorization"] = f"OAuth {self._token}"
        return headers

    def _get(self, path: str) -> Any:
        """GET к API: ответ разобран, ошибка — исключение."""
        response = self._transport.request("GET", f"{API_BASE}{path}", headers=self._headers())
        return _unwrap(response)

    def _post(self, path: str, body: bytes) -> Any:
        """POST к API: ответ разобран, ошибка — исключение."""
        headers = self._headers()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        response = self._transport.request("POST", f"{API_BASE}{path}", body=body, headers=headers)
        return _unwrap(response)


def _unwrap(response: HttpResponse) -> Any:
    """Разобрать ответ API: «result» — это данные, «error» — отказ."""
    try:
        data = json.loads(response.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise YandexMusicError(f"Яндекс ответил неразборчиво (код {response.status})") from exc
    if response.status != 200:
        error = data.get("error") if isinstance(data, dict) else None
        detail = ""
        if isinstance(error, dict):
            detail = str(error.get("message") or error.get("name") or "")
        raise YandexMusicError(
            f"Яндекс.Музыка отказала (код {response.status})" + (f": {detail}" if detail else "")
        )
    if isinstance(data, dict) and "result" in data:
        return data["result"]
    return data


def _shape_track(raw: Mapping[str, Any], default_album: str = "") -> TrackInfo:
    """Сведения о треке из ответа API."""
    albums = raw.get("albums") or []
    album = albums[0] if albums and isinstance(albums[0], dict) else {}
    position = album.get("trackPosition") or {}
    title = str(raw.get("title") or "")
    version = str(raw.get("version") or "")
    if version and version not in title:
        title = f"{title} ({version})"
    artists = ", ".join(
        str(item.get("name") or "") for item in (raw.get("artists") or []) if item.get("name")
    )
    album_artists = ", ".join(
        str(item.get("name") or "") for item in (album.get("artists") or []) if item.get("name")
    )
    year = album.get("year")
    total = album.get("trackCount")
    duration = raw.get("durationMs")
    return TrackInfo(
        track_id=str(raw.get("id") or raw.get("realId") or ""),
        title=title,
        artist=artists,
        album=str(album.get("title") or default_album),
        album_artist=album_artists,
        year=int(year) if isinstance(year, int) else None,
        track_number=_int_or_none(position.get("index")),
        track_total=_int_or_none(total),
        disc_number=_int_or_none(position.get("volume")),
        duration_ms=_int_or_none(duration),
        cover_uri=str(raw.get("coverUri") or album.get("coverUri") or ""),
        available=bool(raw.get("available", True)),
    )


def _artist_name(data: Mapping[str, Any]) -> str:
    """Имя артиста из его сведений."""
    artist = data.get("artist")
    if isinstance(artist, dict):
        return str(artist.get("name") or "")
    return str(data.get("name") or "")


def _int_or_none(value: Any) -> int | None:
    """Число из ответа API. None, если значения нет."""
    return int(value) if isinstance(value, int) else None


def _parse_file_details(body: bytes) -> dict[str, str]:
    """Хост, путь, метка и соль из ответа на запрос ссылки на файл."""
    text = body.decode("utf-8", errors="replace")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        data = {}
    values = {
        "host": str(data.get("host") or ""),
        "path": str(data.get("path") or ""),
        "timestamp": str(data.get("ts") or ""),
        "salt": str(data.get("s") or ""),
    }
    if not values["host"] or not values["path"]:
        for name in ("host", "path", "ts", "s"):
            match = re.search(rf"<{name}>(.*?)</{name}>", text)
            if match is not None:
                values[name] = match.group(1)
    if not values["host"] or not values["path"]:
        raise YandexMusicError("Яндекс не отдал ссылку на файл трека")
    return values


def _new_aes_ctr(key_hex: str) -> Any:
    """Расшифровщик AES-CTR: поток lossless приходит зашифрованным."""
    from Crypto.Cipher import AES

    return AES.new(key=bytes.fromhex(key_hex), nonce=bytes(12), mode=AES.MODE_CTR)
