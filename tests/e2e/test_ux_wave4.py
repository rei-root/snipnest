"""Волна 4 — сценарий: сортировка, отбор и работа с логом.

Требования, которые закрывают эти проверки:

* R3 — требования: список сортируется, отбирается фильтром и поиском, рядом
  стоит счётчик «показано N из M»; выбор строки и действия переживают
  сортировку; в логе видно, чья это строка, и лог переключается на одну
  загрузку;
* R4 — правила: модель предметной области не тронута, новых зависимостей нет.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from snipnest.downloader import DownloadResult
from snipnest.jobs import DownloadJob, JobEvent, JobEventKind, JobState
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


def make_job(job_id: str, url: str) -> DownloadJob:
    """Загрузка в очереди."""
    return DownloadJob(job_id, url, "/tmp/out", StubRunner(), None)


def add_job(window: MainWindow, job: DownloadJob, state: JobState) -> None:
    """Добавить загрузку в окно и перевести её в состояние."""
    job.state = state
    window._controller.add(job)
    window._panel.add_job(job)
    row = window._panel.row_for(job.job_id)
    assert row is not None
    row.state = state
    window._panel.update_row(job.job_id)


def test_сценарий_сортировки_отбора_и_лога(window: MainWindow) -> None:
    """R3: сортировка, отбор, счётчик и лог работают вместе."""
    add_job(window, make_job("job-1", "https://pin.it/zzz"), JobState.QUEUED)
    add_job(window, make_job("job-2", "https://pin.it/mmm"), JobState.DONE)
    add_job(window, make_job("job-3", "https://pin.it/aaa"), JobState.FAILED)

    # 1. Фильтр «ошибки» оставляет только упавшую строку, счётчик виден.
    window._panel.set_filter("ошибки")

    assert window._panel.visible_job_ids() == ["job-3"]
    assert window._panel._filter_bar.counter_label.text() == "показано 1 из 3"

    # 2. Поиск сужает отбор: упавшая строка подходит по адресу.
    window._panel.set_search("AAA")

    assert window._panel.visible_job_ids() == ["job-3"]

    # 3. Возврат ко всем загрузкам и сортировка по адресу.
    window._panel.set_search("")
    window._panel.set_filter("все")
    window._panel._table.setCurrentCell(0, 0)

    window._panel.sort_by("Ссылка")

    assert window._panel.visible_job_ids() == ["job-3", "job-2", "job-1"]
    assert window._panel.selected_job_id() == "job-1"

    # 4. «Убрать завершённые» убирает завершённую строку и после сортировки.
    window._panel._remove_done_button.click()

    assert "job-2" not in window._panel.job_ids()

    # 5. В логе видно, чья это строка, и лог переключается на выбранную загрузку.
    window._apply_event(JobEvent(kind=JobEventKind.LOG, job_id="job-1", text="первая"))
    window._apply_event(JobEvent(kind=JobEventKind.LOG, job_id="job-3", text="вторая"))

    assert "zzz] первая" in window._log.text
    assert "aaa] вторая" in window._log.text

    window._log.set_selected_job("job-3")
    window._log.scope_combo.setCurrentIndex(window._log.scope_combo.findData("выбранная"))

    assert "вторая" in window._log.text
    assert "первая" not in window._log.text
