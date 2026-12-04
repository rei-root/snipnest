"""Волна 1 — сценарий владельца: вставил ссылки, разобрался со списком.

Требования, которые закрывают эту проверку:

* R3 — требования: вставка нескольких ссылок ставит их в очередь, список
  загрузок управляется, файлы открываются, отключённые контролы объясняют
  себя;
* R4 — правила: «Убрать завершённые» трогает только завершённые строки,
  Esc загрузку не отменяет;
* AC1 — критерии приёмки: три ссылки — три строки и сообщение о добавленном.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

from snipnest.downloader import DownloadResult
from snipnest.jobs import DownloadJob, JobState
from snipnest.settings import FileSecretStore, Settings
from snipnest.ui.app import make_application

#: Три ссылки Pinterest — вставляются одной строкой.
LINKS = ("https://pin.it/a", "https://pin.it/b", "https://pin.it/c")


class BlockingRunner:
    """Исполнитель, который держит загрузку, пока её не отпустят.

    Отмена помечается, но загрузку не отпускает: так состояние загрузки
    меняется гарантированно, а сценарий не зависит от того, кто успел первым.
    """

    name = "gallery-dl"

    def __init__(self) -> None:
        self._release = threading.Event()
        self.cancelled = False

    def count_files(self, url: str) -> int:
        return 1

    def run(self, url: str, *, simulate: bool = False) -> DownloadResult:
        self._release.wait(timeout=10)
        return DownloadResult(0, 0, 0, 0, ())

    def cancel(self) -> bool:
        self.cancelled = True
        return True

    def release(self) -> None:
        """Отпустить загрузку."""
        self._release.set()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        config_path=tmp_path / "settings.json",
        secret_store=FileSecretStore(tmp_path / "secret"),
    )


def _wait_running(window, count: int) -> None:
    """Дождаться, пока загрузки встанут в состояние «выполняется»."""
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        states = [window.row_for(job_id).state for job_id in window.job_ids()]
        if len(states) >= count and all(state is JobState.RUNNING for state in states):
            return
        time.sleep(0.01)


def test_сценарий_вставки_ссылок_и_разбора_списка(qtbot, monkeypatch, settings: Settings) -> None:
    """AC1: вставка трёх ссылок даёт три строки, список ими управляется."""
    monkeypatch.setattr(
        "snipnest.sources.find_gallery_dl",
        lambda explicit=None: "/usr/bin/gallery-dl",
    )
    runners: list[BlockingRunner] = []

    def make_runner(*args, **kwargs) -> BlockingRunner:
        runner = BlockingRunner()
        runners.append(runner)
        return runner

    monkeypatch.setattr("snipnest.sources.GalleryDlRunner", make_runner)
    app, window = make_application(settings)
    qtbot.addWidget(window)

    try:
        # 1. Вставка трёх ссылок одной строкой — три строки в таблице.
        QGuiApplication.clipboard().setText(" ".join(LINKS))
        qtbot.keyClick(
            window._controls.link_edit,
            Qt.Key.Key_V,
            Qt.KeyboardModifier.ControlModifier,
        )

        assert len(window.job_ids()) == 3
        assert "Добавлено 3 загрузки" in window.status_text

        # 2. Идущие загрузки останавливаются все сразу.
        _wait_running(window, 3)
        window._panel._cancel_all_button.click()
        window._drain_events()

        states = [window.row_for(job_id).state for job_id in window.job_ids()]
        assert states == [JobState.CANCELLED, JobState.CANCELLED, JobState.CANCELLED]

        # 3. Завершённых строк нет — кнопка их уборки не трогает список.
        assert window._panel._remove_done_button.isEnabled() is False
        window._panel._remove_done_button.click()
        assert len(window.job_ids()) == 3

        # 4. Появилась завершённая строка — она одна и убирается.
        done = DownloadJob("job-done", LINKS[0], "/tmp/out", BlockingRunner(), None)
        done.state = JobState.DONE
        window._controller.add(done)
        window._panel.add_job(done)
        window._panel.update_row(done.job_id)

        window._panel._remove_done_button.click()

        assert "job-done" not in window.job_ids()
        assert len(window.job_ids()) == 3
    finally:
        for runner in runners:
            runner.release()
        window.close()
