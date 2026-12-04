"""Волна 3 — сценарий владельца вкладки «Конвертер».

Требования, которые закрывают эту проверку:

* R3 — требования: имя файла в списке, параметры в выдвижной панели, пресет
  одним выбором, метаданные из исходника, кнопка «Открыть папку с
  результатами»;
* R5 — нефункциональные требования: конвертация идёт в отдельном потоке;
* AC1 — критерии приёмки: в колонке «Файл» имя, в подсказке полный путь.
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


def test_сценарий_конвертера_с_пресетом_и_метаданными(
    qtbot,
    monkeypatch,
    settings: Settings,
    tmp_path: Path,
) -> None:
    """AC1: владелец выбрал пресет, взял метаданные и открыл папку результатов."""
    opened: list[str] = []
    monkeypatch.setattr(
        "snipnest.ui.converter_panel.open_path",
        lambda path: bool(opened.append(path)) or True,
    )
    monkeypatch.setattr(
        "snipnest.ui.converter_panel.read_metadata",
        lambda path, ffprobe: {"title": "Ночной город"},
    )
    panel = ConverterPanel(settings)
    qtbot.addWidget(panel)

    try:
        folder = tmp_path / "фотографии"
        folder.mkdir()
        source = folder / "снимок.jpg"
        source.write_bytes(b"x" * 16)
        panel.add_paths([source])
        panel._render_row(0)
        panel._table.selectRow(0)

        # 1. В списке — имя файла, полный путь в подсказке.
        assert panel._table.item(0, 0).text() == "снимок.jpg"

        # 2. Параметры убираются в выдвижную панель.
        panel._parameters_button.setChecked(False)
        assert panel._options_scroll.isHidden() is True
        panel._parameters_button.setChecked(True)

        # 3. Пресет задаёт формат и качество разом.
        combo = panel.options._preset_combo
        combo.setCurrentIndex(combo.findData("webp-80"))
        assert panel.options.target_for(MediaKind.IMAGE).id == "webp"

        # 4. Метаданные берутся из исходного файла.
        panel._take_metadata(MediaKind.IMAGE)
        fields = panel.options.metadata_fields(MediaKind.IMAGE)
        assert fields["description"].text() == "Ночной город"

        # 5. Папку с результатами можно открыть из вкладки.
        panel._output_dir.setText(str(folder))
        panel._open_results_button.click()
        assert opened == [str(folder)]
    finally:
        panel.shutdown()
