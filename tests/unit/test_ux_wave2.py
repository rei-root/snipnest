"""Волна 2 — чистая логика: сводка прогресса, превью ссылки, состояние окна.

Требования, которые закрывают эти проверки:

* R3 — требования: общий прогресс считает завершённые загрузки и средний
  процент; превью ссылки различает картинку, альбом и видео; ошибка про
  проверку бота распознаётся; состояние окна сохраняется и читается;
* R4 — правила: модель предметной области не тронута, состояние окна живёт
  в том же файле настроек.
"""

from __future__ import annotations

from pathlib import Path

from snipnest.jobs import JobState
from snipnest.settings import FileSecretStore, Settings, parse_splitter_sizes
from snipnest.sources import SourceRegistry
from snipnest.ui.link_preview import LINK_PREVIEW_UNKNOWN, describe_link
from snipnest.ui.models import JobRow, is_bot_check_error
from snipnest.ui.progress import summarize_progress


def test_сводка_считает_завершённые_и_средний_процент() -> None:
    """R3: сводка по загрузкам — сколько завершено и средний процент."""
    rows = [_row("job-1", JobState.RUNNING, 30), _row("job-2", JobState.DONE, 100)]

    summary = summarize_progress(rows)

    assert summary.total == 2
    assert summary.done == 1
    assert summary.average == 65
    assert summary.label == "1 из 2 завершено, средний процент 65%"


def test_сводка_пустого_списка_нулевая() -> None:
    """R3: без загрузок сводка нулевая."""
    summary = summarize_progress([])

    assert summary.total == 0
    assert summary.done == 0
    assert summary.average == 0


def test_завершённая_строка_даёт_сто_процентов() -> None:
    """R3: завершённая загрузка в сводке считается за сто процентов."""
    row = JobRow(job_id="job-1", url="https://pin.it/a", destination="/tmp")
    row.state = JobState.DONE
    row.percent = 10.0

    assert summarize_progress([row]).average == 100


def test_ошибка_про_бота_распознаётся() -> None:
    """R3: ошибка YouTube про проверку бота узнаётся по тексту."""
    assert is_bot_check_error("ERROR: Sign in to confirm you're not a bot") is True
    assert is_bot_check_error("Подтвердите, что вы не робот") is True


def test_ошибка_не_про_бота_не_распознаётся() -> None:
    """R3: прочая ошибка про бота не считается."""
    assert is_bot_check_error("ERROR: unable to download webpage") is False


def test_подпись_строки_с_ошибкой_содержит_её_текст() -> None:
    """R3: в строке виден текст ошибки."""
    row = JobRow(job_id="job-1", url="https://youtu.be/x", destination="/tmp")
    row.state = JobState.FAILED
    row.error_text = "Sign in to confirm you're not a bot"

    assert row.state_cell_label == "ошибка: Sign in to confirm you're not a bot"


def test_превью_различает_альбом_картинку_и_видео() -> None:
    """R3: вид ссылки известен без сети."""
    registry = SourceRegistry()

    album = describe_link("https://www.pinterest.com/user/board/", registry)
    pin = describe_link("https://www.pinterest.com/pin/123456/", registry)
    video = describe_link("https://youtu.be/dQw4w9WgXcQ", registry)

    assert "альбом" in album
    assert "папка с названием доски" in album
    assert "картинка" in pin
    assert "видео" in video


def test_превью_нераспознанной_ссылки_внятное() -> None:
    """R3: мусор вместо ссылки — внятное сообщение."""
    assert describe_link("https://example.com/not-pinterest", SourceRegistry()) == (
        LINK_PREVIEW_UNKNOWN
    )


def test_пропорции_сплиттера_читаются_из_строки() -> None:
    """R4: пропорции панелей переживают перезапуск."""
    assert parse_splitter_sizes("700,200") == [700, 200]
    assert parse_splitter_sizes("") == []
    assert parse_splitter_sizes("мусор,300") == [300]


def test_состояние_окна_сохраняется_и_читается(tmp_path: Path) -> None:
    """R4: размер, положение, пропорции и лог живут в настройках."""
    config = tmp_path / "settings.json"
    settings = Settings(config_path=config, secret_store=FileSecretStore(tmp_path / "secret"))
    settings.window_width = 800
    settings.window_height = 600
    settings.window_x = 120
    settings.window_y = 80
    settings.splitter_sizes = "700,200"
    settings.log_expanded = False
    settings.save()

    restored = Settings(config_path=config, secret_store=FileSecretStore(tmp_path / "secret"))

    assert restored.window_width == 800
    assert restored.window_height == 600
    assert restored.window_x == 120
    assert restored.window_y == 80
    assert restored.splitter_sizes == "700,200"
    assert restored.log_expanded is False


def _row(job_id: str, state: JobState, percent: int) -> JobRow:
    """Строка списка загрузок с заданным состоянием и процентом."""
    row = JobRow(job_id=job_id, url="https://pin.it/a", destination="/tmp")
    row.state = state
    row.percent = float(percent)
    return row
