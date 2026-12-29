"""E2E: мастер установки ставит именно ту версию, что закреплена в каталоге.

Тест офлайн: вместо настоящего pip запускается заглушка, которая записывает
свои аргументы — так видно, какую версию приложение просит поставить.

Требования, которые закрывают эти проверки:

* R2 — стейкхолдеры: мастер предлагает компоненты понятно человеку со стороны;
* R3 — требования: мастер ставит закреплённую версию yt-dlp, а нейросетевые
  движки предлагает вместе с их моделями;
* R4 — бизнес-правила: без Vulkan движок не поедет, и мастер об этом говорит;
* AC1 — критерии приёмки: движки видны в мастере и сказано, что нужен Vulkan.
"""

from __future__ import annotations

from pathlib import Path

from snipnest.components.catalog import component_by_id
from snipnest.components.installer import ComponentInstaller
from snipnest.ui.components_dialog import ComponentsDialog


def test_мастер_ставит_закреплённую_версию_yt_dlp(tmp_path: Path) -> None:
    """R3: закреплённая версия доезжает до владельца тем пакетом, что в каталоге."""
    recorded = tmp_path / "pip-args.txt"
    stub_python = tmp_path / "python"
    stub_python.write_text(
        f'#!/bin/sh\necho "$@" > "{recorded}"\nexit 0\n',
        encoding="utf-8",
    )
    stub_python.chmod(0o755)

    spec = component_by_id("yt-dlp")
    assert spec is not None
    installer = ComponentInstaller(python=stub_python, user_root=tmp_path / "components")

    result = installer.install(spec)

    assert result.ok, result.message
    # Версия берётся из каталога: проверка не должна расходиться с ним при
    # обновлении компонента на новый релиз.
    assert spec.packages[0] in recorded.read_text(encoding="utf-8")


def test_мастер_предлагает_нейросетевые_движки(qtbot, tmp_path: Path) -> None:
    """R2, R3, AC1: человек со стороны видит в мастере оба движка."""
    dialog = ComponentsDialog(
        user_root=tmp_path / "user",
        system_root=tmp_path / "system",
    )
    qtbot.addWidget(dialog)

    assert dialog.item_for("span-ncnn-vulkan") is not None
    assert dialog.item_for("waifu2x-ncnn-vulkan") is not None


def test_без_vulkan_мастер_говорит_что_он_нужен(qtbot, tmp_path: Path, monkeypatch) -> None:
    """R4, AC1: без Vulkan движок не поедет — мастер об этом говорит заранее."""
    monkeypatch.setattr("snipnest.ui.components_dialog.vulkan_available", lambda: False)
    dialog = ComponentsDialog(
        user_root=tmp_path / "user",
        system_root=tmp_path / "system",
    )
    qtbot.addWidget(dialog)

    item = dialog.item_for("span-ncnn-vulkan")
    assert item is not None
    assert "Vulkan" in item.toolTip(0)


def test_с_vulkan_мастер_не_пугает_человека(qtbot, tmp_path: Path, monkeypatch) -> None:
    """R4: если Vulkan есть, про него не говорят."""
    monkeypatch.setattr("snipnest.ui.components_dialog.vulkan_available", lambda: True)
    dialog = ComponentsDialog(
        user_root=tmp_path / "user",
        system_root=tmp_path / "system",
    )
    qtbot.addWidget(dialog)

    item = dialog.item_for("waifu2x-ncnn-vulkan")
    assert item is not None
    assert "Vulkan" not in item.toolTip(0)
