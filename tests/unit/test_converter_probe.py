"""Свойства файла: ffprobe читает разрешение, длительность и кодеки.

Требования, которые закрывают эти проверки:

* R3 — требования: перед конвертацией показываются свойства файла.
"""

from __future__ import annotations

import json

from snipnest.convert.probe import parse_probe_payload
from snipnest.convert.targets import MediaKind

VIDEO_PAYLOAD = json.dumps(
    {
        "streams": [
            {"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080},
            {"codec_type": "audio", "codec_name": "aac"},
        ],
        "format": {"duration": "12.500000", "size": "1048576"},
    },
)

AUDIO_PAYLOAD = json.dumps(
    {
        "streams": [{"codec_type": "audio", "codec_name": "mp3"}],
        "format": {"duration": "61.0", "size": "1024"},
    },
)

IMAGE_PAYLOAD = json.dumps(
    {
        "streams": [{"codec_type": "video", "codec_name": "png", "width": 400, "height": 300}],
        "format": {"size": "2048"},
    },
)


def test_свойства_видео_читаются() -> None:
    """R3: у видео видны разрешение, длительность и кодеки."""
    info = parse_probe_payload(VIDEO_PAYLOAD)

    assert info is not None
    assert info.kind is MediaKind.VIDEO
    assert info.width == 1920
    assert info.height == 1080
    assert info.duration == 12.5
    assert info.size == 1048576
    assert info.video_codec == "h264"


def test_свойства_звука_читаются() -> None:
    """R3: у звука видны длительность и кодек."""
    info = parse_probe_payload(AUDIO_PAYLOAD)

    assert info is not None
    assert info.kind is MediaKind.AUDIO
    assert info.duration == 61.0
    assert info.audio_codec == "mp3"


def test_картинка_от_видео_отличается_от_видео() -> None:
    """R3: картинка и видео — разные типы файлов."""
    info = parse_probe_payload(IMAGE_PAYLOAD)

    assert info is not None
    assert info.kind is MediaKind.IMAGE
    assert info.dimensions_label == "400×300"


def test_битый_ответ_не_роняет_разбор() -> None:
    """R3: нечитаемый ответ ffprobe не должен ронять приложение."""
    assert parse_probe_payload("не json") is None
    assert parse_probe_payload("[]") is None


def test_пустое_значение_считается_нулём() -> None:
    """R3: пустая длительность — это ноль, а не ошибка."""
    payload = json.dumps(
        {
            "streams": [{"codec_type": "video", "codec_name": "h264", "width": 2, "height": 2}],
            "format": {"duration": "N/A", "size": ""},
        },
    )

    info = parse_probe_payload(payload)

    assert info is not None
    assert info.duration == 0.0
    assert info.size == 0
