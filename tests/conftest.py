"""Общие приспособления тестов.

Установщик проверяется как чёрный ящик, поэтому системные команды в тестах —
подставные: они пишут свои аргументы в лог и выполняют то, что им велено.
Так тест видит ровно то, что установщик отдал системе.

То же и с движком нейросетевого увеличения: настоящий движок требует
видеокарты, а поддельный ведёт себя как он — увеличивает картинку, печатает
проценты, а при ошибке выходит с кодом 0, как настоящий.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

#: Поддельный движок: увеличивает картинку и печатает проценты, как SPAN.
FAKE_UPSCALE_ENGINE = """#!{python}
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage

args = dict(zip(sys.argv[1::2], sys.argv[2::2]))
app = QGuiApplication([])
image = QImage(args["-i"])
scale = int(args["-s"])
if "{behaviour}" == "fail":
    # Настоящий движок при неудаче печатает об ошибке и выходит с кодом 0.
    print("fopen " + args["-m"] + "/model.param failed", file=sys.stderr)
    image.save(args["-o"])
    sys.exit(0)
if "{behaviour}" == "hang":
    import time

    time.sleep(120)
image = image.scaled(
    image.width() * scale,
    image.height() * scale,
    Qt.AspectRatioMode.IgnoreAspectRatio,
    Qt.TransformationMode.SmoothTransformation,
)
image.save(args["-o"])
print("50.00%", file=sys.stderr)
"""


def _write_script(path: Path, body: str) -> None:
    """Написать исполняемый скрипт подставной команды."""
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)


@dataclass
class FakeCommands:
    """Подставные системные команды и лог их вызовов."""

    bin_dir: Path
    log: Path

    def env(self) -> dict[str, str]:
        """Окружение для запуска установщика: PATH с подставными командами."""
        env = dict(os.environ)
        env["PATH"] = f"{self.bin_dir}{os.pathsep}{env.get('PATH', '')}"
        return env

    def write(self, name: str, body: str) -> None:
        """Положить подставную команду: она пишет в тот же лог."""
        _write_script(self.bin_dir / name, body.format(log=self.log))

    def _blocks(self) -> list[tuple[str, list[str]]]:
        """Разобранный лог: список пар «команда, строки»."""
        if not self.log.exists():
            return []
        blocks: list[tuple[str, list[str]]] = []
        current: list[str] | None = None
        for line in self.log.read_text(encoding="utf-8").splitlines():
            if line.startswith("=== "):
                current = []
                blocks.append((line[4:], current))
                continue
            if current is not None:
                current.append(line)
        return blocks

    def arguments(self, command: str) -> list[str]:
        """Аргументы последнего вызова команды."""
        for name, lines in reversed(self._blocks()):
            if name == command:
                return [line for line in lines if not line.startswith("meta:")]
        return []


@pytest.fixture
def fake_commands(tmp_path: Path) -> FakeCommands:
    """Каталог подставных системных команд и лог их вызовов."""
    bin_dir = tmp_path / "fake-bin"
    bin_dir.mkdir()
    return FakeCommands(bin_dir=bin_dir, log=tmp_path / "commands.log")


@pytest.fixture
def fake_upscale_engine(tmp_path: Path) -> Callable[[str], Path]:
    """Поддельный движок увеличения: поведение выбирается при создании.

    ``work`` — увеличивает картинку и печатает проценты; ``fail`` — пишет
    об ошибке и выходит с кодом 0, как настоящий; ``hang`` — считает долго,
    чтобы отмену было видно.
    """

    def make(behaviour: str = "work") -> Path:
        path = tmp_path / f"fake-engine-{behaviour}"
        path.write_text(
            FAKE_UPSCALE_ENGINE.format(python=sys.executable, behaviour=behaviour),
            encoding="utf-8",
        )
        path.chmod(0o755)
        return path

    return make
