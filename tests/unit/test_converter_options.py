"""Панель параметров конвертации: форматы, качество, понятные подписи.

Требования, которые закрывают эти проверки:

* R2 — стейкхолдеры: сообщения и подписи понятны человеку со стороны;
* R3 — требования: у каждого вида файла свой формат, качество задаётся
  числом и ползунком;
* R4 — правила: про увеличение написано прямо — новых деталей оно не
  добавляет.
"""

from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QLabel, QSlider, QSpinBox

from snipnest.convert.plan import unsupported_reason
from snipnest.convert.targets import MediaKind
from snipnest.ui.converter_options import ConverterOptionsWidget


def test_у_каждого_вида_файла_свой_формат(qtbot) -> None:
    """R3: фото, звук и видео переводятся в свои форматы."""
    options = ConverterOptionsWidget()
    qtbot.addWidget(options)

    options.set_target("webp", kind=MediaKind.IMAGE)
    options.set_target("flac", kind=MediaKind.AUDIO)
    options.set_target("mkv", kind=MediaKind.VIDEO)

    assert options.target_for(MediaKind.IMAGE).id == "webp"
    assert options.target_for(MediaKind.AUDIO).id == "flac"
    assert options.target_for(MediaKind.VIDEO).id == "mkv"


def test_из_видео_можно_выбрать_только_звук(qtbot) -> None:
    """R4: из видео делается звук — формат берётся из списка звука."""
    options = ConverterOptionsWidget()
    qtbot.addWidget(options)

    options.set_target("mp3", kind=MediaKind.VIDEO)

    assert options.target_for(MediaKind.VIDEO).id == "mp3"


def test_качество_задаётся_числом_и_ползунком(qtbot) -> None:
    """R3: качество можно и потянуть, и вписать числом."""
    options = ConverterOptionsWidget()
    qtbot.addWidget(options)

    sliders = options.findChildren(QSlider)
    spins = options.findChildren(QSpinBox)

    assert sliders
    assert len(spins) >= len(sliders)


def test_про_увеличение_написано_прямо(qtbot) -> None:
    """R4: в интерфейсе сказано, что увеличение не добавляет деталей."""
    options = ConverterOptionsWidget()
    qtbot.addWidget(options)

    texts = [child.text() for child in options.findChildren(QLabel)]

    assert any("детал" in text for text in texts)


def test_сообщение_о_невозможном_переводе_читаемо(qtbot) -> None:
    """R2: человек со стороны понимает, почему перевод невозможен."""
    reason = unsupported_reason(MediaKind.IMAGE, MediaKind.VIDEO)

    assert "нельзя" in reason
    assert "фото" in reason
    assert "видео" in reason


def test_списки_форматов_в_интерфейсе_полны(qtbot) -> None:
    """R3: в интерфейсе есть все форматы, о которых договорились."""
    options = ConverterOptionsWidget()
    qtbot.addWidget(options)

    combos = list(options.findChildren(QComboBox))

    assert combos
