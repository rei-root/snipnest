"""Прогресс конвертации: строка ffmpeg превращается в секунды.

Требования, которые закрывают эти проверки:

* R3 — требования: во время конвертации виден прогресс;
* R5 — нефункциональные: работа идёт в отдельном потоке, окно не зависает.
"""

from __future__ import annotations

from snipnest.convert.runner import (
    overall_percent,
    parse_duration_line,
    parse_progress_line,
    progress_label,
)

PROGRESS_LINE = (
    "frame=  240 fps=25 q=28.0 size=     256kB time=00:00:09.60 bitrate= 218.0kbits/s speed=1.0x"
)


def test_из_строки_прогресса_читается_время() -> None:
    """R3: из строки ffmpeg видно, сколько секунд обработано."""
    assert parse_progress_line(PROGRESS_LINE) == 9.6


def test_час_считается_отдельно() -> None:
    """R3: длинное видео считается верно и за час."""
    assert parse_progress_line("time=01:02:03.50 bitrate=1kbits/s") == 3723.5


def test_строка_без_времени_не_прогресс() -> None:
    """R3: обычная строка вывода прогрессом не считается."""
    assert parse_progress_line("Stream #0:0: Video: h264, yuv420p, 1920x1080") is None
    assert parse_progress_line("") is None


def test_длительность_читается_из_строки_ffmpeg() -> None:
    """R3: без ffprobe длительность узнаётся из вывода самого ffmpeg."""
    line = "  Duration: 00:01:30.50, start: 0.000000, bitrate: 1000 kb/s"

    assert parse_duration_line(line) == 90.5
    assert parse_duration_line("Stream mapping: Video: h264") is None


def test_общий_процент_считается_по_пачке() -> None:
    """R3: полоса внизу показывает средний процент по всем файлам пачки."""
    assert overall_percent([0.0, 50.0, 100.0]) == 50
    assert overall_percent([100.0, 100.0]) == 100


def test_общий_процент_пустой_пачки_нулевой() -> None:
    """R3: пока нечего конвертировать, полоса пуста."""
    assert overall_percent([]) == 0


def test_в_строке_пишется_процент() -> None:
    """R3: в строке списка видно, сколько процентов обработано."""
    assert progress_label(42.4) == "идёт 42%"
    assert progress_label(0.0) == "идёт 0%"
    assert progress_label(100.0) == "идёт 100%"
