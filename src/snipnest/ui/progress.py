"""Общий прогресс по списку загрузок.

Полоса внизу окна брала процент последней обновившейся строки: при
параллельных загрузках она скачет и ничего конкретного не значит. Теперь
это сводка по всем загрузкам — сколько завершено и средний процент.
"""

from __future__ import annotations

import dataclasses

from ..jobs import JobState
from .models import JobRow

__all__ = ["ProgressSummary", "summarize_progress"]


@dataclasses.dataclass(frozen=True)
class ProgressSummary:
    """Сводка по загрузкам: сколько завершено и какой средний процент."""

    total: int
    done: int
    average: int

    @property
    def label(self) -> str:
        """Подпись для полосы: «2 из 5 завершено, средний процент 40%»."""
        return f"{self.done} из {self.total} завершено, средний процент {self.average}%"


def summarize_progress(rows: list[JobRow]) -> ProgressSummary:
    """Сводка по строкам списка загрузок."""
    if not rows:
        return ProgressSummary(total=0, done=0, average=0)
    done = sum(1 for row in rows if row.state is JobState.DONE)
    average = sum(_row_percent(row) for row in rows) // len(rows)
    return ProgressSummary(total=len(rows), done=done, average=average)


def _row_percent(row: JobRow) -> int:
    """Процент строки: завершённая — сто, остальные — по исполнителю."""
    if row.state is JobState.DONE:
        return 100
    return row.progress_percent
