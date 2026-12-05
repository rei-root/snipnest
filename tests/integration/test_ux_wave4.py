"""Волна 4 — окно целиком: сортировка не теряет выбор, лог помечает загрузки.

Требования, которые закрывают эти проверки:

* R3 — требования: после сортировки выбранная строка остаётся выбранной, а
  действия и список файлов относятся к ней; счётчик показывает, сколько
  строк показано; в логе видно, чья это строка, и лог можно оставить только
  для выбранной загрузки;
* R4 — правила: закрытие при активной загрузке — в том числе стоящей в
  очереди — спрашивает подтверждения; модель предметной области не тронута.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from snipnest.downloader import DownloadResult
from snipnest.jobs import DownloadJob, JobEvent, JobEventKind
from snipnest.settings import FileSecretStore, Settings
from snipnest.ui.window import MainWindow


class StubRunner:
    """Подмена исполнителя: загрузка ничего не делает."""

    name = "gallery-dl"

    def count_files(self, url: str) -> int:
        return 0

    def run(self, url: str, *, simulate: bool = False) -> DownloadResult:
        return DownloadResult(0, 0, 0, 0, ())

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


def make_job(job_id: str, url: str = "https://pin.it/aaa") -> DownloadJob:
    """Загрузка в очереди."""
    return DownloadJob(job_id, url, "/tmp/out", StubRunner(), None)


def add_job(window: MainWindow, job: DownloadJob) -> None:
    """Добавить загрузку в окно."""
    window._controller.add(job)
    window._panel.add_job(job)
    window._panel.update_row(job.job_id)


def test_после_сортировки_выбранная_загрузка_остаётся_выбранной(window: MainWindow) -> None:
    """R3: сортировка не теряет выбор строки."""
    add_job(window, make_job("job-1", "https://pin.it/zzz"))
    add_job(window, make_job("job-2", "https://pin.it/aaa"))
    window._panel._table.setCurrentCell(0, 0)

    window._panel.sort_by("Ссылка")

    assert window._panel.selected_job_id() == "job-1"


def test_после_сортировки_показываются_файлы_выбранной_загрузки(window: MainWindow) -> None:
    """R3: список файлов относится к выбранной загрузке и после сортировки."""
    first = make_job("job-1", "https://pin.it/zzz")
    add_job(window, first)
    add_job(window, make_job("job-2", "https://pin.it/aaa"))
    row = window._panel.row_for("job-1")
    assert row is not None
    row.files = ["/tmp/out/картинка.jpg"]
    window._panel.update_row("job-1")
    window._panel._table.setCurrentCell(0, 0)

    window._panel.sort_by("Ссылка")

    assert window._panel.selected_file_names() == ["картинка.jpg"]


def test_счётчик_рядом_со_списком_показывает_показано_из_всех(window: MainWindow) -> None:
    """R3: счётчик показывает, сколько строк показано и сколько всего."""
    add_job(window, make_job("job-1"))
    add_job(window, make_job("job-2"))

    window._panel.set_filter("ошибки")

    assert window._panel._filter_bar.counter_label.text() == "показано 0 из 2"


def test_в_логе_видно_чья_это_строка(window: MainWindow) -> None:
    """R3: строки лога разных загрузок различаются."""
    add_job(window, make_job("job-1", "https://pin.it/aaa"))
    add_job(window, make_job("job-2", "https://pin.it/bbb"))

    window._apply_event(JobEvent(kind=JobEventKind.LOG, job_id="job-1", text="первая"))
    window._apply_event(JobEvent(kind=JobEventKind.LOG, job_id="job-2", text="вторая"))

    text = window._log.text
    assert "aaa] первая" in text
    assert "bbb] вторая" in text


def test_лог_показывает_строки_только_выбранной_загрузки(window: MainWindow) -> None:
    """R3: лог можно переключить на одну выбранную загрузку."""
    add_job(window, make_job("job-1", "https://pin.it/aaa"))
    add_job(window, make_job("job-2", "https://pin.it/bbb"))
    window._apply_event(JobEvent(kind=JobEventKind.LOG, job_id="job-1", text="первая"))
    window._apply_event(JobEvent(kind=JobEventKind.LOG, job_id="job-2", text="вторая"))
    window._panel._table.setCurrentCell(1, 0)

    window._log.scope_combo.setCurrentIndex(window._log.scope_combo.findData("выбранная"))

    text = window._log.text
    assert "вторая" in text
    assert "первая" not in text


def test_закрытие_при_загрузке_в_очереди_спрашивает(window: MainWindow, monkeypatch) -> None:
    """R4: закрытие при активной загрузке спрашивает — и в очереди тоже."""
    add_job(window, make_job("job-1"))
    window.show()
    asked: list[bool] = []
    monkeypatch.setattr(window, "_confirm_close", lambda: asked.append(True) or False)

    window.close()

    assert asked == [True]
    assert window.isVisible() is True


def test_закрытие_без_загрузок_не_спрашивает(window: MainWindow, monkeypatch) -> None:
    """R4: без активных загрузок окно закрывается без вопроса."""
    window.show()
    asked: list[bool] = []
    monkeypatch.setattr(window, "_confirm_close", lambda: asked.append(True) or False)

    window.close()

    assert asked == []
