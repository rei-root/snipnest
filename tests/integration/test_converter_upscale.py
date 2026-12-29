"""Нейросетевое увеличение целиком: движок отдельным процессом.

Движок here — поддельный: он ведёт себя как настоящий ncnn-движок (увеличивает
картинку, печатает проценты, а при ошибке выходит с кодом 0), но не требует
видеокарты. Так проверяется всё, кроме качества картинки — его оценивает
человек.

Требования, которые закрывают эти проверки:

* R3 — требования: фото увеличивается движком, прозрачность сохраняется,
  выбор запоминается;
* R4 — правила: честный отказ вместо молчаливой замены, ошибка движка
  показывается, нейросеть не берёт ни видео, ни произвольный масштаб;
* R5 — нефункциональные: отмена действительно останавливает процесс.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter

import snipnest.convert.runner as runner_module
from snipnest.convert.plan import ConversionOptions, ConversionPlan, ScaleSpec
from snipnest.convert.runner import ConversionEvent, ConversionEventKind, ConversionRunner
from snipnest.convert.targets import MediaKind, target_by_id


def _photo(tmp_path: Path, size: int = 40, transparent: bool = False) -> Path:
    """Картинка: однотонная, а по углу прозрачная — если сказано."""
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(QColor(30, 60, 90))
    painter = QPainter(image)
    painter.setBrush(QColor(200, 40, 40))
    painter.drawRect(QRect(2, 2, size // 2, size // 2))
    if transparent:
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        painter.fillRect(QRect(0, 0, 6, 6), Qt.GlobalColor.transparent)
    painter.end()
    path = tmp_path / "photo.png"
    assert image.save(str(path))
    return path


def _plan(source: Path, output: Path, **scale: object) -> ConversionPlan:
    """План конвертации картинки."""
    target = target_by_id("png")
    assert target is not None
    return ConversionPlan(
        source=source,
        source_kind=MediaKind.IMAGE,
        target=target,
        options=ConversionOptions(scale=ScaleSpec(**scale)),  # type: ignore[arg-type]
        output=output,
        width=40,
        height=40,
    )


@pytest.fixture
def engine(
    fake_upscale_engine: Callable[[str], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> Path:
    """Поддельный движок, подставленный вместо установленного компонента."""
    path = fake_upscale_engine()
    monkeypatch.setattr(runner_module, "find_engine_binary", lambda engine: str(path))
    return path


def test_движок_увеличивает_фото(tmp_path: Path, engine: Path) -> None:
    """R3: фото увеличено движком и записано в целевой формат."""
    source = _photo(tmp_path)
    output = tmp_path / "out.png"

    outcome = ConversionRunner().run(
        "job-1", _plan(source, output, mode="factor", factor=4.0, engine="span")
    )

    assert outcome.ok, outcome.error
    result = QImage(str(output))
    assert result.width() == 160
    assert result.height() == 160


def test_прогресс_движка_доходит_до_интерфейса(tmp_path: Path, engine: Path) -> None:
    """R5: проценты из вывода движка становятся прогрессом.

    Первым идёт событие без процентов — «идёт»: движок не всегда печатает
    проценты, и строка не должна выглядеть пустой.
    """
    source = _photo(tmp_path)
    events: list[ConversionEvent] = []

    ConversionRunner(None, events.append).run(
        "job-1",
        _plan(source, tmp_path / "out.png", mode="factor", factor=2.0, engine="span"),
    )

    percents = [event.percent for event in events if event.kind is ConversionEventKind.PROGRESS]
    assert percents == [None, 50.0]


def test_прозрачность_сохраняется(tmp_path: Path, engine: Path) -> None:
    """R3: модель работает по цвету — прозрачность приложение возвращает сама."""
    source = _photo(tmp_path, transparent=True)
    output = tmp_path / "out.png"

    outcome = ConversionRunner().run(
        "job-1",
        _plan(source, output, mode="factor", factor=2.0, engine="span"),
    )

    assert outcome.ok, outcome.error
    result = QImage(str(output))
    assert result.hasAlphaChannel()
    assert result.pixelColor(0, 0).alpha() == 0
    assert result.pixelColor(result.width() - 1, result.height() - 1).alpha() == 255


def test_ошибка_движка_показывается_честно(
    tmp_path: Path,
    fake_upscale_engine: Callable[[str], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R4: движок выходит с кодом 0 даже при неудаче — ошибку ловит его вывод."""
    path = fake_upscale_engine("fail")
    monkeypatch.setattr(runner_module, "find_engine_binary", lambda engine: str(path))
    source = _photo(tmp_path)

    outcome = ConversionRunner().run(
        "job-1",
        _plan(source, tmp_path / "out.png", mode="factor", factor=2.0, engine="span"),
    )

    assert not outcome.ok
    assert "fopen" in outcome.error


