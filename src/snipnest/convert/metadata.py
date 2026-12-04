"""Метаданные исходного файла: название, автор, альбом.

Читает их ffprobe — той же программой, что читает свойства файла. Если
ffprobe недоступен или не разобрал вывод, метаданных просто не будет.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

__all__ = ["read_metadata", "parse_metadata", "METADATA_KEYS"]

#: Ключи ffprobe → ключи метаданных приложения.
METADATA_KEYS: dict[str, str] = {
    "title": "title",
    "artist": "artist",
    "album_artist": "artist",
    "album": "album",
    "date": "date",
    "genre": "genre",
    "comment": "comment",
    "track": "track",
    "description": "description",
    "author": "author",
    "copyright": "copyright",
}


def read_metadata(path: Path, ffprobe_path: str | None) -> dict[str, str]:
    """Метаданные файла. Пустой словарь, если ffprobe нет или не разобрал."""
    if ffprobe_path is None:
        return {}
    try:
        process = subprocess.run(
            [
                ffprobe_path,
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    if process.returncode != 0:
        return {}
    return parse_metadata(process.stdout or "")


def parse_metadata(raw: str) -> dict[str, str]:
    """Разобрать вывод ffprobe: теги файла → метаданные приложения."""
    try:
        data = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}
    section = data.get("format", {})
    if not isinstance(section, dict):
        return {}
    raw_tags = section.get("tags", {})
    if not isinstance(raw_tags, dict):
        return {}
    out: dict[str, str] = {}
    for raw_key, value in raw_tags.items():
        key = METADATA_KEYS.get(str(raw_key).lower())
        if key is None or not isinstance(value, str):
            continue
        text = value.strip()
        if text:
            out[key] = text
    return out
