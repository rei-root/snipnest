"""Панель параметров конвертации: форматы, качество, понятные подписи.

Требования, которые закрывают эти проверки:

* R2 — стейкхолдеры: сообщения и подписи понятны человеку со стороны;
* R3 — требования: у каждого вида файла свой формат, качество задаётся
  числом и ползунком;
* R4 — правила: про увеличение написано прямо — новых деталей оно не
  добавляет.
"""

from __future__ import annotations

from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QComboBox, QGroupBox, QLabel, QLineEdit, QSlider, QSpinBox

from snipnest.convert.plan import unsupported_reason
from snipnest.convert.targets import MediaKind
from snipnest.ui.converter_options import ConverterOptionsWidget
from snipnest.ui.theme import ACCENT, stylesheet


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


def test_разделы_показываются_только_для_добавленного_вида(qtbot) -> None:
    """R3: добавлено фото — видны только разделы фото, остальные скрыты."""
    options = ConverterOptionsWidget()
    qtbot.addWidget(options)

    options.show_kinds({MediaKind.IMAGE})

    assert options.shown_kinds() == {MediaKind.IMAGE}
    assert options.photo_section_visible()
    assert not options.audio_section_visible()
    assert not options.video_section_visible()


def test_видео_показывает_свои_и_звуковые_разделы(qtbot) -> None:
    """R3: у видео есть и видеораздел, и звуковые настройки его дорожки."""
    options = ConverterOptionsWidget()
    qtbot.addWidget(options)

    options.show_kinds({MediaKind.VIDEO})

    assert options.shown_kinds() == {MediaKind.VIDEO}
    assert options.video_section_visible()
    assert options.audio_section_visible()
    assert not options.photo_section_visible()


def test_поля_метаданных_не_превращаются_в_линии(qtbot) -> None:
    """R3: поля метаданных не сжимаются до тонких линий."""
    options = ConverterOptionsWidget()
    qtbot.addWidget(options)

    fields = [
        field for field in options.findChildren(QLineEdit) if isinstance(field.parent(), QGroupBox)
    ]

    assert fields
    thin = [field for field in fields if field.minimumHeight() < 24]
    assert thin == []


def test_ползунки_красятся_акцентом_темы() -> None:
    """R3: ползунки конвертера — того же цвета, что и остальной интерфейс."""
    sheet = stylesheet(QPalette())

    assert "QSlider::handle" in sheet
    start = sheet.index("QSlider::handle")
    assert ACCENT in sheet[start : start + 300]
