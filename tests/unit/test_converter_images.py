"""Перевод картинок средствами Qt: размер, качество, метаданные.

Требования, которые закрывают эти проверки:

* R3 — требования: фото переводится в выбранный формат, размер и качество
  задаются, метаданные пишутся в файл, прозрачность готовится для движка
  и возвращается обратно;
* R4 — правила: оригинал не трогается, результат лежит рядом с ним.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtGui import QImage, qRgb, qRgba

from snipnest.convert.images import (
    apply_alpha,
    convert_image_file,
    convert_image_format,
    scale_alpha,
    split_transparency,
)
from snipnest.convert.plan import ConversionOptions, ConversionPlan, ScaleSpec
from snipnest.convert.targets import MediaKind, target_by_id


def _photo(tmp_path: Path, size: int = 400) -> Path:
    """Настоящая картинка с мелким рисунком.

    Рисунок нужен для проверки качества: однотонная картинка сжимается
    одинаково при любом качестве.
    """
    image = QImage(size, size, QImage.Format.Format_RGB32)
    for y in range(size):
        for x in range(size):
            value = (x * 7 + y * 13) % 256
            image.setPixel(x, y, qRgb(value, (value * 5) % 256, (value * 11) % 256))
    path = tmp_path / "photo.png"
    assert image.save(str(path))
    return path


def _plan(source: Path, target_id: str, **options: object) -> ConversionPlan:
    """План конвертации картинки."""
    target = target_by_id(target_id)
    assert target is not None
    return ConversionPlan(
        source=source,
        source_kind=MediaKind.IMAGE,
        target=target,
        options=ConversionOptions(**options),  # type: ignore[arg-type]
        output=source.with_name("converted." + target.extension),
        width=400,
        height=400,
    )


def test_фото_переводится_в_другой_формат(tmp_path: Path) -> None:
    """R3: фото переводится в выбранный формат, оригинал остаётся на месте."""
    source = _photo(tmp_path)

    result = convert_image_format(source, "webp")

    assert result is not None
    assert result.suffix == ".webp"
    assert source.exists()


def test_неизвестный_формат_не_переводится(tmp_path: Path) -> None:
    """R4: в формат, который приложению не известен, переводить нельзя."""
    source = _photo(tmp_path)

    assert convert_image_format(source, "xyz") is None


def test_тот_же_формат_остаётся_файлом(tmp_path: Path) -> None:
    """R4: файл уже в нужном формате — переписывать его незачем."""
    source = _photo(tmp_path)

    assert convert_image_format(source, "png") == source


def test_размер_картинки_меняется(tmp_path: Path) -> None:
    """R3: выбранный размер применяется к картинке."""
    source = _photo(tmp_path)
    plan = _plan(source, "webp", scale=ScaleSpec(mode="width", width=200))

    result = convert_image_file(plan)

    assert result is not None
    written = QImage(str(result))
    assert written.width() == 200
    assert written.height() == 200


def test_метаданные_пишутся_в_картинку(tmp_path: Path) -> None:
    """R3: описание, автор и дата попадают в готовый файл."""
    source = _photo(tmp_path)
    plan = _plan(
        source,
        "png",
        metadata={"description": "Описание фото", "author": "Автор", "date": "2026-12-04"},
    )

    result = convert_image_file(plan)

    assert result is not None
    written = QImage(str(result))
    assert written.text("Description") == "Описание фото"
    assert written.text("Author") == "Автор"
    assert written.text("CreationTime") == "2026-12-04"


def test_качество_влияет_на_вес(tmp_path: Path) -> None:
    """R3: качество сжатия задаётся числом и меняет вес файла."""
    source = _photo(tmp_path, size=300)
    plan = _plan(source, "jpeg")

    light = convert_image_file(
        dataclasses.replace(
            plan,
            output=tmp_path / "light.jpg",
            options=dataclasses.replace(plan.options, quality=95),
        ),
    )
    heavy = convert_image_file(
        dataclasses.replace(
            plan,
            output=tmp_path / "heavy.jpg",
            options=dataclasses.replace(plan.options, quality=10),
        ),
    )

    assert light is not None
    assert heavy is not None
    assert light.stat().st_size > heavy.stat().st_size


def test_прозрачность_отделяется_от_цвета() -> None:
    """R3: движок работает по цвету — прозрачность уходит отдельным каналом."""
    image = QImage(4, 4, QImage.Format.Format_ARGB32)
    image.fill(qRgba(10, 20, 30, 255))
    image.setPixel(0, 0, qRgba(10, 20, 30, 0))

    rgb, alpha = split_transparency(image)

    assert alpha is not None
    assert rgb.hasAlphaChannel() is False
    assert alpha.pixelColor(0, 0).alpha() == 0
    assert alpha.pixelColor(1, 1).alpha() == 255


def test_альфа_увеличивается_и_склеивается_обратно() -> None:
    """R3: прозрачность возвращается в результат в новом размере."""
    alpha = QImage(4, 4, QImage.Format.Format_Alpha8)
    alpha.fill(255)
    alpha.setPixel(0, 0, 0)
    rgb = QImage(8, 8, QImage.Format.Format_RGB32)
    rgb.fill(qRgb(10, 20, 30))

    scaled = scale_alpha(alpha, QSize(8, 8))
    result = apply_alpha(rgb, scaled)

    assert scaled.width() == 8
    assert result.width() == 8
    assert result.pixelColor(0, 0).alpha() == 0
    assert result.pixelColor(7, 7).alpha() == 255
