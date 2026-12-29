"""Версии компонентов: что именно закреплено в каталоге.

Требования, которые закрывают эти проверки:

* R3 — требования: мастер компонентов обновлён на актуальные релизы;
* R4 — бизнес-правила: версии берутся из существующих релизов PyPI и GitHub,
  а контрольные суммы посчитаны по скачанному файлу;
* AC1 — критерии приёмки: пять компонентов стоят на актуальных релизах.

Суммы сверены с файлами релизов: deno — по архиву v2.9.10, ffmpeg — по сборке
BtbN от 2026-12-24. Проверка n challenge живёт в tests/unit/test_components_catalog.py.
"""

from __future__ import annotations

import re

from snipnest.components.catalog import COMPONENTS, component_by_id

#: Закреплённые версии пакетов: они стоят на актуальных релизах PyPI.
#: Компоненты обновлены в задаче 026; SPAN и waifu2x добавлены в задаче 027 (релиз 0.2.7).
PIP_PACKAGES = {
    "gallery-dl": "gallery-dl==1.32.23",
    "yt-dlp": "yt-dlp==2026.12.12",
    "yt-dlp-ejs": "yt-dlp-ejs==0.9.0",
}

#: Бинарные компоненты: адрес релиза и контрольная сумма скачанного файла.
ARCHIVE_RELEASES = {
    "deno": (
        "https://github.com/denoland/deno/releases/download/v2.9.10/"
        "deno-x86_64-unknown-linux-gnu.zip",
        "8ce63c0f2940d01c56d01c24669876398f2308ace98791f0648e882e09cb2b63",
    ),
    "ffmpeg": (
        "https://github.com/BtbN/FFmpeg-Builds/releases/download/"
        "autobuild-2026-12-24-14-01/ffmpeg-N-130659-g2e805fa820-linux64-gpl.tar.xz",
        "dbd32e923aa6ff0b811efe31cf69afbf70b17ab41cf2586a4a422059a24b566d",
    ),
}

#: Контрольная сумма — это sha256: 64 шестнадцатеричных знака.
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def test_закреплены_актуальные_версии_пакетов() -> None:
    """R3, AC1: пакеты стоят на актуальных релизах PyPI."""
    for component_id, package in PIP_PACKAGES.items():
        spec = component_by_id(component_id)
        assert spec is not None, f"{component_id}: нет в каталоге"
        assert spec.packages == (package,), f"{component_id}: закреплено {spec.packages}"


def test_закреплены_актуальные_релизы_архивов() -> None:
    """R3, R4, AC1: бинарные компоненты стоят на актуальных релизах GitHub."""
    for component_id, (url, sha256) in ARCHIVE_RELEASES.items():
        spec = component_by_id(component_id)
        assert spec is not None, f"{component_id}: нет в каталоге"
        assert spec.url == url, f"{component_id}: другой адрес"
        assert spec.sha256 == sha256, f"{component_id}: другая контрольная сумма"


def test_контрольные_суммы_заданы_верно() -> None:
    """R4: сумма — это sha256 файла: 64 шестнадцатеричных знака."""
    for spec in COMPONENTS:
        if spec.sha256:
            assert SHA256_RE.match(spec.sha256), f"{spec.id}: сумма не sha256"
