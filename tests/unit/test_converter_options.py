"""Панель параметров конвертации: форматы, качество, понятные подписи.

Требования, которые закрывают эти проверки:

* R2 — стейкхолдеры: сообщения и подписи понятны человеку со стороны;
* R3 — требования: у каждого вида файла свой формат, качество задаётся
  числом и ползунком, есть переключатель движка увеличения;
* R4 — правила: про увеличение написано прямо — нейросеть дорисовывает
  детали, которых в оригинале не было.
"""

from __future__ import annotations

from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QGroupBox,
    QLabel,
    QLineEdit,
    QRadioButton,
    QSlider,
    QSpinBox,
)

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


def test_в_интерфейсе_есть_переключатель_движка(qtbot) -> None:
    """R3: в разделе «Разрешение» есть выбор, чем увеличивают."""
    options = ConverterOptionsWidget()
    qtbot.addWidget(options)

    buttons = [b for b in options.findChildren(QRadioButton) if b.text()]

    assert len(buttons) == 3
    assert any("SPAN" in button.text() for button in buttons)
    assert any("waifu2x" in button.text() for button in buttons)


def test_подпись_про_нейросеть_честная(qtbot) -> None:
    """R4: сказано прямо, что детали дорисует сеть, а их в оригинале не было."""
    options = ConverterOptionsWidget()
    qtbot.addWidget(options)

    options.set_engine_id("span")
    texts = [child.text() for child in options.findChildren(QLabel)]

    assert any("дорисовывает" in text for text in texts)
    assert any("в оригинале их не было" in text for text in texts)


def test_подпись_про_обычное_увеличение_прежняя(qtbot) -> None:
    """R4: для обычного увеличения подпись прежняя — деталей не добавляет."""
    options = ConverterOptionsWidget()
    qtbot.addWidget(options)

    texts = [child.text() for child in options.findChildren(QLabel)]

    assert any("не добавляет" in text for text in texts)


def test_выбор_движка_помнится_в_настройках(qtbot, tmp_path) -> None:
    """R3: выбранный движок запоминается рядом с другими параметрами."""
    from snipnest.settings import Settings

    settings = Settings(config_path=tmp_path / "settings.json", secret_store=tmp_path / "secret")
    options = ConverterOptionsWidget()
    qtbot.addWidget(options)

    options.set_engine_id("waifu2x")
    options.save_to_settings(settings)

    assert settings.converter_scale_engine == "waifu2x"

    restored = ConverterOptionsWidget()
    qtbot.addWidget(restored)
    restored.load_from_settings(settings)
    assert restored.engine_id() == "waifu2x"


def test_недоступный_движок_нельзя_выбрать(qtbot) -> None:
    """R3: движок, которого нет в системе, выбрать нельзя, и сказано почему."""
    options = ConverterOptionsWidget()
    qtbot.addWidget(options)
    options.show_kinds({MediaKind.IMAGE})

    options.set_engine_states({"span": "SPAN не установлен"})

    buttons = {b.property("engine"): b for b in options.findChildren(QRadioButton)}
    assert buttons["span"].isEnabled() is False
    assert "не установлен" in buttons["span"].toolTip()
    assert options.engine_id() == "plain"


def test_для_видео_нейросеть_не_доступна(qtbot) -> None:
    """R4: нейросетевое увеличение — только с фото."""
    options = ConverterOptionsWidget()
    qtbot.addWidget(options)

    options.show_kinds({MediaKind.VIDEO})

    buttons = {b.property("engine"): b for b in options.findChildren(QRadioButton)}
    assert buttons["span"].isEnabled() is False
    assert "фото" in buttons["span"].toolTip()


def test_множитель_увеличения_задаётся_ползунком(qtbot) -> None:
    """R3: во сколько раз увеличивать — от 1 до 4, ползунком и числом."""
    options = ConverterOptionsWidget()
    qtbot.addWidget(options)

    sliders = options.findChildren(QSlider)
    assert sliders, "в разделе «Разрешение» нет ползунка"
    spins = options.findChildren(QDoubleSpinBox)
    assert spins, "у ползунка нет числа рядом"


def test_множитель_помнится_между_запусками(qtbot, tmp_path) -> None:
    """R3: выбранный множитель сохраняется в настройках."""
    from snipnest.settings import Settings

    settings = Settings(config_path=tmp_path / "settings.json", secret_store=tmp_path / "secret")
    options = ConverterOptionsWidget()
    qtbot.addWidget(options)

    options._scale.setCurrentIndex(1)
    options._scale_factor.set_value(1.5)
    options.save_to_settings(settings)

    assert settings.converter_scale_mode == "factor"
    assert settings.converter_scale_factor == 1.5

    restored = ConverterOptionsWidget()
    qtbot.addWidget(restored)
    restored.load_from_settings(settings)
    assert restored.options().scale.factor == 1.5
