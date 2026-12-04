"""Волна 1 — чистая логика: строка прогресса и разбор поля на список ссылок.

Требования, которые закрывают эти проверки:

* R3 — требования: в строке загрузки рядом со счётчиком виден процент,
  который отдал исполнитель; текст поля делится на список ссылок по пробелу
  и переводу строки;
* R4 — правила: счётчик «скачано X из Y» сохраняется дословно, процент
  дописывается рядом, а не вместо него.
"""

from __future__ import annotations

from snipnest.ui.link_edit import split_links
from snipnest.ui.models import JobRow


def test_процент_показан_рядом_со_счётчиком() -> None:
    """R3: процент исполнителя виден в строке, счётчик не исчез."""
    row = JobRow(job_id="job-1", url="https://youtu.be/x", destination="/tmp")
    row.percent = 45.0

    assert row.progress_label == "скачано 0 из 0"
    assert row.progress_cell_label == "скачано 0 из 0 · 45%"


def test_без_процента_в_строке_только_счётчик() -> None:
    """R4: процент не известен — строка показывает только счётчик."""
    row = JobRow(job_id="job-1", url="https://pin.it/a", destination="/tmp")
    row.downloaded = 2
    row.total = 5

    assert row.progress_cell_label == "скачано 2 из 5"


def test_ссылки_делятся_по_пробелу_и_переводу_строки() -> None:
    """R3: из текста с несколькими ссылками получается список."""
    links = split_links("https://pin.it/a https://pin.it/b\nhttps://pin.it/c")

    assert links == ["https://pin.it/a", "https://pin.it/b", "https://pin.it/c"]


def test_пустой_текст_не_даёт_ссылок() -> None:
    """R3: пустое поле — пустой список."""
    assert split_links("   \n  ") == []
