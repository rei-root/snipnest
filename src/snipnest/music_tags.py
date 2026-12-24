"""Теги, обложка и текст песни в музыкальном файле.

Запись тегов — через mutagen: он умеет ID3 (mp3), VorbisComment (flac) и
MP4-атомы (m4a), и не требует внешних программ. Обложка и текст песни
пишутся, только если владелец их включил.

Контейнер определяется по волшебным байтам файла, а не по расширению:
Яндекс зовёт FLAC-в-MP4 «flac», но это MP4 — и файл должен лежать с
правильным расширением.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .yandex_music import TrackInfo

__all__ = ["detect_container", "write_tags"]

#: Расширения, которые понимает mutagen как музыку.
_MP3 = "mp3"
_FLAC = "flac"
_M4A = "m4a"


def detect_container(path: Path) -> str:
    """Что за файл на самом деле: mp3, flac, m4a или пустая строка."""
    try:
        with open(path, "rb") as handle:
            head = handle.read(12)
    except OSError:
        return ""
    if head[:4] == b"fLaC":
        return _FLAC
    if len(head) >= 8 and head[4:8] == b"ftyp":
        return _M4A
    if head[:3] == b"ID3":
        return _MP3
    if len(head) >= 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0:
        return _MP3
    return ""


def write_tags(
    path: Path,
    track: TrackInfo,
    *,
    cover: bytes | None = None,
    lyrics: str = "",
) -> None:
    """Записать теги трека. Ошибка тегирования не валит скачивание.

    Файл к этому моменту уже на диске: лучше потерять обложку, чем файл.
    """
    container = detect_container(path)
    if container == _MP3:
        _write_mp3(path, track, cover=cover, lyrics=lyrics)
    elif container == _FLAC:
        _write_flac(path, track, cover=cover, lyrics=lyrics)
    elif container == _M4A:
        _write_m4a(path, track, cover=cover, lyrics=lyrics)


def _write_mp3(path: Path, track: TrackInfo, *, cover: bytes | None, lyrics: str) -> None:
    """Теги ID3: mp3 в mp3."""
    from mutagen.id3 import (
        APIC,
        ID3,
        TALB,
        TDRC,
        TIT2,
        TPE1,
        TPE2,
        TPOS,
        TRCK,
        USLT,
        ID3NoHeaderError,
    )

    try:
        audio = ID3(path)
    except ID3NoHeaderError:
        audio = ID3()
    audio.delall("APIC")
    _id3_text(audio, TIT2, track.title)
    _id3_text(audio, TPE1, track.artist)
    _id3_text(audio, TALB, track.album)
    _id3_text(audio, TPE2, track.album_artist)
    if track.year is not None:
        _id3_text(audio, TDRC, str(track.year))
    if track.track_number is not None:
        number = str(track.track_number)
        if track.track_total:
            number = f"{number}/{track.track_total}"
        _id3_text(audio, TRCK, number)
    if track.disc_number is not None:
        _id3_text(audio, TPOS, str(track.disc_number))
    if lyrics.strip():
        audio.delall("USLT")
        audio.add(USLT(encoding=1, lang="rus", desc="", text=lyrics.strip()))
    if cover:
        audio.add(APIC(encoding=0, mime="image/jpeg", type=3, desc="", data=cover))
    audio.save(path, v2_version=3)


def _id3_text(audio: Any, frame: Any, value: str) -> None:
    """Добавить текстовый кадр ID3, если значение не пустое.

    encoding=1 — UTF-16: такой тег читают и Windows, и все остальные
    проигрыватели. UTF-8 в ID3v2.3 невалиден.
    """
    if not value.strip():
        return
    audio.add(frame(encoding=1, text=value))


def _write_flac(path: Path, track: TrackInfo, *, cover: bytes | None, lyrics: str) -> None:
    """Теги VorbisComment: flac во flac."""
    from mutagen.flac import FLAC, Picture

    audio = FLAC(path)
    _flac_text(audio, "title", track.title)
    _flac_text(audio, "artist", track.artist)
    _flac_text(audio, "album", track.album)
    _flac_text(audio, "albumartist", track.album_artist)
    if track.year is not None:
        _flac_text(audio, "date", str(track.year))
    if track.track_number is not None:
        _flac_text(audio, "tracknumber", str(track.track_number))
    if track.disc_number is not None:
        _flac_text(audio, "discnumber", str(track.disc_number))
    if lyrics.strip():
        audio["lyrics"] = lyrics.strip()
    if cover:
        picture = Picture()
        picture.type = 3
        picture.mime = "image/jpeg"
        picture.data = cover
        audio.clear_pictures()
        audio.add_picture(picture)
    audio.save()


def _flac_text(audio: Any, key: str, value: str) -> None:
    """Записать поле VorbisComment, если значение не пустое."""
    if value.strip():
        audio[key] = value


def _write_m4a(path: Path, track: TrackInfo, *, cover: bytes | None, lyrics: str) -> None:
    """Теги MP4-атомов: m4a в m4a."""
    from mutagen.mp4 import MP4, MP4Cover

    audio = MP4(path)
    _mp4_text(audio, "\xa9nam", track.title)
    _mp4_text(audio, "\xa9ART", track.artist)
    _mp4_text(audio, "\xa9alb", track.album)
    _mp4_text(audio, "aART", track.album_artist)
    if track.year is not None:
        _mp4_text(audio, "\xa9day", str(track.year))
    if track.track_number is not None:
        audio["trkn"] = [(track.track_number, track.track_total or 0)]
    if track.disc_number is not None:
        audio["disk"] = [(track.disc_number, 0)]
    if lyrics.strip():
        audio["\xa9lyr"] = lyrics.strip()
    if cover:
        audio["covr"] = [MP4Cover(cover, imageformat=MP4Cover.FORMAT_JPEG)]
    audio.save()


def _mp4_text(audio: Any, key: str, value: str) -> None:
    """Записать атом MP4, если значение не пустое."""
    if value.strip():
        audio[key] = value
