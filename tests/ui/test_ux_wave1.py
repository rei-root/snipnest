"""Волна 1 — интерфейс: прогресс в строке, вставка ссылок, список загрузок.

Требования, которые закрывают эти проверки:

* R3 — требования: в строке видно процент; вставка нескольких ссылок ставит
  их в очередь; перетаскивание ссылки переключает вкладку и заполняет поле;
  список загрузок управляется («Остановить все», «Повторить неудачные»,
  «Убрать завершённые»); на пустой вкладке есть подсказка; у отключённых
  контролов есть объяснение; у файлов есть действия и кнопка «Открыть папку»;
* R4 — правила: Esc не отменяет загрузку, а сворачивает лог; «Убрать
  завершённые» трогает только завершённые строки;
* R5 — нефункциональные требования: загрузка идёт в отдельном потоке.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent, QGuiApplication
from PySide6.QtWidgets import QLineEdit

from snipnest.downloader import DownloadResult
from snipnest.jobs import DownloadJob, JobEvent, JobEventKind, JobState
from snipnest.settings import FileSecretStore, Settings
from snipnest.ui.window import MainWindow

#: Три ссылки Pinterest — вставляются одной строкой.
LINKS = ("https://pin.it/a", "https://pin.it/b", "https://pin.it/c")


class StubRunner:
    """Подмена исполнителя: отдаёт заранее заданный итог."""

    name = "gallery-dl"

    def __init__(self, result: DownloadResult | None = None) -> None:
        self.result = result or DownloadResult(0, 0, 0, 0, ())

    def count_files(self, url: str) -> int:
        return len(self.result.files)

    def run(self, url: str, *, simulate: bool = False) -> DownloadResult:
        return self.result

    def cancel(self) -> bool:
        return True


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        config_path=tmp_path / "settings.json",
        secret_store=FileSecretStore(tmp_path / "secret"),
    )


@pytest.fixture
def window(qtbot, settings: Settings, monkeypatch) -> MainWindow:
    """Окно без настоящих бинарников: загрузки не идут в сеть."""
    monkeypatch.setattr(
        "snipnest.sources.find_gallery_dl",
        lambda explicit=None: "/usr/bin/gallery-dl",
    )
    monkeypatch.setattr(
        "snipnest.sources.GalleryDlRunner",
        lambda *args, **kwargs: StubRunner(),
    )
    win = MainWindow(settings)
    qtbot.addWidget(win)
    return win


def make_job(job_id: str = "job-1", destination: str = "/tmp/out") -> DownloadJob:
    """Загрузка в очереди: её можно остановить, но нельзя повторить."""
    return DownloadJob(job_id, "https://pin.it/abc", destination, StubRunner(), None)


def add_job(window: MainWindow, job: DownloadJob) -> None:
    """Добавить загрузку и в список, и в контроллер окна."""
    window._controller.add(job)
    window._panel.add_job(job)


# -- прогресс в строке ------------------------------------------------------


def test_в_строке_виден_процент_рядом_со_счётчиком(window: MainWindow) -> None:
    """R3: процент исполнителя виден в строке, счётчик сохранён."""
    job = make_job()
    add_job(window, job)

    window._apply_event(
        JobEvent(
            kind=JobEventKind.PROGRESS,
            job_id=job.job_id,
            downloaded=0,
            total=1,
            percent=45,
        )
    )

    cell = window._panel._table.item(0, 2).text()
    assert "скачано 0 из 1" in cell
    assert "45%" in cell


# -- вставка ссылок ---------------------------------------------------------


def test_вставка_трёх_ссылок_создаёт_три_строки(window: MainWindow, qtbot) -> None:
    """R3: вставка нескольких ссылок ставит каждую в очередь."""
    QGuiApplication.clipboard().setText(" ".join(LINKS))

    qtbot.keyClick(
        window._controls.link_edit,
        Qt.Key.Key_V,
        Qt.KeyboardModifier.ControlModifier,
    )

    assert len(window.job_ids()) == 3
    assert "Добавлено 3 загрузки" in window.status_text


def test_ctrl_enter_ставит_все_ссылки_из_поля(window: MainWindow, qtbot) -> None:
    """R3: Ctrl+Enter берёт из поля все ссылки, а не только первую."""
    window.link_text = " ".join(LINKS)

    qtbot.keyClick(
        window._controls.link_edit,
        Qt.Key.Key_Return,
        Qt.KeyboardModifier.ControlModifier,
    )

    assert len(window.job_ids()) == 3
    assert window.link_text == ""


def test_вставка_одной_ссылки_кладёт_её_в_поле(window: MainWindow, qtbot) -> None:
    """R3: одна ссылка вставляется в поле как раньше — без очереди."""
    QGuiApplication.clipboard().setText(LINKS[0])

    qtbot.keyClick(
        window._controls.link_edit,
        Qt.Key.Key_V,
        Qt.KeyboardModifier.ControlModifier,
    )

    assert window.link_text == LINKS[0]
    assert window.job_ids() == []


# -- перетаскивание ссылки ---------------------------------------------------


def test_перетаскивание_ссылки_переключает_на_загрузки(window: MainWindow) -> None:
    """R3: ссылка, брошенная на вкладке «Конвертер», попадает в поле."""
    mime = QMimeData()
    mime.setUrls([QUrl(LINKS[0])])
    event = QDropEvent(
        QPointF(10, 10),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    window.tabs.setCurrentIndex(window.tabs.indexOf(window.converter))

    window.dropEvent(event)

    assert window.tabs.currentIndex() == 0
    assert window.link_text == LINKS[0]
    assert window._controls.link_edit.selectedText() == LINKS[0]
    assert "Ссылка вставлена" in window.status_text


# -- управление списком -----------------------------------------------------


def test_остановить_все_останавливает_идущие(window: MainWindow) -> None:
    """R3: «Остановить все» останавливает загрузки, которые ещё идут."""
    first = make_job("job-1")
    second = make_job("job-2")
    add_job(window, first)
    add_job(window, second)

    window._panel._cancel_all_button.click()

    assert first.state is JobState.CANCELLED
    assert second.state is JobState.CANCELLED


def test_повторить_неудачные_повторяет_упавшие(window: MainWindow) -> None:
    """R3: «Повторить неудачные» поднимает упавшую загрузку."""
    failed = make_job("job-1")
    failed.state = JobState.FAILED
    healthy = make_job("job-2")
    add_job(window, failed)
    add_job(window, healthy)

    window._panel._retry_failed_button.click()

    assert failed.state is JobState.QUEUED
    assert healthy.state is JobState.QUEUED
    assert window.job_ids() == ["job-1", "job-2"]


def test_убрать_завершённые_чистит_только_завершённые(window: MainWindow) -> None:
    """R4: «Убрать завершённые» трогает только завершённые строки."""
    done = make_job("job-1")
    done.state = JobState.DONE
    active = make_job("job-2")
    add_job(window, done)
    add_job(window, active)

    window._panel._remove_done_button.click()

    assert window.job_ids() == ["job-2"]
    assert "Убрано завершённых загрузок: 1" in window.status_text


def test_в_подписи_кнопки_видно_сколько_завершённых(window: MainWindow) -> None:
    """R3: владелец заранее видит, сколько строк уберёт кнопка."""
    done = make_job("job-1")
    done.state = JobState.DONE
    add_job(window, done)

    assert window._panel._remove_done_button.text() == "Убрать завершённые (1)"


# -- пустое состояние -------------------------------------------------------


def test_на_пустой_вкладке_видна_подсказка(window: MainWindow) -> None:
    """R3: на пустой вкладке видно, что делать дальше."""
    assert window._panel._empty_hint.isHidden() is False
    assert "вставьте или перетащите ссылку" in window._panel._empty_hint.text()


def test_подсказка_прячется_когда_есть_загрузки(window: MainWindow) -> None:
    """R3: подсказка уходит, как только появилась загрузка."""
    add_job(window, make_job())

    assert window._panel._empty_hint.isHidden() is True


# -- горячие клавиши и мнемоники ---------------------------------------------


def test_горячие_клавиши_окна_объявлены(window: MainWindow) -> None:
    """R3: у окна есть все пять сочетаний из задания."""
    sequences = {shortcut.key().toString() for shortcut in window._shortcuts}

    assert {"Ctrl+Return", "Ctrl+L", "Ctrl+O", "Ctrl+R", "Esc"} <= sequences


def test_esc_сворачивает_лог(window: MainWindow) -> None:
    """R4: Esc сворачивает развёрнутый лог."""
    assert window._log.expanded is True

    window._on_escape()

    assert window._log.expanded is False


def test_esc_очищает_поле_когда_лог_свёрнут(window: MainWindow) -> None:
    """R4: если лог уже свёрнут, Esc очищает поле ссылки."""
    window._log.set_expanded(False)
    window._log.toggle_button.setChecked(False)
    window.link_text = LINKS[0]

    window._on_escape()

    assert window.link_text == ""


def test_в_меню_есть_мнемоники(window: MainWindow) -> None:
    """R3: пункты строки меню помнятся с клавиатуры."""
    titles = [action.text() for action in window.menuBar().actions()]

    assert all("&" in title for title in titles)


# -- отключённые контролы ----------------------------------------------------


def test_отключённый_список_форматов_объяснён(window: MainWindow) -> None:
    """R3: список форматов гаснет — и объясняет, почему."""
    assert window.format_selector.isEnabled() is False
    assert "Сначала вставьте ссылку" in window.format_selector.toolTip()

    window.link_text = "https://example.com/not-pinterest"

    assert "не распознана" in window.format_selector.toolTip()


def test_список_форматов_оживает_с_распознанной_ссылкой(window: MainWindow) -> None:
    """R3: ссылка распознана — список доступен и объяснять нечего."""
    window.link_text = LINKS[0]

    assert window.format_selector.isEnabled() is True
    assert window.format_selector.toolTip() == ""


def test_формат_звука_объяснён(window: MainWindow) -> None:
    """R3: недоступный формат звука объясняет, зачем он нужен."""
    window.link_text = "https://youtu.be/dQw4w9WgXcQ"
    selector = window.format_selector

    assert selector.audio_enabled() is False
    assert "только звук" in selector._audio_combo.toolTip()

    selector.select_format("audio")

    assert selector.audio_enabled() is True
    assert selector._audio_combo.toolTip() == ""


# -- файлы результата --------------------------------------------------------


def _job_with_file(window: MainWindow) -> DownloadJob:
    """Загрузка с одним скачанным файлом."""
    job = make_job()
    add_job(window, job)
    window._apply_event(
        JobEvent(
            kind=JobEventKind.FILE,
            job_id=job.job_id,
            path="/tmp/out/pin_1.jpg",
        )
    )
    window._panel._table.selectRow(0)
    return job


def test_у_файла_есть_контекстное_меню(window: MainWindow) -> None:
    """R3: у файла есть «Открыть», «Показать в файловом менеджере», «Копировать путь»."""
    _job_with_file(window)

    menu = window._panel._files.context_menu("/tmp/out/pin_1.jpg")

    assert [action.text() for action in menu.actions()] == [
        "Открыть",
        "Показать в файловом менеджере",
        "Копировать путь",
    ]


def test_двойной_клик_по_файлу_открывает_его(window: MainWindow, monkeypatch) -> None:
    """R3: двойной клик по файлу открывает сам файл."""
    opened: list[str] = []
    monkeypatch.setattr(
        "snipnest.ui.files_list.open_path",
        lambda path: bool(opened.append(path)) or True,
    )
    _job_with_file(window)

    window._panel._files._list.itemDoubleClicked.emit(window._panel._files._list.item(0))

    assert opened == ["/tmp/out/pin_1.jpg"]


def test_копирование_пути_кладёт_путь_в_буфер(window: MainWindow) -> None:
    """R3: «Копировать путь» кладёт полный путь в буфер обмена."""
    window._panel._files.copy_path("/tmp/out/pin_1.jpg")

    assert QGuiApplication.clipboard().text() == "/tmp/out/pin_1.jpg"


def test_кнопка_открыть_папку_открывает_папку_сохранения(
    window: MainWindow,
    monkeypatch,
) -> None:
    """R3: «Открыть папку» открывает папку сохранения выбранной загрузки."""
    opened: list[str] = []
    monkeypatch.setattr(
        "snipnest.ui.window.open_path",
        lambda path: bool(opened.append(path)) or True,
    )
    _job_with_file(window)

    window._panel._files.open_folder_button.click()

    assert opened == ["/tmp/out"]


def test_поле_ссылки_остаётся_однострочным(window: MainWindow) -> None:
    """R4: вкладка «Загрузки» — поле ссылки и поиск по списку загрузок."""
    downloads = window.tabs.widget(0)
    editable = [edit for edit in downloads.findChildren(QLineEdit) if not edit.isReadOnly()]
    placeholders = [edit.placeholderText() for edit in editable]

    assert len(editable) == 2
    assert any("Ссылка" in text for text in placeholders)
    assert any("Поиск" in text for text in placeholders)
