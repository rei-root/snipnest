"""Каталог целевых форматов конвертера и правила перевода.

Требования, которые закрывают эти проверки:

* R3 — требования: переводить фото, звук и видео в выбранный формат;
* R4 — правила: перевод разрешён внутри типа и перекрёстно из видео;
* R6 — границы: фото в звук или видео не переводится.
"""

from __future__ import annotations

from pathlib import Path

from snipnest.convert.plan import conversion_supported, unsupported_reason
from snipnest.convert.targets import (
    AUDIO_TARGETS,
    IMAGE_TARGETS,
    VIDEO_TARGETS,
    MediaKind,
    detect_kind,
    target_by_id,
    targets_for,
)


def test_форматы_фото_перечислены() -> None:
    """R3: фото переводится в JPEG, PNG, WebP, BMP и TIFF."""
    assert [target.id for target in IMAGE_TARGETS] == ["jpeg", "png", "webp", "bmp", "tiff"]


def test_форматы_звука_перечислены() -> None:
    """R3: звук переводится в MP3, M4A, Opus, FLAC, WAV и OGG."""
    assert [target.id for target in AUDIO_TARGETS] == ["mp3", "m4a", "opus", "flac", "wav", "ogg"]


def test_форматы_видео_перечислены() -> None:
    """R3: видео переводится в MP4, WebM, MKV, MOV и AVI."""
    assert [target.id for target in VIDEO_TARGETS] == ["mp4", "webm", "mkv", "mov", "avi"]


def test_у_каждого_формата_есть_название_и_расширение() -> None:
    """R3: формат без расширения не назовёшь файлом на диске."""
    for target in (*IMAGE_TARGETS, *AUDIO_TARGETS, *VIDEO_TARGETS):
        assert target.title
        assert target.extension


def test_формат_ищется_по_идентификатору() -> None:
    """R3: формат выбирается по идентификатору, а не по строке в интерфейсе."""
    target = target_by_id("flac")

    assert target is not None
    assert target.kind is MediaKind.AUDIO
    assert target_by_id("нетакого") is None


def test_тип_файла_определяется_по_расширению() -> None:
    """R1: файлы берутся с диска, тип узнаётся по расширению."""
    assert detect_kind(Path("photo.JPG")) is MediaKind.IMAGE
    assert detect_kind(Path("song.flac")) is MediaKind.AUDIO
    assert detect_kind(Path("clip.mkv")) is MediaKind.VIDEO
    assert detect_kind(Path("notes.txt")) is None


def test_форматы_для_вида_файла() -> None:
    """R3: у каждого вида файла свой список форматов."""
    assert targets_for(MediaKind.IMAGE) == IMAGE_TARGETS
    assert targets_for(MediaKind.AUDIO) == AUDIO_TARGETS
    assert targets_for(MediaKind.VIDEO) == VIDEO_TARGETS


def test_перевод_внутри_типа_разрешён() -> None:
    """R4: фото в фото, звук в звук и видео в видео — можно."""
    assert conversion_supported(MediaKind.IMAGE, MediaKind.IMAGE)
    assert conversion_supported(MediaKind.AUDIO, MediaKind.AUDIO)
    assert conversion_supported(MediaKind.VIDEO, MediaKind.VIDEO)


def test_из_видео_можно_сделать_звук_и_кадр() -> None:
    """R4: перекрёстный перевод разрешён из видео."""
    assert conversion_supported(MediaKind.VIDEO, MediaKind.AUDIO)
    assert conversion_supported(MediaKind.VIDEO, MediaKind.IMAGE)


def test_из_фото_нельзя_сделать_звук() -> None:
    """R6: фото в звук не переводится — и владелец должен это понимать."""
    assert not conversion_supported(MediaKind.IMAGE, MediaKind.AUDIO)

    reason = unsupported_reason(MediaKind.IMAGE, MediaKind.AUDIO)

    assert "нельзя" in reason
    assert "фото" in reason


def test_форматы_без_потерь_помечены() -> None:
    """R4: FLAC и WAV хранят звук без потерь — битрейт у них не задаётся."""
    lossless = {target.id for target in AUDIO_TARGETS if target.lossless}

    assert lossless == {"flac", "wav"}
