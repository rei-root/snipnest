"""Сборочные заготовки: переносимый Python и сборщик AppImage закреплены.

Требования, которые закрывают эти проверки:

* R3 — требования: сборочные заготовки проверены, нужные версии существуют;
* R4 — бизнес-правила: версии закреплены в packaging/common.sh, оттуда же
  собирается адрес загрузки;
* R5 — нефункциональные требования: проверка офлайн, сеть не нужна.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "packaging" / "common.sh"


def _pinned() -> dict[str, str]:
    """Закреплённые в common.sh версии и адреса заготовок."""
    completed = subprocess.run(
        [
            "bash",
            "-c",
            f'source "{COMMON}"; '
            'printf "%s\\n" "$PYTHON_VERSION" "$PYTHON_BUILD" "$PYTHON_URL" "$APPIMAGETOOL_URL"',
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    lines = completed.stdout.strip().splitlines()
    assert len(lines) == 4, completed.stdout
    keys = ("version", "build", "url", "appimagetool")
    return dict(zip(keys, lines, strict=True))


def test_переносимый_python_закреплён() -> None:
    """R3, R4: версия и сборка закреплены, адрес собран из них."""
    pinned = _pinned()

    assert pinned["version"], "не закреплена версия переносимого Python"
    assert pinned["build"], "не закреплена сборка переносимого Python"
    assert pinned["version"] in pinned["url"]
    assert pinned["build"] in pinned["url"]


def test_сборщик_appimage_закреплён() -> None:
    """R3: сборщик образа берётся из официального релиза AppImageKit."""
    pinned = _pinned()

    assert pinned["appimagetool"].startswith(
        "https://github.com/AppImage/AppImageKit/releases/download/"
    )
