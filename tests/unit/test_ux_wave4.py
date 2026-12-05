"""Волна 4 — отбор и порядок строк списка, строки лога.

Требования, которые закрывают эти проверки:

* R3 — требования: список сортируется по заголовку, отбирается фильтром и
  поиском по ссылке, рядом стоит счётчик «показано N из M»; у каждой строки
  лога есть метка времени и пометка, чья это строка;
* R4 — правила: сортировка сравнивает данные строки, а не подпись в ячейке;
  модель предметной области не тронута, новых зависимостей нет.
"""

from __future__ import annotations

from datetime import datetime

from snipnest.jobs import JobState
from snipnest.ui.job_view import (
    FILTER_ACTIVE,
    FILTER_ALL,
    FILTER_DONE,
    FILTER_ERRORS,
    ListView,
)
from snipnest.ui.logbuffer import LogEntry, short_link, timestamp
from snipnest.ui.models import JobRow


def make_row(
    job_id: str,
    url: str,
    state: JobState = JobState.QUEUED,
    *,
    percent: int | None = None,
    speed: float = 0.0,
    files: int = 0,
) -> JobRow:
    """Строка списка загрузок с заданным состоянием и числами."""
    row = JobRow(job_id=job_id, url=url, destination="/tmp/out")
    row.state = state
    row.percent = percent
    row.bytes_per_second = speed
    row.files = [f"/tmp/out/{index}" for index in range(files)]
    return row


def rows() -> dict[str, JobRow]:
    """Три загрузки: в очереди, выполняется, ошибка."""
    return {
        "job-1": make_row("job-1", "https://pin.it/aaa", JobState.QUEUED),
        "job-2": make_row("job-2", "https://pin.it/bbb", JobState.RUNNING),
        "job-3": make_row("job-3", "https://pin.it/ccc", JobState.FAILED),
    }


def test_фильтр_ошибок_оставляет_только_упавшие() -> None:
    """R3: под фильтром «ошибки» остаются только упавшие строки."""
    view = ListView(filter_mode=FILTER_ERRORS)

    visible = view.order(["job-1", "job-2", "job-3"], rows())

    assert visible == ["job-3"]


def test_фильтр_активных_берёт_очередь_и_выполняющиеся() -> None:
    """R3: активные загрузки — это очередь и выполнение."""
    view = ListView(filter_mode=FILTER_ACTIVE)

    visible = view.order(["job-1", "job-2", "job-3"], rows())

    assert visible == ["job-1", "job-2"]


def test_фильтр_завершённых_берёт_только_завершённые() -> None:
    """R3: завершённые загрузки — отдельная группа."""
    data = rows()
    data["job-4"] = make_row("job-4", "https://pin.it/ddd", JobState.DONE)
    view = ListView(filter_mode=FILTER_DONE)

    visible = view.order(["job-1", "job-2", "job-3", "job-4"], data)

    assert visible == ["job-4"]


def test_поиск_ищет_подстроку_в_ссылке_без_регистра() -> None:
    """R3: поиск идёт по адресу и не различает регистр."""
    view = ListView(search="BBB")

    visible = view.order(["job-1", "job-2", "job-3"], rows())

    assert visible == ["job-2"]


def test_поиск_и_фильтр_складываются() -> None:
    """R3: строка нужна и по фильтру, и по поиску."""
    view = ListView(filter_mode=FILTER_ERRORS, search="pin.it")

    visible = view.order(["job-1", "job-2", "job-3"], rows())

    assert visible == ["job-3"]


def test_пустой_поиск_показывает_все_строки() -> None:
    """R3: без поиска виден весь список."""
    view = ListView(filter_mode=FILTER_ALL, search="   ")

    visible = view.order(["job-1", "job-2", "job-3"], rows())

    assert visible == ["job-1", "job-2", "job-3"]


def test_сортировка_по_состоянию_идёт_по_порядку_домена() -> None:
    """R4: состояния сортируются как в домене, а не по алфавиту."""
    view = ListView()
    view.toggle_sort("Состояние")

    visible = view.order(["job-3", "job-2", "job-1"], rows())

    assert visible == ["job-1", "job-2", "job-3"]


