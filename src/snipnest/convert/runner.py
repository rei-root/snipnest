"""Запуск конвертации: ffmpeg в отдельном потоке, прогресс и отмена.

Картинки переводит приложение само (Qt), звук и видео — ffmpeg. Модуль не
знает про Qt: события отдаются подписчику, интерфейс сам решает, что с ними
делать.
"""

from __future__ import annotations

import dataclasses
import enum
import re
import subprocess
import threading
from collections.abc import Callable, Sequence

from ..binaries import build_child_env
from .command import build_ffmpeg_args
from .images import convert_image_file
from .plan import ConversionPlan, uses_ffmpeg
from .probe import MediaInfo

__all__ = [
    "ConversionEvent",
    "ConversionEventKind",
    "ConversionOutcome",
    "ConversionRunner",
    "overall_percent",
    "parse_duration_line",
    "parse_progress_line",
    "progress_label",
]

_TIME_RE = re.compile(r"time=(\d+):(\d+):(\d+(?:[.,]\d+)?)")
_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:[.,]\d+)?)")

#: Строки ffmpeg об ошибке: по ним понятно, что конвертация не удалась.
_ERROR_MARKERS = ("error", "invalid", "no such file", "unknown", "unsupported")


class ConversionEventKind(enum.Enum):
    """События конвертации, которые видит интерфейс."""

    PROBED = "probed"
    PROGRESS = "progress"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"
    LOG = "log"


@dataclasses.dataclass(frozen=True)
class ConversionEvent:
    """Одно событие конвертации."""

    kind: ConversionEventKind
    job_id: str
    text: str = ""
    percent: float | None = None
    output: str = ""
    info: MediaInfo | None = None


@dataclasses.dataclass(frozen=True)
class ConversionOutcome:
    """Итог одной конвертации."""

    ok: bool
    output: str = ""
    error: str = ""
    cancelled: bool = False


def parse_progress_line(line: str) -> float | None:
    """Сколько секунд обработано — из строки прогресса ffmpeg.

    ``None``, если в строке нет времени: это не строка прогресса.
    """
    match = _TIME_RE.search(line)
    if match is None:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds.replace(",", "."))


def parse_duration_line(line: str) -> float | None:
    """Длительность файла — из строки ffmpeg «Duration: 00:01:30.00».

    Нужна как запасной вариант: если ffprobe недоступен, длительность
    узнаётся из вывода самого ffmpeg, и проценты прогресса считаются.
    """
    match = _DURATION_RE.search(line)
    if match is None:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds.replace(",", "."))


def overall_percent(percents: Sequence[float]) -> int:
    """Общий прогресс пачки: средний процент по всем файлам.

    Среднее, а не число готовых файлов: полоса должна двигаться сразу, пока
    идёт первый файл, и показывать общий объём работы.
    """
    if not percents:
        return 0
    return int(sum(percents) / len(percents))


def progress_label(percent: float) -> str:
    """Подпись прогресса в строке списка: «идёт 42%»."""
    return f"идёт {int(percent)}%"


class ConversionRunner:
    """Переводит файл по плану и раздаёт события.

    Один экземпляр — одна конвертация: поток и отмена относятся к ней.
    """

    def __init__(
        self,
        ffmpeg_path: str | None = None,
        on_event: Callable[[ConversionEvent], None] | None = None,
    ) -> None:
        self._ffmpeg_path = ffmpeg_path
        self._on_event = on_event
        self._process: subprocess.Popen[str] | None = None
        self._lock = threading.Lock()
        self._cancelled = False

    def run(self, job_id: str, plan: ConversionPlan) -> ConversionOutcome:
        """Перевести файл и дождаться итога."""
        if not uses_ffmpeg(plan):
            return self._run_image(job_id, plan)
        if self._ffmpeg_path is None:
            return ConversionOutcome(
                False,
                error="ffmpeg не найден: установите компонент через меню «Файл»",
            )
        return self._run_ffmpeg(job_id, plan)

    def cancel(self) -> bool:
        """Остановить текущую конвертацию. True, если она шла."""
        with self._lock:
            self._cancelled = True
            process = self._process
        if process is None or process.poll() is not None:
            return False
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
        return True

    @property
    def cancelled(self) -> bool:
        """Просили ли остановить текущую конвертацию."""
        with self._lock:
            return self._cancelled

    def _run_image(self, job_id: str, plan: ConversionPlan) -> ConversionOutcome:
        """Перевести картинку средствами Qt."""
        try:
            output = convert_image_file(plan)
        except Exception as exc:  # noqa: BLE001 - ошибка не должна ронять поток
            return ConversionOutcome(False, error=str(exc) or exc.__class__.__name__)
        if output is None:
            return ConversionOutcome(False, error="не удалось перевести картинку")
        self._emit(ConversionEvent(ConversionEventKind.DONE, job_id, output=str(output)))
        return ConversionOutcome(True, output=str(output))

    def _run_ffmpeg(self, job_id: str, plan: ConversionPlan) -> ConversionOutcome:
        """Перевести звук или видео средствами ffmpeg."""
        args = build_ffmpeg_args(plan, self._ffmpeg_path or "ffmpeg")
        try:
            process = subprocess.Popen(
                args,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=build_child_env(),
            )
        except OSError as exc:
            return ConversionOutcome(False, error=str(exc) or exc.__class__.__name__)

        with self._lock:
            self._process = process

        errors: list[str] = []
        duration = plan.duration
        if process.stderr is not None:
            for line in process.stderr:
                text = line.strip()
                if not text:
                    continue
                self._emit(ConversionEvent(ConversionEventKind.LOG, job_id, text=text))
                if _is_error_line(text):
                    errors.append(text)
                if duration <= 0:
                    # Длительность узнаём из вывода ffmpeg: без неё проценты
                    # прогресса считать не от чего.
                    found = parse_duration_line(text)
                    if found is not None:
                        duration = found
                seconds = parse_progress_line(text)
                if seconds is not None:
                    self._emit_progress(job_id, seconds, duration)
        returncode = process.wait()
        with self._lock:
            self._process = None

        if self.cancelled:
            self._emit(ConversionEvent(ConversionEventKind.CANCELLED, job_id))
            return ConversionOutcome(False, cancelled=True, error="остановлено")
        if returncode != 0:
            message = "\n".join(errors[-3:]) or f"ffmpeg завершился с кодом {returncode}"
            self._emit(ConversionEvent(ConversionEventKind.FAILED, job_id, text=message))
            return ConversionOutcome(False, error=message)
        self._emit(
            ConversionEvent(ConversionEventKind.DONE, job_id, output=str(plan.output)),
        )
        return ConversionOutcome(True, output=str(plan.output))

    def _emit_progress(self, job_id: str, seconds: float, duration: float) -> None:
        """Отдать прогресс: процент от известной длительности."""
        percent: float | None = None
        if duration > 0:
            percent = max(0.0, min(100.0, seconds / duration * 100))
        self._emit(ConversionEvent(ConversionEventKind.PROGRESS, job_id, percent=percent))

    def _emit(self, event: ConversionEvent) -> None:
        if self._on_event is not None:
            self._on_event(event)


def _is_error_line(text: str) -> bool:
    """Похоже ли это на строку об ошибке ffmpeg."""
    lowered = text.lower()
    return any(marker in lowered for marker in _ERROR_MARKERS)
