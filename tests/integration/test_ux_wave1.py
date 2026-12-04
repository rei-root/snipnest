"""Волна 1 — настоящая система: файл открывается тем, что стоит в системе.

Требования, которые закрывают эти проверки:

* R3 — требования: пункт «Показать в файловом менеджере» открывает файл
  файловым менеджером, а если такого менеджера нет — папкой с файлом;
* R4 — правила: конкретная программа не требуется, чтобы пункт жил.

Сеть не нужна: файлы не открываются, команда менеджера только собирается.
"""

from __future__ import annotations

from pathlib import Path

from snipnest.ui.files import reveal_in_file_manager


def test_менеджер_с_выделением_получает_путь_до_файла(monkeypatch, tmp_path: Path) -> None:
    """R3: файловому менеджеру уходит команда с ключом выделения."""
    started: list[list[str]] = []

    def fake_start(args) -> bool:  # noqa: ANN001 - подпись запуска команды
        started.append(list(args))
        return True

    monkeypatch.setattr(
        "snipnest.ui.files.shutil.which",
        lambda name: "/usr/bin/dolphin" if name == "dolphin" else None,
    )
    target = tmp_path / "pin_1.jpg"

    assert reveal_in_file_manager(str(target), start=fake_start) is True
    assert started == [["/usr/bin/dolphin", "--select", str(target)]]


def test_без_менеджера_открывается_папка_с_файлом(monkeypatch, tmp_path: Path) -> None:
    """R4: нет менеджера — открывается папка, где лежит файл."""
    opened: list[str] = []
    monkeypatch.setattr("snipnest.ui.files.shutil.which", lambda name: None)
    monkeypatch.setattr(
        "snipnest.ui.files.open_path",
        lambda path: bool(opened.append(path)) or True,
    )
    target = tmp_path / "pin_1.jpg"

    assert reveal_in_file_manager(str(target)) is True
    assert opened == [str(target.parent)]
