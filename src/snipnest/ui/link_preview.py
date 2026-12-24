"""Превью ссылки: вид источника и ожидаемое имя файла или папки.

Вид ссылки известен без сети: слой источников различает картинку, альбом,
видео, трек, альбом и плейлист Яндекс.Музыки. Число файлов — нет: его знает
только предварительный проход, поэтому счётчик остаётся в строке загрузки.
"""

from __future__ import annotations

from ..links import LinkKind
from ..sources import SourceInfo, SourceRegistry

__all__ = ["describe_link", "LINK_PREVIEW_UNKNOWN"]

#: Что показывать, когда ссылка не распознана.
LINK_PREVIEW_UNKNOWN = "Ссылка не распознана: поддерживаются Pinterest, YouTube и Яндекс.Музыка"

#: Как назовутся файлы для каждого вида ссылки.
_KIND_NOTES: dict[LinkKind, str] = {
    LinkKind.PIN: "файл в выбранной папке",
    LinkKind.BOARD: "папка с названием доски",
    LinkKind.VIDEO: "файл по названию ролика",
    LinkKind.TRACK: "файл с названием трека",
    LinkKind.ALBUM: "папка с названием альбома",
    LinkKind.PLAYLIST: "папка с названием плейлиста",
    LinkKind.ARTIST: "папка с названием артиста",
    LinkKind.UNKNOWN: "файл или папка — как разберёт Pinterest",
}


def describe_link(url: str, registry: SourceRegistry) -> str:
    """Плашка под полем ссылки: вид источника и ожидаемое имя."""
    info = registry.describe(url)
    if info is None:
        return LINK_PREVIEW_UNKNOWN
    return f"{info.title} — {_kind_note(info)}, {_KIND_NOTES[info.link_kind]}"


def _kind_note(info: SourceInfo) -> str:
    """Вид ссылки по-русски."""
    if info.link_kind is LinkKind.BOARD:
        return "альбом"
    if info.link_kind is LinkKind.PIN:
        return "картинка"
    if info.link_kind is LinkKind.VIDEO:
        return "видео"
    if info.link_kind is LinkKind.TRACK:
        return "трек"
    if info.link_kind is LinkKind.ALBUM:
        return "альбом"
    if info.link_kind is LinkKind.PLAYLIST:
        return "плейлист"
    if info.link_kind is LinkKind.ARTIST:
        return "артист"
    return "ссылка"
