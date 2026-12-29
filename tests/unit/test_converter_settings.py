"""Настройки конвертера помнятся между запусками.

Требования, которые закрывают эти проверки:

* R3 — требования: последние настройки конвертации запоминаются, включая
  выбор движка увеличения;
* R5 — нефункциональные: нагрузку на компьютер владелец настраивает сам.
"""

from __future__ import annotations

import json
from pathlib import Path

from snipnest.settings import Settings


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        config_path=tmp_path / "settings.json",
        secret_store=tmp_path / "secret",
    )


def test_настройки_конвертера_сохраняются(tmp_path: Path) -> None:
    """R3: формат, качество и папка результата помнятся между запусками."""
    settings = _settings(tmp_path)
    settings.converter_image_target = "webp"
    settings.converter_audio_target = "flac"
    settings.converter_video_target = "mkv"
    settings.converter_quality = 75
    settings.converter_crf = 30
    settings.converter_output_dir = "/tmp/out"
    settings.save()

    reloaded = _settings(tmp_path)

    assert reloaded.converter_image_target == "webp"
    assert reloaded.converter_audio_target == "flac"
    assert reloaded.converter_video_target == "mkv"
    assert reloaded.converter_quality == 75
    assert reloaded.converter_crf == 30
    assert reloaded.converter_output_dir == "/tmp/out"


def test_число_одновременных_конвертаций_настраивается(tmp_path: Path) -> None:
    """R5: владелец сам задаёт, сколько файлов переводить одновременно."""
    settings = _settings(tmp_path)
    settings.converter_parallel = 3
    settings.save()

    assert _settings(tmp_path).converter_parallel == 3


def test_битое_значение_не_ломает_настройку(tmp_path: Path) -> None:
    """R5: испорченный конфиг не должен ломать приложение."""
    config = tmp_path / "settings.json"
    config.write_text(
        json.dumps(
            {
                "converter_quality": "не число",
                "converter_parallel": 100000,
                "converter_scale_factor": "много",
            },
        ),
        encoding="utf-8",
    )

    settings = _settings(tmp_path)

    assert settings.converter_quality == 90
    assert 1 <= settings.converter_parallel <= 64
    assert settings.converter_scale_factor == 2.0


def test_движок_увеличения_помнится_между_запусками(tmp_path: Path) -> None:
    """R3: выбранный движок сохраняется вместе с остальными настройками."""
    settings = _settings(tmp_path)
    settings.converter_scale_engine = "span"
    settings.save()

    assert _settings(tmp_path).converter_scale_engine == "span"


def test_движок_увеличения_по_умолчанию_обычный(tmp_path: Path) -> None:
    """R3: пока владелец ничего не выбирал, увеличение обычное."""
    assert _settings(tmp_path).converter_scale_engine == "plain"
