"""Отбор и порядок строк списка загрузок: фильтр, поиск, сортировка.

Правила живут отдельно от виджета: панель рисует список, а что в нём видно
и в каком порядке — решает этот модуль. Порядок строк таблицы и порядок
загрузок связаны по идентификатору загрузки, поэтому сортировка не трогает
соответствие «строка ↔ загрузка» — она меняет только порядок показа.
"""

from __future__ import annotations

import dataclasses

from ..jobs import JobState
from .models import JobRow

__all__ = [
    "FILTER_ALL",
    "FILTER_ACTIVE",
    "FILTER_ERRORS",
    "FILTER_DONE",
    "FILTER_CHOICES",
    "SORTABLE_COLUMNS",
    "ListView",
]

#: Фильтр «все»: показывать все загрузки.
FILTER_ALL = "все"
#: Фильтр «активные»: загрузки в очереди и выполняющиеся.
FILTER_ACTIVE = "активные"
#: Фильтр «ошибки»: только упавшие загрузки.
FILTER_ERRORS = "ошибки"
#: Фильтр «завершённые»: только завершённые загрузки.
FILTER_DONE = "завершённые"

#: Фильтры в порядке показа: значение и подпись.
FILTER_CHOICES: tuple[tuple[str, str], ...] = (
    (FILTER_ALL, "Все"),
    (FILTER_ACTIVE, "Активные"),
    (FILTER_ERRORS, "Ошибки"),
    (FILTER_DONE, "Завершённые"),
)

#: Колонки, по которым список умеет сортироваться.
SORTABLE_COLUMNS: tuple[str, ...] = (
    "Ссылка",
    "Состояние",
    "Прогресс",
    "Скорость",
    "Файлы",
    "Итог",
)

#: Порядок состояний для сортировки — как в домене.
STATE_ORDER: dict[JobState, int] = {
    JobState.QUEUED: 0,
    JobState.RUNNING: 1,
    JobState.DONE: 2,
    JobState.FAILED: 3,
    JobState.CANCELLED: 4,
}

#: Ключ сортировки строки: значения ключа сравниваются между собой.
SortKey = tuple[object, ...]


@dataclasses.dataclass
class ListView:
    """Что показываем в списке загрузок и в каком порядке."""

    #: Выбранный фильтр.
    filter_mode: str = FILTER_ALL
    #: Подстрока поиска в ссылке.
    search: str = ""
    #: Колонка сортировки; пусто — порядок добавления.
    sort_column: str = ""
    #: Направление сортировки: True — по убыванию.
    descending: bool = False

    def matches(self, row: JobRow) -> bool:
        """Подходит ли строка под фильтр и поиск."""
        if not self._matches_filter(row):
            return False
        return self._matches_search(row)

    def order(self, order: list[str], rows: dict[str, JobRow]) -> list[str]:
        """Идентификаторы загрузок в порядке показа."""
        visible = [job_id for job_id in order if job_id in rows and self.matches(rows[job_id])]
        if self.sort_column:
            visible.sort(key=lambda job_id: self._key(rows[job_id]), reverse=self.descending)
        return visible

    def toggle_sort(self, column: str) -> None:
        """Отсортировать по колонке; повторный клик — обратный порядок."""
        if self.sort_column == column:
            self.descending = not self.descending
            return
        self.sort_column = column
        self.descending = False

    # -- внутреннее ---------------------------------------------------------

    def _matches_filter(self, row: JobRow) -> bool:
        """Подходит ли строка под выбранный фильтр."""
        if self.filter_mode == FILTER_ACTIVE:
            return row.state in (JobState.QUEUED, JobState.RUNNING)
        if self.filter_mode == FILTER_ERRORS:
            return row.state is JobState.FAILED
        if self.filter_mode == FILTER_DONE:
            return row.state is JobState.DONE
        return True

    def _matches_search(self, row: JobRow) -> bool:
        """Содержит ли ссылка искомую подстроку."""
        needle = self.search.strip().lower()
        if not needle:
            return True
        return needle in row.url.lower()

    def _key(self, row: JobRow) -> SortKey:
        """Ключ сортировки: по данным строки, а не по подписи в ячейке."""
        if self.sort_column == "Ссылка":
            return (row.url.lower(),)
        if self.sort_column == "Состояние":
            return (float(STATE_ORDER.get(row.state, len(STATE_ORDER))),)
        if self.sort_column == "Прогресс":
            return (float(row.progress_percent), float(row.downloaded))
        if self.sort_column == "Скорость":
            return (float(row.bytes_per_second),)
        if self.sort_column == "Файлы":
            return (float(len(row.files)),)
        if self.sort_column == "Итог":
            return (float(row.downloaded), float(row.skipped), float(row.total))
        return ()
