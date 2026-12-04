"""Волна 3 — чистая логика: метаданные исходника и именованные пресеты.

Требования, которые закрывают эти проверки:

* R3 — требования: метаданные берутся из исходного файла, а параметры
  можно взять именованным набором — пресетом;
* R4 — правила: новых зависимостей нет, чтение идёт через ffprobe.
"""

from __future__ import annotations

import json
from pathlib import Path

from snipnest.convert.metadata import parse_metadata, read_metadata
from snipnest.convert.targets import MediaKind
from snipnest.ui.converter_presets import PRESETS, preset_by_id


def test_метаданные_разбираются_из_вывода_ffprobe() -> None:
    """R3: теги файла становятся метаданными приложения."""
    raw = json.dumps(
        {
            "format": {
                "tags": {
                    "title": "  Ночной город  ",
                    "artist": "Автор",
                    "album_artist": "Альбомный автор",
                    "unknown_key": "игнорируем",
                }
            }
        }
    )

    values = parse_metadata(raw)

    assert values["title"] == "Ночной город"
    assert values["artist"] == "Альбомный автор"
    assert "unknown_key" not in values


def test_мусор_в_выводе_ffprobe_не_ломает_разбор() -> None:
    """R4: неразобранный вывод — пустые метаданные, а не исключение."""
    assert parse_metadata("не json") == {}
    assert parse_metadata("{}") == {}


def test_без_ffprobe_метаданных_нет(tmp_path: Path) -> None:
    """R4: нет ffprobe — читать нечем."""
    assert read_metadata(tmp_path / "file.mp3", None) == {}


def test_пресет_задаёт_формат_и_качество(qtbot) -> None:
    """R3: пресет — это набор: формат плюс качество."""
    from snipnest.ui.converter_options import ConverterOptionsWidget

    options = ConverterOptionsWidget()
    qtbot.addWidget(options)
    preset = preset_by_id("webp-80")
    assert preset is not None

    options.apply_preset(preset)

    assert options.target_for(MediaKind.IMAGE).id == "webp"
    assert options.quality() == 80


def test_пресеты_перечисляют_все_виды_файлов() -> None:
    """R3: наборы есть для фото, звука и видео."""
    kinds = {preset.kind for preset in PRESETS}

    assert kinds == {MediaKind.IMAGE, MediaKind.AUDIO, MediaKind.VIDEO}
