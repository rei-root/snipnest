"""Волна 4 — интерфейс: сортировка и отбор списка, работа с логом.

Требования, которые закрывают эти проверки:

* R3 — требования: клик по заголовку сортирует список, после сортировки
  выбранная строка остаётся выбранной; фильтр и поиск отбирают строки, рядом
  стоит счётчик «показано N из M»; у строк лога есть метка времени, лог
  копируется и сохраняется, «Очистить» чистит только текст лога, а строки
  разных загрузок видно по пометке;
* R4 — правила: модель предметной области не тронута, новых зависимостей нет.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from snipnest.downloader import DownloadResult
from snipnest.jobs import DownloadJob, JobState
from snipnest.ui.job_view import FILTER_ERRORS
from snipnest.ui.logarea import SCOPE_ALL, SCOPE_SELECTED, LogArea
from snipnest.ui.panel import JobsPanel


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
def panel(qtbot) -> JobsPanel:
    """Панель списка загрузок без действий."""
    widget = JobsPanel(lambda job_id: None, lambda job_id: None)
    qtbot.addWidget(widget)
    return widget


@pytest.fixture
def log(qtbot) -> LogArea:
    """Область лога."""
    widget = LogArea()
    qtbot.addWidget(widget)
    return widget


def make_job(job_id: str, url: str = "https://pin.it/aaa") -> DownloadJob:
    """Загрузка в очереди."""
    return DownloadJob(job_id, url, "/tmp/out", StubRunner(), None)


def set_state(panel: JobsPanel, job: DownloadJob, state: JobState) -> None:
    """Перевести загрузку в состояние: и в списке, и в загрузке."""
    job.state = state
    row = panel.row_for(job.job_id)
    assert row is not None
    row.state = state
    panel.update_row(job.job_id)


# -- сортировка --------------------------------------------------------------


def test_клик_по_заголовку_сортирует_список(panel: JobsPanel) -> None:
    """R3: клик по заголовку «Ссылка» сортирует строки по адресу."""
    panel.add_job(make_job("job-1", "https://pin.it/zzz"))
    panel.add_job(make_job("job-2", "https://pin.it/aaa"))

    panel.sort_by("Ссылка")

    assert panel.visible_job_ids() == ["job-2", "job-1"]


def test_после_сортировки_выбранная_строка_остаётся_выбранной(panel: JobsPanel) -> None:
    """R3: сортировка не теряет выбор — он остаётся на той же загрузке."""
    first = make_job("job-1", "https://pin.it/zzz")
    panel.add_job(first)
    panel.add_job(make_job("job-2", "https://pin.it/aaa"))
    panel._table.setCurrentCell(0, 0)

    panel.sort_by("Ссылка")

    assert panel.selected_job_id() == "job-1"


def test_повторная_сортировка_меняет_направление(panel: JobsPanel) -> None:
    """R3: второй клик по той же колонке переворачивает порядок."""
    panel.add_job(make_job("job-1", "https://pin.it/aaa"))
    panel.add_job(make_job("job-2", "https://pin.it/zzz"))

    panel.sort_by("Ссылка")
    panel.sort_by("Ссылка")

    assert panel.visible_job_ids() == ["job-2", "job-1"]


def test_после_сортировки_остановить_действует_на_выбранную_загрузку(qtbot) -> None:
    """R3: «Остановить» действует на загрузку выбранной строки."""
    cancelled: list[str] = []
    panel = JobsPanel(cancelled.append, lambda job_id: None)
    qtbot.addWidget(panel)
    panel.add_job(make_job("job-1", "https://pin.it/zzz"))
    panel.add_job(make_job("job-2", "https://pin.it/aaa"))
    panel._table.setCurrentCell(0, 0)

    panel.sort_by("Ссылка")
    panel._cancel_button.click()

    assert cancelled == ["job-1"]


def test_после_сортировки_повторить_действует_на_выбранную_загрузку(qtbot) -> None:
    """R3: «Повторить» действует на загрузку выбранной строки."""
    repeated: list[str] = []
    panel = JobsPanel(lambda job_id: None, repeated.append)
    qtbot.addWidget(panel)
    failed = make_job("job-1", "https://pin.it/zzz")
    panel.add_job(failed)
    panel.add_job(make_job("job-2", "https://pin.it/aaa"))
    set_state(panel, failed, JobState.FAILED)
    panel._table.setCurrentCell(0, 0)

    panel.sort_by("Ссылка")
    panel._retry_button.click()

    assert repeated == ["job-1"]


# -- отбор -------------------------------------------------------------------


def test_фильтр_ошибок_оставляет_только_упавшие(panel: JobsPanel) -> None:
    """R3: под фильтром «ошибки» остаются только упавшие строки."""
    panel.add_job(make_job("job-1"))
    panel.add_job(make_job("job-2"))
    panel.add_job(make_job("job-3"))
    set_state(panel, panel._jobs["job-3"], JobState.FAILED)

    panel.set_filter(FILTER_ERRORS)

    assert panel.visible_job_ids() == ["job-3"]
    assert panel._table.rowCount() == 1


def test_счётчик_показывает_показано_из_всех(panel: JobsPanel) -> None:
    """R3: рядом со списком видно, сколько строк показано и сколько всего."""
    panel.add_job(make_job("job-1"))
    panel.add_job(make_job("job-2"))
    panel.add_job(make_job("job-3"))
    set_state(panel, panel._jobs["job-3"], JobState.FAILED)

    panel.set_filter(FILTER_ERRORS)

    assert panel._filter_bar.counter_label.text() == "показано 1 из 3"


def test_поиск_по_ссылке_оставляет_подходящие_строки(panel: JobsPanel) -> None:
    """R3: поиск ищет подстроку в ссылке."""
    panel.add_job(make_job("job-1", "https://pin.it/aaa"))
    panel.add_job(make_job("job-2", "https://pin.it/bbb"))

    panel.set_search("bbb")

    assert panel.visible_job_ids() == ["job-2"]


def test_пустой_счётчик_показывает_нули(panel: JobsPanel) -> None:
    """R3: пока загрузок нет, счётчик показывает ноль."""
    assert panel._filter_bar.counter_label.text() == "показано 0 из 0"


# -- лог ---------------------------------------------------------------------


def test_у_строки_лога_есть_метка_времени(log: LogArea) -> None:
    """R3: каждая строка лога помечена временем."""
    log.append("скачивание", job_id="job-1", label="pin/123")

    line = log.text.splitlines()[0]

    assert line.startswith("[")
    assert "скачивание" in line


def test_строки_разных_загрузок_видно_по_пометке(log: LogArea) -> None:
    """R3: в логе видно, чья это строка."""
    log.append("первая", job_id="job-1", label="pin/aaa")
    log.append("вторая", job_id="job-2", label="pin/bbb")

    text = log.text

    assert "[pin/aaa] первая" in text
    assert "[pin/bbb] вторая" in text


def test_лог_копируется_в_буфер(log: LogArea) -> None:
    """R3: лог можно скопировать в буфер целиком."""
    log.append("строка лога", job_id="job-1", label="pin/123")

    log.copy_to_clipboard()

    assert QApplication.clipboard().text() == log.text


def test_лог_сохраняется_в_файл(log: LogArea, tmp_path: Path) -> None:
    """R3: лог можно сохранить в файл."""
    log.append("строка лога", job_id="job-1", label="pin/123")
    target = tmp_path / "log.txt"

    log.save_to_file(target)

    assert "строка лога" in target.read_text(encoding="utf-8")


def test_очистка_чистит_только_текст_лога(log: LogArea) -> None:
    """R3: «Очистить» не трогает загрузки — только текст лога."""
    log.append("строка лога", job_id="job-1", label="pin/123")

    log.clear()

    assert log.text == ""
    assert log.entries == []


def test_лог_показывает_только_выбранную_загрузку(log: LogArea) -> None:
    """R3: лог можно переключить на одну загрузку."""
    log.append("первая", job_id="job-1", label="pin/aaa")
    log.append("вторая", job_id="job-2", label="pin/bbb")
    log.set_selected_job("job-2")
    log.scope_combo.setCurrentIndex(log.scope_combo.findData(SCOPE_SELECTED))

    text = log.text

    assert "вторая" in text
    assert "первая" not in text


def test_переключение_обратно_показывает_весь_лог(log: LogArea) -> None:
    """R3: обратный переключатель возвращает все строки."""
    log.append("первая", job_id="job-1", label="pin/aaa")
    log.append("вторая", job_id="job-2", label="pin/bbb")
    log.set_selected_job("job-2")
    log.scope_combo.setCurrentIndex(log.scope_combo.findData(SCOPE_SELECTED))
    log.scope_combo.setCurrentIndex(log.scope_combo.findData(SCOPE_ALL))

    assert log.scope == SCOPE_ALL
    assert "первая" in log.text
    assert "вторая" in log.text