def test_сортировка_по_прогрессу_идёт_по_проценту() -> None:
    """R4: сравниваются данные строки, а не подпись в ячейке."""
    data = {
        "job-1": make_row("job-1", "https://pin.it/a", percent=10),
        "job-2": make_row("job-2", "https://pin.it/b", percent=80),
    }
    view = ListView()
    view.toggle_sort("Прогресс")

    visible = view.order(["job-1", "job-2"], data)

    assert visible == ["job-1", "job-2"]


def test_сортировка_по_скорости_идёт_по_байтам() -> None:
    """R4: скорость сравнивается числом байт в секунду."""
    data = {
        "job-1": make_row("job-1", "https://pin.it/a", speed=1024.0),
        "job-2": make_row("job-2", "https://pin.it/b", speed=10.0),
    }
    view = ListView()
    view.toggle_sort("Скорость")

    visible = view.order(["job-1", "job-2"], data)

    assert visible == ["job-2", "job-1"]


def test_сортировка_по_ссылке_идёт_по_алфавиту() -> None:
    """R4: ссылки сортируются по тексту."""
    data = {
        "job-1": make_row("job-1", "https://pin.it/zzz"),
        "job-2": make_row("job-2", "https://pin.it/aaa"),
    }
    view = ListView()
    view.toggle_sort("Ссылка")

    visible = view.order(["job-1", "job-2"], data)

    assert visible == ["job-2", "job-1"]


def test_повторный_клик_меняет_направление() -> None:
    """R3: клик по той же колонке переворачивает порядок."""
    view = ListView()
    view.toggle_sort("Ссылка")
    view.toggle_sort("Ссылка")

    visible = view.order(["job-2", "job-1"], rows())

    assert view.descending is True
    assert visible == ["job-2", "job-1"]


def test_равные_строки_сохраняют_порядок_добавления() -> None:
    """R4: одинаковые строки не меняются местами при сортировке."""
    data = {
        "job-1": make_row("job-1", "https://pin.it/same"),
        "job-2": make_row("job-2", "https://pin.it/same"),
    }
    view = ListView()
    view.toggle_sort("Ссылка")

    visible = view.order(["job-1", "job-2"], data)

    assert visible == ["job-1", "job-2"]


def test_короткая_метка_ссылки_берёт_хвост_адреса() -> None:
    """R3: по метке в логе видно, чья это строка."""
    assert short_link("https://www.pinterest.com/pin/1234567890/") == "pin/1234567890"
    assert short_link("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "watch?v=dQw4w9WgXcQ"
    assert short_link("https://example.com") == "example.com"


def test_короткая_метка_ссылки_обрезается() -> None:
    """R3: длинный хвост адреса не занимает строку лога."""
    label = short_link(f"https://pin.it/{'a' * 40}")

    assert len(label) == 24
    assert label.endswith("…")


def test_строка_лога_имеет_время_и_пометку() -> None:
    """R3: у строки лога есть метка времени и пометка загрузки."""
    entry = LogEntry(time="12:34:56", text="скачивание", job_id="job-1", label="pin/123")

    assert entry.line() == "[12:34:56] [pin/123] скачивание"


def test_строка_лога_без_пометки_остаётся_с_временем() -> None:
    """R3: строка без загрузки тоже помечена временем."""
    entry = LogEntry(time="12:34:56", text="готово")

    assert entry.line() == "[12:34:56] готово"


def test_метка_времени_это_часы_минуты_секунды() -> None:
    """R3: время в строке лога — часы, минуты, секунды."""
    moment = datetime(2026, 12, 5, 9, 8, 7)

    assert timestamp(moment) == "09:08:07"


def test_строка_лога_относится_к_своей_загрузке() -> None:
    """R3: по загрузке строка отбирается из лога."""
    entry = LogEntry(time="12:34:56", text="скачивание", job_id="job-1")

    assert entry.belongs_to("job-1") is True
    assert entry.belongs_to("job-2") is False
