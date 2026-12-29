"""Запуск конвертации: ffmpeg в отдельном потоке, прогресс и отмена.

Картинки переводит приложение само (Qt), звук и видео — ffmpeg. Нейросетевое
увеличение фото — тоже внешняя программа: движок работает минуты, и его надо
уметь остановить. Модуль не знает про Qt: события отдаются подписчику,
интерфейс сам решает, что с ними делать.
"""

from __future__ import annotations

import dataclasses
import enum
import re
import subprocess
import tempfile
import threading
from collections.abc import Callable, Sequence
from pathlib import Path

from ..binaries import build_child_env
from ..components.vulkan import vulkan_available, vulkan_missing_message
from .command import build_ffmpeg_args
from .images import (
    convert_image_file,
    load_image,
    prepare_engine_input,
    read_engine_result,
    write_image,
)
from .plan import ConversionPlan, scaled_dimensions, uses_ffmpeg
from .probe import MediaInfo
from .targets import MediaKind, extension_of
from .upscale import (
    ENGINE_ERROR_MARKERS,
    PLAIN_ENGINE,
    build_engine_command,
    engine_by_id,
    engine_missing_message,
    find_engine_binary,
    parse_engine_progress,
)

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
        engine_threads: int = 1,
    ) -> None:
        self._ffmpeg_path = ffmpeg_path
        self._on_event = on_event
        self._engine_threads = engine_threads
        self._process: subprocess.Popen[str] | None = None
        self._lock = threading.Lock()
        self._cancelled = False

    def run(self, job_id: str, plan: ConversionPlan) -> ConversionOutcome:
        """Перевести файл и дождаться итога."""
        scale = plan.options.scale
        if scale.engine != PLAIN_ENGINE and scale.mode != "asis" and scale.factor > 1.0001:
            return self._run_upscale(job_id, plan)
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

    def _run_upscale(self, job_id: str, plan: ConversionPlan) -> ConversionOutcome:
        """Увеличить фото нейросетью: движок работает отдельным процессом.

        Отдельным процессом — ради отмены и прогресса: движок считает
        минуты, а его вывод идёт в stderr.
        """
        engine = engine_by_id(plan.options.scale.engine)
        if engine is None:
            return ConversionOutcome(False, error="неизвестный движок увеличения")
        if plan.source_kind is not MediaKind.IMAGE:
            return ConversionOutcome(False, error="нейросетевое увеличение — только для фото")
        if extension_of(plan.source) == "gif":
            # GIF переводит ffmpeg, иначе анимация пропала бы: движок берёт
            # только первый кадр.
            return ConversionOutcome(
                False,
                error="нейросетевое увеличение — только для фото: GIF переводит ffmpeg",
            )
        scale = plan.options.scale
        if scale.mode != "factor":
            return ConversionOutcome(
                False,
                error=f"{engine.short_name} увеличивает во сколько-то раз, а не по ширине",
            )
        factor = float(scale.factor)
        native = engine.native_scale_for(factor)
        binary = find_engine_binary(engine)
        if binary is None:
            return ConversionOutcome(False, error=engine_missing_message(engine))
        if not vulkan_available():
            return ConversionOutcome(False, error=vulkan_missing_message())

        try:
            image = load_image(plan)
        except Exception as exc:  # noqa: BLE001 - ошибка не должна ронять поток
            return ConversionOutcome(False, error=str(exc) or exc.__class__.__name__)
        if image is None:
            return ConversionOutcome(False, error="не удалось прочитать картинку")

        with tempfile.TemporaryDirectory(prefix="snipnest-upscale-") as tmp:
            source_png = Path(tmp) / "source.png"
            result_png = Path(tmp) / "result.png"
            prepared, alpha = prepare_engine_input(image, source_png)
            if not prepared:
                return ConversionOutcome(False, error="не удалось подготовить картинку")

            args = build_engine_command(
                engine,
                binary,
                source_png,
                result_png,
                native,
                self._engine_threads,
            )

            def handle(text: str) -> None:
                """Разобрать строку вывода движка: процент выполнения."""
                percent = parse_engine_progress(text)
                if percent is not None:
                    self._emit(
                        ConversionEvent(ConversionEventKind.PROGRESS, job_id, percent=percent),
                    )

            # Движок не всегда печатает проценты (waifu2x молчит) — сразу
            # говорим, что идёт, чтобы строка не выглядела пустой.
            self._emit(ConversionEvent(ConversionEventKind.PROGRESS, job_id))

            returncode, errors, failure = self._run_process(
                job_id,
                args,
                ENGINE_ERROR_MARKERS,
                handle,
            )
            if failure:
                return ConversionOutcome(False, error=failure)
            if self.cancelled:
                self._emit(ConversionEvent(ConversionEventKind.CANCELLED, job_id))
                return ConversionOutcome(False, cancelled=True, error="остановлено")
            if returncode != 0:
                message = "\n".join(errors[-3:]) or f"движок завершился с кодом {returncode}"
                self._emit(ConversionEvent(ConversionEventKind.FAILED, job_id, text=message))
                return ConversionOutcome(False, error=message)
            if errors:
                # Движок выходит с кодом 0 даже при неудаче: об ошибке говорит
                # только его вывод.
                message = "\n".join(errors[-3:])
                self._emit(ConversionEvent(ConversionEventKind.FAILED, job_id, text=message))
                return ConversionOutcome(False, error=message)

            result = read_engine_result(result_png, alpha, scaled_dimensions(plan))
            if result is None:
                return ConversionOutcome(False, error="движок не вернул картинку")
            output = write_image(plan, result)
            if output is None:
                return ConversionOutcome(False, error="не удалось записать результат")
        self._emit(ConversionEvent(ConversionEventKind.DONE, job_id, output=str(output)))
        return ConversionOutcome(True, output=str(output))

    def _run_ffmpeg(self, job_id: str, plan: ConversionPlan) -> ConversionOutcome:
        """Перевести звук или видео средствами ffmpeg."""
        args = build_ffmpeg_args(plan, self._ffmpeg_path or "ffmpeg")
        duration = plan.duration

        def handle(text: str) -> None:
            """Разобрать строку вывода ffmpeg: длительность и прогресс."""
            nonlocal duration
            if duration <= 0:
                # Длительность узнаём из вывода ffmpeg: без неё проценты
                # прогресса считать не от чего.
                found = parse_duration_line(text)
                if found is not None:
                    duration = found
            seconds = parse_progress_line(text)
            if seconds is not None:
                self._emit_progress(job_id, seconds, duration)

        returncode, errors, failure = self._run_process(job_id, args, _ERROR_MARKERS, handle)
        if failure:
            return ConversionOutcome(False, error=failure)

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

    def _run_process(
        self,
        job_id: str,
        args: list[str],
        error_markers: tuple[str, ...],
        on_line: Callable[[str], None] | None = None,
    ) -> tuple[int, list[str], str]:
        """Запустить внешний процесс, прочитать его вывод и дождаться итога.

        Вернуть код возврата, строки-ошибки и текст ошибки запуска (пустой
        строкой — процесс запустился). Процесс запоминается, чтобы его можно
        было остановить.
        """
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
            return -1, [], str(exc) or exc.__class__.__name__

        with self._lock:
            self._process = process

        errors: list[str] = []
        if process.stderr is not None:
            for line in process.stderr:
                text = line.strip()
                if not text:
                    continue
                self._emit(ConversionEvent(ConversionEventKind.LOG, job_id, text=text))
                if any(marker in text.lower() for marker in error_markers):
                    errors.append(text)
                if on_line is not None:
                    on_line(text)
        returncode = process.wait()
        with self._lock:
            self._process = None
        return returncode, errors, ""

    def _emit_progress(self, job_id: str, seconds: float, duration: float) -> None:
        """Отдать прогресс: процент от известной длительности."""
        percent: float | None = None
        if duration > 0:
            percent = max(0.0, min(100.0, seconds / duration * 100))
        self._emit(ConversionEvent(ConversionEventKind.PROGRESS, job_id, percent=percent))

    def _emit(self, event: ConversionEvent) -> None:
        if self._on_event is not None:
            self._on_event(event)
