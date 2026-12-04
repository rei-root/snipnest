"""Прогресс конвертации: строка ffmpeg превращается в секунды.

Требования, которые закрывают эти проверки:

* R3 — требования: во время конвертации виден прогресс;
* R5 — нефункциональные: работа идёт в отдельном потоке, окно не зависает.
"""

from __future__ import annotations

from snipnest.convert.runner import parse_progress_line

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
