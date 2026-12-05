"""Записи лога: время, чья строка, текст — и правила их показа.

Лог накапливает строки от исполнителя. Каждая строка помнит, когда пришла и
к какой загрузке относится: по этому видно, чья она, и можно показать лог
одной загрузки. Правила разметки живут здесь, а виджет только рисует.
"""

from __future__ import annotations

import dataclasses
from datetime import datetime

__all__ = ["LogEntry", "short_link", "timestamp", "SHORT_LINK_LIMIT"]

#: Длина короткой метки ссылки в строке лога.
SHORT_LINK_LIMIT = 24

#: Формат метки времени в строке лога.
TIME_FORMAT = "%H:%M:%S"


def timestamp(moment: datetime | None = None) -> str:
    """Метка времени строки лога: часы, минуты, секунды."""
    return (moment or datetime.now()).strftime(TIME_FORMAT)


def short_link(url: str, limit: int = SHORT_LINK_LIMIT) -> str:
    """Короткая метка ссылки: хвост адреса без схемы и host.

    По ней в логе видно, чья это строка: у Pinterest — путь до картинки или
    альбома, у YouTube — адрес ролика.
    """
    text = url.strip()
    for prefix in ("https://", "http://"):
        if text.startswith(prefix):
            text = text[len(prefix) :]
            break
    host, _, path = text.partition("/")
    tail = path.rstrip("/")
    if not tail:
        tail = host
    if len(tail) > limit:
        return tail[: limit - 1] + "…"
    return tail


@dataclasses.dataclass(frozen=True)
class LogEntry:
    """Строка лога: когда пришла, чья она и что в ней написано."""

    #: Метка времени: «12:34:56».
    time: str
    #: Текст строки.
    text: str
    #: Идентификатор загрузки, если строка от загрузки.
    job_id: str | None = None
    #: Короткая метка загрузки: хвост ссылки.
    label: str = ""

    def line(self) -> str:
        """Строка лога в виде, в котором её видит владелец."""
        parts = [f"[{self.time}]"]
        if self.label:
            parts.append(f"[{self.label}]")
        parts.append(self.text)
        return " ".join(parts)

    def belongs_to(self, job_id: str | None) -> bool:
        """Относится ли строка к загрузке."""
        return job_id is not None and self.job_id == job_id
