"""Установка компонента по-настоящему: архив распакован, файл запускается."""

from __future__ import annotations

import hashlib
import subprocess
import zipfile
from pathlib import Path

from snipnest.components.catalog import ComponentKind, ComponentSpec
from snipnest.components.finder import component_model_dirs, find_component
from snipnest.components.installer import ComponentInstaller


def _archive(tmp_path: Path) -> tuple[Path, str]:
    path = tmp_path / "gallery-dl.zip"
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr("gallery-dl", "#!/bin/sh\necho gallery-dl 1.32.20\n")
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def _spec(digest: str) -> ComponentSpec:
    return ComponentSpec(
        id="gallery-dl",
        title="gallery-dl",
        description="Скачивание из Pinterest",
        kind=ComponentKind.ARCHIVE,
        binary="gallery-dl",
        url="https://example.invalid/gallery-dl.zip",
        sha256=digest,
    )


def test_установленный_компонент_запускается(tmp_path) -> None:
    archive, digest = _archive(tmp_path)
    user_root = tmp_path / "user"

    def download(url: str, target: Path) -> None:
        target.write_bytes(archive.read_bytes())

    installer = ComponentInstaller(user_root=user_root, downloader=download)
    result = installer.install(_spec(digest))

    assert result.ok, result.message
    launcher = user_root / "gallery-dl" / "bin" / "gallery-dl"
    completed = subprocess.run(
        [str(launcher)], capture_output=True, text=True, timeout=10, check=False
    )
    assert completed.returncode == 0
    assert "1.32.20" in completed.stdout


def test_установленный_компонент_находится_поиском(tmp_path) -> None:
    archive, digest = _archive(tmp_path)
    user_root = tmp_path / "user"

    def download(url: str, target: Path) -> None:
        target.write_bytes(archive.read_bytes())

    installer = ComponentInstaller(user_root=user_root, downloader=download)
    installer.install(_spec(digest))

    location = find_component(_spec(digest), user_root=user_root, system_root=tmp_path / "system")

    assert location is not None
    assert location.source == "user"
    assert location.path.exists()


def test_движок_ставится_вместе_с_моделями_и_находится_поиском(tmp_path) -> None:
    """R3, AC1: ncnn-движок без каталога моделей бесполезен.

    Проверяется на настоящем архиве: движок запускается, а модели лежат
    рядом с ним, и путь к ним известен без угадывания.
    """
    archive = tmp_path / "span.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("span-ncnn-vulkan/span-ncnn-vulkan", "#!/bin/sh\necho span 2024\n")
        bundle.writestr("span-ncnn-vulkan/models/spanx4_ch48.param", "params\n")
        bundle.writestr("span-ncnn-vulkan/models/spanx4_ch48.bin", "weights\n")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    spec = ComponentSpec(
        id="span-ncnn-vulkan",
        title="SPAN — увеличение фото",
        description="Нейросетевое увеличение",
        kind=ComponentKind.ARCHIVE,
        binary="span-ncnn-vulkan",
        url="https://example.invalid/span.zip",
        sha256=digest,
        model_dirs=("models",),
    )
    user_root = tmp_path / "user"

    def download(url: str, target: Path) -> None:
        target.write_bytes(archive.read_bytes())

    installer = ComponentInstaller(user_root=user_root, downloader=download)
    result = installer.install(spec)
    assert result.ok, result.message

    location = find_component(spec, user_root=user_root, system_root=tmp_path / "system")
    assert location is not None
    models = component_model_dirs(spec, location)
    assert models[0].is_dir()
    assert (models[0] / "spanx4_ch48.param").is_file()
    completed = subprocess.run(
        [str(location.path)], capture_output=True, text=True, timeout=10, check=False
    )
    assert completed.returncode == 0
    assert "span" in completed.stdout
