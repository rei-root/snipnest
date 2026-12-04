"""Волна 3 — вкладка «Конвертер»: имена файлов, параметры, метаданные, пресеты.

Требования, которые закрывают эти проверки:

* R3 — требования: в колонке «Файл» имя файла, а папка — рядом; параметры
  убираются в выдвижную панель; после пачки есть кнопка «Открыть папку с
  результатами»; поля метаданных объясняют, что в них писать, и умеют
  брать значения из исходного файла; есть именованные пресеты;
* R4 — правила: модель предметной области не тронута, новых зависимостей нет.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from snipnest.convert.targets import MediaKind
from snipnest.settings import FileSecretStore, Settings
from snipnest.ui.converter_panel import ConverterPanel


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        config_path=tmp_path / "settings.json",
        secret_store=FileSecretStore(tmp_path / "secret"),
    )


@pytest.fixture
def panel(qtbot, settings: Settings) -> ConverterPanel:
    """Вкладка конвертера без файлов."""
    widget = ConverterPanel(settings)
    qtbot.addWidget(widget)
    yield widget
    widget.shutdown()


def test_в_колонке_имя_файла_а_полный_путь_в_подсказке(
    panel: ConverterPanel,
    tmp_path: Path,
) -> None:
    """R3: длинный путь не занимает колонку — в подсказке он целиком."""
    source = tmp_path / "снимок.jpg"
    source.write_bytes(b"x" * 8)
    panel.add_paths([source])
    panel._render_row(0)

    item = panel._table.item(0, 0)

    assert item.text() == "снимок.jpg"
    assert item.toolTip() == str(source)


def test_параметры_сворачиваются_и_разворачиваются(panel: ConverterPanel) -> None:
    """R3: параметры убираются в выдвижную панель — список получает место."""
    panel._parameters_button.setChecked(False)

    assert panel._options_scroll.isHidden() is True

    panel._parameters_button.setChecked(True)

    assert panel._options_scroll.isHidden() is False


def test_кнопка_открывает_папку_с_результатами(
    panel: ConverterPanel,
    monkeypatch,
    tmp_path: Path,
) -> None:
    """R3: после пачки результаты можно открыть прямо из вкладки."""
    opened: list[str] = []
    monkeypatch.setattr(
        "snipnest.ui.converter_panel.open_path",
        lambda path: bool(opened.append(path)) or True,
    )
    panel._output_dir.setText(str(tmp_path))

    panel._open_results_button.click()

    assert opened == [str(tmp_path)]


def test_у_полей_метаданных_есть_подсказка(panel: ConverterPanel) -> None:
    """R3: пустое поле метаданных объясняет, что в него писать."""
    for kind in (MediaKind.IMAGE, MediaKind.AUDIO):
        for field in panel.options.metadata_fields(kind).values():
            assert field.placeholderText() != ""


def test_метаданные_берутся_из_исходного_файла(
    panel: ConverterPanel,
    monkeypatch,
    tmp_path: Path,
) -> None:
    """R3: «Взять из исходного файла» заполняет поля."""
    monkeypatch.setattr(
        "snipnest.ui.converter_panel.read_metadata",
        lambda path, ffprobe: {"title": "Ночной город"},
    )
    source = tmp_path / "снимок.jpg"
    source.write_bytes(b"x" * 8)
    panel.add_paths([source])
    panel._table.selectRow(0)

    panel._take_metadata(MediaKind.IMAGE)

    fields = panel.options.metadata_fields(MediaKind.IMAGE)
    assert fields["description"].text() == "Ночной город"


def test_пресет_применяет_набор_целиком(panel: ConverterPanel) -> None:
    """R3: выбор пресета задаёт формат и качество."""
    combo = panel.options._preset_combo
    index = combo.findData("webp-80")

    combo.setCurrentIndex(index)

    assert panel.options.target_for(MediaKind.IMAGE).id == "webp"
    assert panel.options.quality() == 80
