"""Волна 2 — настоящий диск и настоящий файл настроек.

Требования, которые закрывают эти проверки:

* R3 — требования: папка сохранения проверяется на диске, состояние окна
  переживает перезапуск через настоящий файл настроек;
* R4 — правила: состояние окна живёт в том же файле, что и остальные
  настройки, — отдельного файла не заводим.

Сеть не нужна: проверяются только файлы.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from snipnest.settings import FileSecretStore, Settings
from snipnest.ui.window import MainWindow


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        config_path=tmp_path / "settings.json",
        secret_store=FileSecretStore(tmp_path / "secret"),
    )


def test_состояние_окна_записывается_в_файл_настроек(qtbot, settings: Settings) -> None:
    """R4: размер и положение окна лежат в settings.json."""
    window = MainWindow(settings)
    qtbot.addWidget(window)
    window.resize(1024, 768)
    window.move(64, 32)
    window.close()

    data = json.loads(settings._config_path.read_text(encoding="utf-8"))

    assert data["window_width"] == 1024
    assert data["window_height"] == 768
    assert data["window_x"] == 64
    assert data["window_y"] == 32
    assert "splitter_sizes" in data
    assert "log_expanded" in data


def test_окно_открывается_с_теми_же_пропорциями(qtbot, settings: Settings) -> None:
    """R3: сплиттер и лог возвращаются к прежнему виду."""
    first = MainWindow(settings)
    qtbot.addWidget(first)
    first.show()
    first._splitter.setSizes([700, 200])
    first._log.set_expanded(False)
    first._log.toggle_button.setChecked(False)
    first.close()

    second = MainWindow(settings)
    qtbot.addWidget(second)
    second.show()

    saved = [int(part) for part in settings.splitter_sizes.split(",")]
    sizes = second._splitter.sizes()
    assert sizes[0] / sizes[1] == pytest.approx(saved[0] / saved[1], rel=0.2)
    assert second._log.expanded is False


def test_пропавшая_папка_сохранения_видна_в_окне(qtbot, settings: Settings, tmp_path: Path) -> None:
    """R3: папку удалили — окно об этом говорит."""
    folder = tmp_path / "pictures"
    folder.mkdir()
    settings.destination = str(folder)
    window = MainWindow(settings)
    qtbot.addWidget(window)

    assert window._controls.destination_warning.text() == ""

    folder.rmdir()

    window._check_destination()

    assert "не найдена" in window._controls.destination_warning.text()