def test_отмена_останавливает_движок(
    tmp_path: Path,
    fake_upscale_engine: Callable[[str], Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R5: отмена убивает процесс, а не оставляет его висеть."""
    path = fake_upscale_engine("hang")
    monkeypatch.setattr(runner_module, "find_engine_binary", lambda engine: str(path))
    source = _photo(tmp_path)
    runner = ConversionRunner()
    finished = threading.Event()

    def convert() -> None:
        runner.run(
            "job-1", _plan(source, tmp_path / "out.png", mode="factor", factor=2.0, engine="span")
        )
        finished.set()

    worker = threading.Thread(target=convert)
    worker.start()
    assert finished.wait(timeout=30) is False, "движок должен был бы работать долго"

    assert runner.cancel() is True
    assert finished.wait(timeout=30) is True
    worker.join(timeout=10)


def test_без_движка_приложение_говорит_что_ставить(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R4: движок не установлен — честный отказ, а не обычное увеличение."""
    monkeypatch.setattr(runner_module, "find_engine_binary", lambda engine: None)
    source = _photo(tmp_path)

    outcome = ConversionRunner().run(
        "job-1",
        _plan(source, tmp_path / "out.png", mode="factor", factor=2.0, engine="span"),
    )

    assert not outcome.ok
    assert "не установлен" in outcome.error
    assert "Компоненты" in outcome.error
    assert not (tmp_path / "out.png").exists()


def test_без_vulkan_приложение_говорит_что_нужен_vulkan(
    tmp_path: Path,
    engine: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R4: без Vulkan движок не поедет — и сказать об этом надо прямо."""
    monkeypatch.setattr(runner_module, "vulkan_available", lambda: False)
    source = _photo(tmp_path)

    outcome = ConversionRunner().run(
        "job-1",
        _plan(source, tmp_path / "out.png", mode="factor", factor=2.0, engine="span"),
    )

    assert not outcome.ok
    assert "Vulkan" in outcome.error
    assert not (tmp_path / "out.png").exists()


def test_нейросеть_не_берёт_произвольный_масштаб(
    tmp_path: Path,
    engine: Path,
) -> None:
    """R4: нейросеть увеличивает во сколько-то раз, а не по ширине."""
    source = _photo(tmp_path)

    outcome = ConversionRunner().run(
        "job-1",
        _plan(source, tmp_path / "out.png", mode="width", width=100, engine="span"),
    )

    assert not outcome.ok
    assert "ширин" in outcome.error


def test_нейросеть_берёт_дробный_множитель(tmp_path: Path, engine: Path) -> None:
    """R3: ×1,5 — движок увеличивает вдвое, а лишнее уменьшается."""
    source = _photo(tmp_path, size=40)
    output = tmp_path / "out.png"

    outcome = ConversionRunner().run(
        "job-1",
        _plan(source, output, mode="factor", factor=1.5, engine="span"),
    )

    assert outcome.ok, outcome.error
    result = QImage(str(output))
    assert result.width() == 60
    assert result.height() == 60


def test_нейросеть_не_берёт_видео(tmp_path: Path, engine: Path) -> None:
    """R4: нейросетевое увеличение — только с фото."""
    target = target_by_id("mp4")
    assert target is not None
    plan = ConversionPlan(
        source=tmp_path / "clip.mp4",
        source_kind=MediaKind.VIDEO,
        target=target,
        options=ConversionOptions(scale=ScaleSpec(mode="factor", factor=2.0, engine="span")),
        output=tmp_path / "clip_out.mp4",
        width=1920,
        height=1080,
    )

    outcome = ConversionRunner().run("job-1", plan)

    assert not outcome.ok
    assert "фото" in outcome.error


def test_нейросеть_не_берёт_анимированный_gif(tmp_path: Path, engine: Path) -> None:
    """R4: GIF переводит ffmpeg, иначе анимация пропала бы."""
    target = target_by_id("webp")
    assert target is not None
    plan = ConversionPlan(
        source=tmp_path / "anim.gif",
        source_kind=MediaKind.IMAGE,
        target=target,
        options=ConversionOptions(scale=ScaleSpec(mode="factor", factor=2.0, engine="span")),
        output=tmp_path / "anim_out.webp",
        width=320,
        height=240,
    )

    outcome = ConversionRunner().run("job-1", plan)

    assert not outcome.ok
    assert "GIF" in outcome.error
