"""Нейросетевое увеличение: движки ncnn как внешний процесс.

Движок — обычная внешняя программа: её можно остановить и видно, как она
работает. Модели работают по цвету, поэтому прозрачность приложение считает
сама и склеивает обратно.

Движок выходит с кодом 0 даже тогда, когда модель не загрузилась, поэтому
ошибку ловит текст его вывода, а не код возврата.
"""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path

from ..components.catalog import component_by_id
from ..components.finder import find_component_by_id

__all__ = [
    "ENGINES",
    "PLAIN_ENGINE",
    "UpscaleEngine",
    "build_engine_command",
    "engine_by_id",
    "engine_missing_message",
    "find_engine_binary",
    "parse_engine_progress",
]

#: Обычное увеличение: интерполяция средствами Qt, без нейросети.
PLAIN_ENGINE = "plain"

#: Строки, по которым видно, что движок не справился.
#:
#: Отдельная библиотека Vulkan о своей неудаче тоже пишет в stderr
#: («failed to open device»), поэтому маркеры выбраны по словам, которые
#: встречаются только при ошибке с моделью.
ENGINE_ERROR_MARKERS = ("fopen ", "find_blob_index_by_name", "load_model", "no such file")

_PROGRESS_RE = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*%\s*$")


@dataclasses.dataclass(frozen=True)
class UpscaleEngine:
    """Движок увеличения: чем запускается, какую модель берёт и что умеет.

    ``model_args`` — значение ключа ``-n`` для каждого масштаба: у SPAN это
    имя модели (для ×2 своя модель, для ×4 своя), у waifu2x — уровень шума.
    """

    id: str
    short_name: str
    title: str
    component_id: str
    binary: str
    model_dir: str
    model_args: tuple[tuple[int, str], ...]

    @property
    def scales(self) -> tuple[int, ...]:
        """Масштабы, которые движок умеет."""
        return tuple(scale for scale, _ in self.model_args)

    def model_for(self, scale: int) -> str:
        """Значение ключа ``-n`` для масштаба."""
        for value, name in self.model_args:
            if value == scale:
                return name
        raise KeyError(f"{self.id}: нет модели для масштаба {scale}")

    def native_scale_for(self, factor: float) -> int:
        """Свой масштаб движка, не меньше запрошенного.

        Движок увеличивает на целое число — два или четыре. Владелец может
        попросить в 1,25 раза: берём ближайший свой масштаб и уменьшаем
        результат до нужного размера.
        """
        for scale in self.scales:
            if scale >= factor:
                return scale
        return self.scales[-1]


ENGINES: dict[str, UpscaleEngine] = {
    "span": UpscaleEngine(
        id="span",
        short_name="SPAN",
        title="Нейросетевое: SPAN — восстанавливает мелкие детали",
        component_id="span-ncnn-vulkan",
        binary="span-ncnn-vulkan",
        model_dir="models",
        model_args=((2, "spanx2_ch48"), (4, "spanx4_ch48")),
    ),
    "waifu2x": UpscaleEngine(
        id="waifu2x",
        short_name="waifu2x",
        title="Нейросетевое: waifu2x — то же, но лучше для аниме и рисунков",
        component_id="waifu2x-ncnn-vulkan",
        binary="waifu2x-ncnn-vulkan",
        model_dir="models-upconv_7_photo",
        model_args=((2, "0"), (4, "0")),
    ),
}


def engine_by_id(engine_id: str) -> UpscaleEngine | None:
    """Движок по идентификатору или None, если такого нет."""
    return ENGINES.get(engine_id)


def find_engine_binary(engine: UpscaleEngine) -> str | None:
    """Путь к установленному движку или None, если он не установлен."""
    if component_by_id(engine.component_id) is None:
        return None
    location = find_component_by_id(engine.component_id)
    if location is None:
        return None
    return str(location.path)


def engine_missing_message(engine: UpscaleEngine) -> str:
    """Что сказать человеку, если движок не установлен."""
    return (
        f"{engine.short_name} не установлен: установите компонент через меню «Файл» → «Компоненты»"
    )


def build_engine_command(
    engine: UpscaleEngine,
    binary: str,
    source: Path,
    target: Path,
    scale: int,
    threads: int = 1,
) -> list[str]:
    """Команда запуска движка.

    Каталог моделей задаётся явно: по умолчанию движок ищет его рядом с
    собой, а мы хотим, чтобы путь не зависел от того, откуда запустили.
    """
    model_dir = Path(binary).parent / engine.model_dir
    return [
        binary,
        "-i",
        str(source),
        "-o",
        str(target),
        "-s",
        str(scale),
        "-m",
        str(model_dir),
        "-n",
        engine.model_for(scale),
        "-j",
        f"1:{max(1, threads)}:1",
        "-f",
        "png",
    ]


def parse_engine_progress(line: str) -> float | None:
    """Процент выполнения из строки вывода движка.

    ``None``, если в строке нет процентов: так выглядит любая другая строка
    вывода, и waifu2x не печатает процентов вовсе.
    """
    match = _PROGRESS_RE.match(line)
    if match is None:
        return None
    return float(match.group(1).replace(",", "."))
