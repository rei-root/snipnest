"""Волна 2 — сценарий владельца: узнал, что качает, и разобрался с ошибкой.

Требования, которые закрывают эту проверку:

* R3 — требования: превью ссылки, общий прогресс, ошибка в строке с
  действиями, подтверждение закрытия;
* R4 — правила: «Отмена» оставляет приложение открытым;
* AC1 — критерии приёмки: альбом опознаётся без сети, ошибка про cookies видна
  в строке и рядом есть кнопка.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from snipnest.downloader import DownloadResult
from snipnest.jobs import DownloadJob, JobEvent, JobEventKind, JobState
from snipnest.settings import FileSecretStore, Settings
from snipnest.ui.app import make_application

#: Альбом Pinterest: вид известен без сети.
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


def test_сценарий_превью_ошибки_и_закрытия(qtbot, monkeypatch, settings: Settings) -> None:
    """AC1: владелец видит, что качает, и что делать с ошибкой."""
    monkeypatch.setattr(
        "snipnest.sources.find_gallery_dl",
        lambda explicit=None: "/usr/bin/gallery-dl",
    )
    monkeypatch.setattr(
        "snipnest.sources.GalleryDlRunner",
        lambda *args, **kwargs: StubRunner(),
    )
    app, window = make_application(settings)
    qtbot.addWidget(window)

    try:
        # 1. Ссылка в поле — вид источника известен сразу.
        window.link_text = ALBUM

        assert "альбом" in window._controls.link_preview.text()

        # 2. Загрузка в списке — общий прогресс виден в полосе внизу.
        job = DownloadJob("job-1", ALBUM, "/tmp/out", StubRunner(), None)
        window._controller.add(job)
        window._panel.add_job(job)
        window._apply_event(
            JobEvent(
                kind=JobEventKind.PROGRESS,
                job_id=job.job_id,
                downloaded=0,
                total=3,
                percent=25,
            )
        )

        assert window._progress_bar.format() == "0 из 1 завершено, средний процент 25%"

        # 3. Ошибка про проверку бота видна в строке, рядом — кнопка cookies.
        window._panel._table.selectRow(0)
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
                text="ERROR: Sign in to confirm you're not a bot",
            )
        )

        cell = window._panel._table.item(0, 1).text()
        assert "not a bot" in cell
        assert window._panel._cookies_button.isEnabled() is True

        # 4. Закрытие при идущей загрузке спрашивает; «Отмена» оставляет окно.
        job.state = JobState.RUNNING
        window.show()
        window._confirm_close = lambda: False  # noqa: SLF001 — подмена ответа владельца
        window.close()

        assert window.isVisible() is True
    finally:
        window._confirm_close = lambda: True  # noqa: SLF001 — закрыть без вопроса
        window.close()
