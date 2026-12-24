"""Теги, обложка и текст песни в музыкальном файле.

Файл для проверки — настоящий mp3: его заголовок пишет сам mutagen, а теги
потом читаются им же.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from snipnest.music_tags import detect_container, write_tags
from snipnest.yandex_music import TrackInfo

TRACK = TrackInfo(
    track_id="32307659",
    title="For Whom The Bell Tolls",
    artist="Metallica",
    album="Ride The Lightning",
    album_artist="Metallica",
    year=1984,
    track_number=2,
    track_total=12,
    disc_number=1,
)


def _mp3(path: Path) -> Path:
    """Настоящий mp3-заголовок: дальше теги допишет mutagen."""
    path.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x00" * 64)
    return path


def _flac_header() -> bytes:
    """Настоящий flac-заголовок: «fLaC» и блок STREAMINFO."""
    import struct

    stream_info = struct.pack(">HH", 4096, 4096) + b"\x00\x00\x00" + b"\x00\x00\x00"
    stream_info += struct.pack(">Q", (44100 << 44) | (1 << 41) | (15 << 36))
    stream_info += b"\x00" * 16
    return b"fLaC" + bytes([0x80]) + len(stream_info).to_bytes(3, "big") + stream_info


def test_контейнер_определяется_по_волшебным_байтам(tmp_path: Path) -> None:
    mp3 = _mp3(tmp_path / "track.mp3")
    assert detect_container(mp3) == "mp3"
    assert detect_container(tmp_path / "нет-файла.mp3") == ""


def test_в_mp3_записываются_теги_и_текст_песни(tmp_path: Path) -> None:
    from mutagen.id3 import ID3

    path = _mp3(tmp_path / "track.mp3")
    write_tags(path, TRACK, lyrics="И в тишине слышно сердце")

    tags = ID3(path)
    assert tags["TIT2"].text == ["For Whom The Bell Tolls"]
    assert tags["TPE1"].text == ["Metallica"]
    assert tags["TALB"].text == ["Ride The Lightning"]
    assert tags["TRCK"].text == ["2/12"]
    lyrics = tags.getall("USLT")
    assert lyrics and lyrics[0].text == "И в тишине слышно сердце"


def test_обложка_встраивается_в_mp3(tmp_path: Path) -> None:
    from mutagen.id3 import ID3

    path = _mp3(tmp_path / "track.mp3")
    write_tags(path, TRACK, cover=b"\xff\xd8\xff\xe0jpeg")

    tags = ID3(path)
    pictures = tags.getall("APIC")
    assert len(pictures) == 1
    assert pictures[0].data == b"\xff\xd8\xff\xe0jpeg"


def test_теги_в_flac(tmp_path: Path) -> None:
    """FLAC — отдельный контейнер: у него свои поля."""
    mutagen_flac = pytest.importorskip("mutagen.flac")

    path = tmp_path / "track.flac"
    path.write_bytes(_flac_header())
    write_tags(path, TRACK, lyrics="Слова песни")

    audio = mutagen_flac.FLAC(path)
    assert audio["title"] == ["For Whom The Bell Tolls"]
    assert audio["artist"] == ["Metallica"]
    assert audio["lyrics"] == ["Слова песни"]


def test_контейнер_flac_определяется_по_заголовку(tmp_path: Path) -> None:
    path = tmp_path / "track.flac"
    path.write_bytes(_flac_header())
    assert detect_container(path) == "flac"
