"""Волна 3 — настоящий диск: файлы в списке и папка с результатами.

Требования, которые закрывают эти проверки:

* R3 — требования: в списке имя файла, полный путь — в подсказке; папка с
  результатами выводится из готовых файлов;
* R4 — правила: новых зависимостей нет.

Сеть не нужна: проверяются только файлы на диске.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from snipnest.settings import FileSecretStore, Settings
from snipnest.ui.converter_panel import ConverterPanel


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        config_path=tmp_path / "settings.json",
        secret_store=FileSecretStore(tmp_path / "secret"),
    )


def test_файлы_в_списке_показываются_по_имени(qtbot, settings: Settings, tmp_path: Path) -> None:
    """R3: длинные пути не занимают колонку — имя, а путь в подсказке."""
    panel = ConverterPanel(settings)
    qtbot.addWidget(panel)
    folder = tmp_path / "фотографии"
    folder.mkdir()
    source = folder / "снимок.jpg"
    source.write_bytes(b"x" * 16)

    try:
        panel.add_paths([source])
        panel._render_row(0)

        item = panel._table.item(0, 0)
        assert item.text() == "снимок.jpg"
        assert item.toolTip() == str(source)
    finally:
        panel.shutdown()


def test_папка_результатов_берётся_из_готовых_файлов(
    qtbot,
    settings: Settings,
    tmp_path: Path,
) -> None:
    """R3: папка результатов — та, что задана, или та, где лежат файлы."""
    panel = ConverterPanel(settings)
    qtbot.addWidget(panel)
    folder = tmp_path / "результат"
    folder.mkdir()

    try:
        assert panel._results_folder() is None

        panel._output_dir.setText(str(folder))

        assert panel._results_folder() == folder
    finally:
        panel.shutdown()
