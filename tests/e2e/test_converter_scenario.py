"""E2E: владелец открывает вкладку конвертера и переводит файлы.

Требования, которые закрывают эти проверки:

* R1 — в главном окне появляется вкладка конвертера, файлы берутся с диска
  перетаскиванием и выбором папки;
* R2 — сообщения понятны человеку со стороны;
* R3 — конвертация работает, результат виден в списке; есть переключатель
  движка увеличения, и фото можно увеличить нейросетью;
* R4 — правила: подпись про нейросеть честная;
* R5 — окно не зависает: работа идёт в отдельном потоке;
* R6 — невозможный перевод объясняется, а не делается молча;
* AC1 — критерии приёмки: файл перетащен в окно, конвертация завершена,
  результат рядом с оригиналом.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QLabel, QRadioButton, QTabWidget

import snipnest.convert.runner as runner_module
import snipnest.ui.converter_panel as panel_module
from snipnest.convert.runner import ConversionEvent, ConversionEventKind
from snipnest.convert.targets import MediaKind
from snipnest.settings import FileSecretStore, Settings
from snipnest.ui.window import MainWindow


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        config_path=tmp_path / "settings.json",
        secret_store=FileSecretStore(tmp_path / "secret"),
    )


@pytest.fixture
def window(qtbot, settings: Settings) -> MainWindow:
    win = MainWindow(settings)
    qtbot.addWidget(win)
    return win


def _photo(path: Path) -> Path:
    """Настоящая картинка на диске."""
    from PySide6.QtGui import QImage

    image = QImage(64, 64, QImage.Format.Format_RGB32)
    image.fill(0x2244AA)
    assert image.save(str(path))
    return path


def _video(path: Path) -> Path:
    """Настоящее видео на диске."""
    import subprocess

    from snipnest.binaries import find_ffmpeg

    ffmpeg = find_ffmpeg()
    assert ffmpeg is not None
    result = subprocess.run(
        [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=160x120:rate=10:duration=1",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return path


def _drop(window: MainWindow, path: Path) -> None:
    """Перетащить файл в окно."""
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path))])
    event = QDropEvent(
        QPointF(10, 10),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    window.dropEvent(event)


def test_в_окне_есть_вкладки_загрузок_и_конвертера(window: MainWindow) -> None:
    """R1: в главном окне переключатель вкладок, загрузка осталась на месте."""
    tabs = window.tabs

    assert isinstance(tabs, QTabWidget)
    assert [tabs.tabText(index) for index in range(tabs.count())] == ["Загрузки", "Конвертер"]


def test_файл_перетащенный_в_окно_попадает_в_конвертер(
    window: MainWindow,
    tmp_path: Path,
) -> None:
    """R1: файл с диска попадает в список конвертера."""
    photo = _photo(tmp_path / "photo.png")

    _drop(window, photo)

    assert window.converter.sources() == [photo]
    assert window.tabs.currentIndex() == 1


def test_папка_добавляется_целиком(window: MainWindow, tmp_path: Path) -> None:
    """R1: выбранная папка добавляется всеми файлами."""
    folder = tmp_path / "pictures"
    folder.mkdir()
    _photo(folder / "one.png")
    _photo(folder / "two.png")
    (folder / "notes.txt").write_text("не файл для конвертации", encoding="utf-8")

    added = window.converter.add_folder(folder)

    assert added == 2
    assert window.converter.row_count() == 2


def test_фото_переводится_и_результат_рядом(qtbot, window: MainWindow, tmp_path: Path) -> None:
    """R3: фото переводится в выбранный формат, результат лежит рядом."""
    photo = _photo(tmp_path / "photo.png")
    window.converter.add_paths([photo])
    window.converter.options.set_target("webp")

    window.converter.start()

    qtbot.waitUntil(lambda: bool(window.converter.result_paths()), timeout=15000)
    result = window.converter.result_paths()[0]
    assert result.suffix == ".webp"
    assert result.parent == tmp_path
    assert photo.exists()


def test_фото_и_видео_переводятся_в_свои_форматы(
    qtbot,
    window: MainWindow,
    tmp_path: Path,
) -> None:
    """R3: фото переводится в фото, видео — в видео."""
    photo = _photo(tmp_path / "photo.png")
    video = _video(tmp_path / "clip.mp4")
    window.converter.add_paths([photo, video])
    window.converter.options.set_target("webp")
    window.converter.options.set_target("mkv", kind=MediaKind.VIDEO)

    window.converter.start()

    qtbot.waitUntil(lambda: len(window.converter.result_paths()) == 2, timeout=30000)
    results = {path.suffix for path in window.converter.result_paths()}
    assert results == {".webp", ".mkv"}


def test_из_фото_не_получается_звук(qtbot, window: MainWindow, tmp_path: Path) -> None:
    """R6: выбор звука для видео не превращает фото в звук."""
    photo = _photo(tmp_path / "photo.png")
    window.converter.add_paths([photo])
    window.converter.options.set_target("mp3", kind=MediaKind.AUDIO)

    window.converter.start()

    qtbot.waitUntil(lambda: bool(window.converter.result_paths()), timeout=15000)
    result = window.converter.result_paths()[0]
    assert result.suffix in {".jpg", ".png", ".webp"}
    assert not list(tmp_path.glob("*.mp3"))


def test_окно_ужимается_по_высоте(window: MainWindow, tmp_path: Path) -> None:
    """R3: окно можно ужать по высоте — блок параметров листается."""
    photo = _photo(tmp_path / "photo.png")
    window.converter.add_paths([photo])

    assert window.minimumSizeHint().height() <= 700


def test_до_добавления_файлов_параметры_скрыты(
    window: MainWindow,
    tmp_path: Path,
) -> None:
    """R3: пока файлов нет, блок параметров не показывается."""
    assert not window.converter.parameters_shown()

    photo = _photo(tmp_path / "photo.png")
    window.converter.add_paths([photo])

    assert window.converter.parameters_shown()


def test_в_окне_есть_переключатель_движка_и_честная_подпись(window: MainWindow) -> None:
    """R2, R4: человек со стороны видит переключатель и честную подпись."""
    options = window.converter.options
    buttons = [b for b in options.findChildren(QRadioButton) if b.text()]

    assert len(buttons) == 3
    assert any("SPAN" in button.text() for button in buttons)

    # Подпись под переключателем говорит о том, что выбрано.
    options.set_engine_id("span")
    texts = [child.text() for child in options.findChildren(QLabel)]
    assert any("дорисовывает" in text for text in texts)


def test_фото_увеличивается_движком(
    qtbot,
    tmp_path: Path,
    fake_upscale_engine: Callable[[str], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R3, AC1: фото увеличено нейросетью — результат больше оригинала."""
    path = fake_upscale_engine()
    monkeypatch.setattr(runner_module, "find_engine_binary", lambda engine: str(path))
    monkeypatch.setattr(panel_module, "find_engine_binary", lambda engine: str(path))
    monkeypatch.setattr(runner_module, "vulkan_available", lambda: True)
    settings = Settings(
        config_path=tmp_path / "settings.json",
        secret_store=FileSecretStore(tmp_path / "secret"),
    )
    settings.converter_scale_mode = "factor"
    settings.converter_scale_factor = 2.0
    win = MainWindow(settings)
    qtbot.addWidget(win)

    photo = _photo(tmp_path / "photo.png")
    win.converter.add_paths([photo])
    win.converter.options.set_engine_id("span")
    win.converter.start()

    qtbot.waitUntil(lambda: bool(win.converter.result_paths()), timeout=30000)
    result = win.converter.result_paths()[0]
    from PySide6.QtGui import QImage

    assert QImage(str(result)).width() == 128
    assert photo.exists()


def test_в_строке_виден_процент_и_полоса_ползёт(window: MainWindow, tmp_path: Path) -> None:
    """R3: прогресс виден в строке и на полосе — в реальном времени."""
    photo = _photo(tmp_path / "photo.png")
    window.converter.add_paths([photo])

    window.converter.apply_event(
        ConversionEvent(ConversionEventKind.PROGRESS, "conv-1", percent=42.0),
    )

    assert "42" in window.converter.row_status(0)
    assert window.converter.progress_value() == 42
