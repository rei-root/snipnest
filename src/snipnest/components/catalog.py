"""Каталог компонентов: что приложение умеет доустановить и откуда.

Компоненты двух видов:

* :attr:`ComponentKind.PIP` — Python-пакеты: ставятся переносимым Python
  из артефакта в отдельный каталог (``pip install --target``);
* :attr:`ComponentKind.ARCHIVE` — готовые бинарники: скачиваются архивом
  и распаковываются рядом.

Версии зафиксированы: мастер ставит ровно то, что проверено сборкой.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass

__all__ = ["COMPONENTS", "ComponentKind", "ComponentSpec", "component_by_id"]


class ComponentKind(enum.Enum):
    """Способ установки компонента."""

    PIP = "pip"
    ARCHIVE = "archive"


@dataclass(frozen=True)
class ComponentSpec:
    """Описание компонента: что это, чем запускается и откуда берётся."""

    id: str
    title: str
    description: str
    kind: ComponentKind
    binary: str = ""
    module: str = ""
    packages: tuple[str, ...] = ()
    url: str = ""
    sha256: str = ""
    size_hint: int = 0
    extra_paths: tuple[str, ...] = ()
    companions: tuple[str, ...] = ()


GALLERY_DL = ComponentSpec(
    id="gallery-dl",
    title="gallery-dl",
    description="Скачивание из Pinterest",
    kind=ComponentKind.PIP,
    binary="gallery-dl",
    module="gallery_dl",
    packages=("gallery-dl==1.32.23",),
    size_hint=16 * 1024 * 1024,
)

YT_DLP = ComponentSpec(
    id="yt-dlp",
    title="yt-dlp",
    description="Скачивание видео с YouTube",
    kind=ComponentKind.PIP,
    binary="yt-dlp",
    module="yt_dlp",
    # 2026.12.12 — версия на момент релиза 0.2.6.
    packages=("yt-dlp==2026.12.12",),
    size_hint=4 * 1024 * 1024,
    extra_paths=("yt-dlp-ejs",),
)

YT_DLP_EJS = ComponentSpec(
    id="yt-dlp-ejs",
    title="yt-dlp-ejs",
    description="Скрипты задачи YouTube: полный набор форматов",
    kind=ComponentKind.PIP,
    module="yt_dlp_ejs",
    packages=("yt-dlp-ejs==0.9.0",),
    size_hint=1024 * 1024,
)

DENO = ComponentSpec(
    id="deno",
    title="deno",
    description="JS-рантайм для скриптов задачи",
    kind=ComponentKind.ARCHIVE,
    binary="deno",
    url=(
        "https://github.com/denoland/deno/releases/download/v2.9.10/"
        "deno-x86_64-unknown-linux-gnu.zip"
    ),
    sha256="8ce63c0f2940d01c56d01c24669876398f2308ace98791f0648e882e09cb2b63",
    size_hint=42 * 1024 * 1024,
)

FFMPEG = ComponentSpec(
    id="ffmpeg",
    title="ffmpeg",
    description="Склейка видео со звуком",
    kind=ComponentKind.ARCHIVE,
    binary="ffmpeg",
    url=(
        "https://github.com/BtbN/FFmpeg-Builds/releases/download/"
        "autobuild-2026-12-24-14-01/ffmpeg-N-130659-g2e805fa820-linux64-gpl.tar.xz"
    ),
    sha256="dbd32e923aa6ff0b811efe31cf69afbf70b17ab41cf2586a4a422059a24b566d",
    size_hint=62 * 1024 * 1024,
    # ffprobe нужен yt-dlp для сведений о потоках; ffplay (плеер) не нужен.
    companions=("ffprobe",),
)

COMPONENTS: tuple[ComponentSpec, ...] = (GALLERY_DL, YT_DLP, YT_DLP_EJS, DENO, FFMPEG)


def component_by_id(component_id: str) -> ComponentSpec | None:
    """Компонент по идентификатору или None, если такого нет."""
    for spec in COMPONENTS:
        if spec.id == component_id:
            return spec
    return None
