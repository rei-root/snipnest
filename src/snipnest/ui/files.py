"""Действия с файлами результата: открыть, показать в менеджере, скопировать путь.

Открытие идёт средствами системы: приложение знает, что умеет Qt, и не
придумывает своего файлового менеджера.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable, Sequence
from pathlib import Path

from PySide6.QtCore import QProcess, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication

__all__ = ["open_path", "reveal_in_file_manager", "copy_path", "FILE_MANAGERS"]

#: Файловые менеджеры, умеющие выделить нужный файл: команда и её ключ.
FILE_MANAGERS: tuple[tuple[str, str], ...] = (
    ("dolphin", "--select"),
    ("nautilus", "--select"),
    ("nemo", "--select"),
)


def open_path(path: str) -> bool:
    """Открыть файл или папку приложением по умолчанию."""
    return QDesktopServices.openUrl(QUrl.fromLocalFile(path))


def copy_path(path: str) -> None:
    """Скопировать путь в буфер обмена."""
    QGuiApplication.clipboard().setText(path)


def _start_detached(args: Sequence[str]) -> bool:
    """Запустить команду и не ждать её."""
    program = args[0]
    return bool(QProcess.startDetached(program, list(args[1:])))


def reveal_in_file_manager(
    path: str,
    *,
    start: Callable[[Sequence[str]], bool] | None = None,
) -> bool:
    """Показать файл в файловом менеджере.

    Если менеджера, умеющего выделить файл, нет — открывается папка с файлом:
    показать хоть что-то полезнее, чем ничего.
    """
    target = Path(path)
    launcher = start or _start_detached
    for command, flag in FILE_MANAGERS:
        binary = shutil.which(command)
        if binary is None:
            continue
        if launcher([binary, flag, str(target)]):
            return True
    return open_path(str(target.parent))
