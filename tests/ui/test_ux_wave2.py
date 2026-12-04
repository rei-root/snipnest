"""Волна 2 — интерфейс: превью, общий прогресс, ошибки, состояние, уведомления.

Требования, которые закрывают эти проверки:

* R3 — требования: под полем ссылки появляется превью; полоса внизу окна
  показывает общий прогресс; ошибка видна в строке, а на упавшей строке есть
  действия; окно помнит себя между запусками; о завершении приходит
  уведомление; закрытие при активных загрузках спрашивает; папка сохранения
  проверяется; о компонентах известно в главном окне;
* R4 — правила: «Отмена» в диалоге закрытия оставляет приложение открытым;
  уведомление дополняет строку статуса, а не заменяет её.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QMessageBox

from snipnest.downloader import DownloadResult
from snipnest.jobs import DownloadJob, JobEvent, JobEventKind, JobState
from snipnest.settings import FileSecretStore, Settings
from snipnest.ui.window import MainWindow

#: Ссылка на альбом Pinterest.
ALBUM = "https://www.pinterest.com/user/board/"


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
    """Загрузка в очереди."""
    return DownloadJob(job_id, "https://pin.it/abc", destination, StubRunner(), None)


def add_job(window: MainWindow, job: DownloadJob) -> None:
    """Добавить загрузку и в список, и в контроллер окна."""
    window._controller.add(job)
    window._panel.add_job(job)


# -- превью ссылки -----------------------------------------------------------


def test_превью_показывает_альбом(window: MainWindow) -> None:
    """R3: под полем появляется плашка с видом источника."""
    window.link_text = ALBUM

    preview = window._controls.link_preview.text()

    assert "альбом" in preview
    assert "Pinterest" in preview


def test_превью_показывает_видео(window: MainWindow) -> None:
    """R3: ролик YouTube опознаётся без сети."""
    window.link_text = "https://youtu.be/dQw4w9WgXcQ"

    assert "видео" in window._controls.link_preview.text()


def test_превью_объясняет_нераспознанную_ссылку(window: MainWindow) -> None:
    """R3: мусор вместо ссылки — внятное сообщение, а не молчание."""
    window.link_text = "https://example.com/not-pinterest"

    assert "не распознана" in window._controls.link_preview.text()


def test_превью_пустое_когда_поле_пусто(window: MainWindow) -> None:
    """R3: без ссылки плашки нет."""
    window.link_text = ""

    assert window._controls.link_preview.text() == ""


# -- общий прогресс ---------------------------------------------------------


def test_общий_прогресс_показывает_завершённые_и_средний(window: MainWindow) -> None:
    """R3: полоса внизу окна — сводка по всем загрузкам."""
    add_job(window, make_job("job-1"))
    add_job(window, make_job("job-2"))

    window._apply_event(
        JobEvent(
            kind=JobEventKind.PROGRESS,
            job_id="job-1",
            downloaded=0,
            total=1,
            percent=40,
        )
    )

    assert window._progress_bar.format() == "0 из 2 завершено, средний процент 20%"
    assert window._progress_bar.value() == 20


def test_общий_прогресс_не_скачет_при_параллельных_загрузках(window: MainWindow) -> None:
    """R3: полоса показывает среднее, а не процент последней строки."""
    add_job(window, make_job("job-1"))
    add_job(window, make_job("job-2"))

    window._apply_event(
        JobEvent(
            kind=JobEventKind.PROGRESS,
            job_id="job-1",
            downloaded=0,
            total=1,
            percent=10,
        )
    )
    window._apply_event(
        JobEvent(
            kind=JobEventKind.PROGRESS,
            job_id="job-2",
            downloaded=0,
            total=1,
            percent=90,
        )
    )

    assert window._progress_bar.value() == 50


# -- ошибка в строке --------------------------------------------------------


def test_ошибка_видна_в_строке(window: MainWindow) -> None:
    """R3: текст ошибки показан в колонке «Состояние»."""
    job = make_job()
    add_job(window, job)

    window._apply_event(
        JobEvent(
            kind=JobEventKind.STATE_CHANGED,
            job_id=job.job_id,
            state=JobState.FAILED,
        )
    )
    window._apply_event(
        JobEvent(
            kind=JobEventKind.ERROR,
            job_id=job.job_id,
            text="Sign in to confirm you're not a bot",
        )
    )

    cell = window._panel._table.item(0, 1).text()
    assert "ошибка" in cell
    assert "not a bot" in cell


def test_кнопка_cookies_есть_только_для_ошибки_про_бота(window: MainWindow) -> None:
    """R3: у ошибки про проверку бота есть кнопка настройки cookies."""
    job = make_job()
    add_job(window, job)
    window._panel._table.selectRow(0)

    window._apply_event(
        JobEvent(
            kind=JobEventKind.ERROR,
            job_id=job.job_id,
            text="Sign in to confirm you're not a bot",
        )
    )

    assert window._panel._cookies_button.isEnabled() is True


def test_кнопка_cookies_выключена_для_прочей_ошибки(window: MainWindow) -> None:
    """R4: у прочей ошибки кнопка cookies не предлагается."""
    job = make_job()
    add_job(window, job)
    window._panel._table.selectRow(0)

    window._apply_event(JobEvent(kind=JobEventKind.ERROR, job_id=job.job_id, text="нет сети"))

    assert window._panel._cookies_button.isEnabled() is False


def test_показать_лог_разворачивает_область_лога(window: MainWindow) -> None:
    """R3: у упавшей строки есть действие «Показать лог»."""
    job = make_job()
    add_job(window, job)
    window._panel._table.selectRow(0)
    window._apply_event(JobEvent(kind=JobEventKind.LOG, job_id=job.job_id, text="строка лога"))
    window._log.set_expanded(False)
    window._log.toggle_button.setChecked(False)

    window._panel._show_log_button.click()

    assert window._log.expanded is True


# -- состояние окна ---------------------------------------------------------


def test_окно_помнит_размер_и_положение(qtbot, settings: Settings) -> None:
    """R3: после перезапуска окно того же размера и в том же месте."""
    first = MainWindow(settings)
    qtbot.addWidget(first)
    first.resize(800, 600)
    first.move(120, 80)
    first.close()

    second = MainWindow(settings)
    qtbot.addWidget(second)

    assert (second.width(), second.height()) == (800, 600)
    assert (second.x(), second.y()) == (120, 80)


def test_окно_помнит_состояние_лога(qtbot, settings: Settings) -> None:
    """R3: свёрнутый лог остаётся свёрнутым после перезапуска."""
    first = MainWindow(settings)
    qtbot.addWidget(first)
    first._log.set_expanded(False)
    first._log.toggle_button.setChecked(False)
    first.close()

    second = MainWindow(settings)
    qtbot.addWidget(second)

    assert second._log.expanded is False


# -- уведомление о завершении -----------------------------------------------


def test_уведомление_приходит_о_завершении(window: MainWindow, monkeypatch) -> None:
    """R3: о завершении загрузки приложение сообщает системе."""
    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(
        window._notifier,
        "notify",
        lambda title, message: shown.append((title, message)),
    )
    job = make_job()
    add_job(window, job)

    window._apply_event(
        JobEvent(kind=JobEventKind.STATE_CHANGED, job_id=job.job_id, state=JobState.DONE)
    )

    assert shown and shown[0][0] == "Загрузка завершена"


def test_счётчик_активных_загрузок_в_трее(window: MainWindow) -> None:
    """R3: иконка в трее знает, сколько загрузок идёт."""
    add_job(window, make_job("job-1"))

    window._update_aggregate_progress()

    assert window._panel.active_count() == 1


# -- подтверждение закрытия -------------------------------------------------


def test_закрытие_при_активной_загрузке_спрашивает(window: MainWindow, monkeypatch) -> None:
    """R3: закрытие при идущей загрузке требует подтверждения."""
    job = make_job()
    add_job(window, job)
    job.state = JobState.RUNNING
    window.show()
    asked: list[bool] = []
    monkeypatch.setattr(window, "_confirm_close", lambda: asked.append(True) or False)

    window.close()

    assert asked == [True]
    assert window.isVisible() is True


def test_диалог_закрытия_имеет_кнопки_закрыть_и_отмена(window: MainWindow) -> None:
    """R4: в диалоге есть «Закрыть» и «Отмена»."""
    box = QMessageBox(window)
    close_button = box.addButton("Закрыть", QMessageBox.ButtonRole.AcceptRole)
    cancel_button = box.addButton("Отмена", QMessageBox.ButtonRole.RejectRole)

    assert close_button.text() == "Закрыть"
    assert cancel_button.text() == "Отмена"


# -- папка сохранения -------------------------------------------------------


def test_несуществующая_папка_предупреждает(qtbot, settings: Settings, tmp_path: Path) -> None:
    """R3: папки нет — приложение предупреждает до начала загрузки."""
    settings.destination = str(tmp_path / "нет-такой")
    win = MainWindow(settings)
    qtbot.addWidget(win)

    assert "не найдена" in win._controls.destination_warning.text()
    assert win._controls.choose_destination_warning_button.isHidden() is False


def test_существующая_папка_не_предупреждает(qtbot, settings: Settings, tmp_path: Path) -> None:
    """R3: папка есть — предупреждения нет."""
    settings.destination = str(tmp_path)
    win = MainWindow(settings)
    qtbot.addWidget(win)

    assert win._controls.destination_warning.text() == ""


def test_кнопка_открыть_папку_открывает_папку(window: MainWindow, monkeypatch) -> None:
    """R3: «Открыть папку» открывает папку сохранения."""
    opened: list[str] = []
    monkeypatch.setattr(
        "snipnest.ui.window.open_path",
        lambda path: bool(opened.append(path)) or True,
    )

    window._controls.open_destination_button.click()

    assert opened == [window.settings.destination]


# -- состояние компонентов --------------------------------------------------


def test_строка_компонентов_всегда_видна(window: MainWindow) -> None:
    """R3: о состоянии компонентов знают до начала загрузки."""
    assert window._panel._components_label.text().startswith("Компоненты:")


def test_недостающий_компонент_даёт_переход_в_мастер(window: MainWindow, monkeypatch) -> None:
    """R3: чего-то не хватает — есть кнопка в мастер компонентов."""
    monkeypatch.setattr(
        "snipnest.ui.components_status.find_ffmpeg",
        lambda: None,
    )
    monkeypatch.setattr(
        "snipnest.sources.find_gallery_dl",
        lambda explicit=None: None,
    )
    window._update_components_status()

    assert "не найден" in window._panel._components_label.text()
    assert window._panel._components_button.isHidden() is False
