"""Каталог компонентов: семь компонентов, у каждого свой способ установки."""

from __future__ import annotations

from snipnest.components.catalog import (
    COMPONENTS,
    ComponentKind,
    ComponentSpec,
    component_by_id,
)


def _version_parts(version: str) -> tuple[int, ...]:
    """Версия как набор чисел: «2026.11.23» → (2026, 11, 23)."""
    return tuple(int(part) for part in version.split("."))


def _pinned_version(spec: ComponentSpec) -> str:
    """Версия, закреплённая за компонентом."""
    return spec.packages[0].split("==")[-1]


#: Какая версия скриптов нужна закреплённому yt-dlp — из его требований:
#: yt-dlp 2026.11.23 требует 0.8.0, а 2026.12.12 — 0.9.0.
REQUIRED_EJS = {
    "2026.11.23": "0.8.0",
    "2026.12.12": "0.9.0",
}


def test_в_каталоге_семь_компонентов() -> None:
    assert len(COMPONENTS) == 7


def test_идентификаторы_компонентов_уникальны() -> None:
    ids = [spec.id for spec in COMPONENTS]
    assert len(set(ids)) == len(ids)


def test_состав_компонентов_согласован_с_ожиданием() -> None:
    assert [spec.id for spec in COMPONENTS] == [
        "gallery-dl",
        "yt-dlp",
        "yt-dlp-ejs",
        "deno",
        "ffmpeg",
        "span-ncnn-vulkan",
        "waifu2x-ncnn-vulkan",
    ]


def test_питоновские_компоненты_ставятся_пакетами() -> None:
    for spec in COMPONENTS:
        if spec.kind is ComponentKind.PIP:
            assert spec.packages, f"{spec.id}: нет ни одного пакета"
            assert spec.module, f"{spec.id}: не указан модуль"
        else:
            assert spec.url.startswith("https://"), f"{spec.id}: нет адреса"
            assert spec.sha256, f"{spec.id}: нет контрольной суммы"


def test_у_бинарных_компонентов_указан_запускаемый_файл() -> None:
    for spec in COMPONENTS:
        if spec.kind is ComponentKind.ARCHIVE:
            assert spec.binary, f"{spec.id}: не указан исполняемый файл"


def test_компонент_находится_по_идентификатору() -> None:
    spec = component_by_id("gallery-dl")
    assert spec is not None
    assert spec.id == "gallery-dl"


def test_неизвестный_компонент_не_находится() -> None:
    assert component_by_id("нет-такого") is None


def test_yt_dlp_видит_каталог_yt_dlp_ejs() -> None:
    """Скрипты задачи лежат рядом: yt-dlp должен импортировать yt_dlp_ejs."""
    spec = component_by_id("yt-dlp")
    assert spec is not None
    assert "yt-dlp-ejs" in spec.extra_paths


def test_закреплённая_версия_yt_dlp_не_ниже_исправленной() -> None:
    """R3: в 2026.11.23 исправлен n challenge — на прежней версии форматов нет.

    YouTube отдаёт ролику только картинки, а yt-dlp пишет «Requested format is
    not available»: сломанная версия молча ломает загрузку видео. Откат на неё
    должен падать здесь, а не на приёме у владельца.
    """
    spec = component_by_id("yt-dlp")
    assert spec is not None
    assert _version_parts(_pinned_version(spec)) >= (2026, 11, 23)


def test_версия_скриптов_задачи_соответствует_yt_dlp() -> None:
    """R3: версия скриптов той версии, которую требует закреплённый yt-dlp.

    yt-dlp указывает нужную версию yt-dlp-ejs в своих требованиях: если
    закреплены другие скрипты, часть форматов YouTube просто не будет.
    """
    yt_dlp = component_by_id("yt-dlp")
    ejs = component_by_id("yt-dlp-ejs")
    assert yt_dlp is not None
    assert ejs is not None

    pinned_yt_dlp = _pinned_version(yt_dlp)
    required = REQUIRED_EJS.get(pinned_yt_dlp)
    assert required is not None, f"yt-dlp {pinned_yt_dlp}: неизвестная нужная версия скриптов"
    assert ejs.packages == (f"yt-dlp-ejs=={required}",)


def test_у_ncnn_движков_объявлены_каталоги_моделей() -> None:
    """R3: движку нужны модели — каталоги объявлены в каталоге компонентов."""
    span = component_by_id("span-ncnn-vulkan")
    waifu = component_by_id("waifu2x-ncnn-vulkan")
    assert span is not None
    assert waifu is not None

    assert span.model_dirs == ("models",)
    assert waifu.model_dirs == ("models-upconv_7_photo",)


def test_ncnn_движки_помечены_как_нуждающиеся_в_vulkan() -> None:
    """R4: без Vulkan движок не поедет — об этом надо знать заранее."""
    for component_id in ("span-ncnn-vulkan", "waifu2x-ncnn-vulkan"):
        spec = component_by_id(component_id)
        assert spec is not None
        assert spec.requires_vulkan, f"{component_id}: не сказано, что нужен Vulkan"


def test_вне_объёма_движков_в_каталоге_нет() -> None:
    """R6: Real-ESRGAN и torch-модели в каталоге нет — так решил владелец.

    x4plus в бенчмарке хуже простого бикубика, а модели CC-BY-NC-SA
    несовместимы с GPL-2.0: и то и другое — не в объёме.
    """
    ids = [spec.id for spec in COMPONENTS]
    assert "realesrgan-ncnn-vulkan" not in ids
    assert not any("realesrgan" in component_id for component_id in ids)
    assert not any("torch" in component_id for component_id in ids)


def test_torch_в_компонентах_нет() -> None:
    """R5: torch в артефакт не встраивается — выигрыш не окупает ни веса, ни времени.

    Увеличение делают готовые бинарники на ncnn: тяжёлый рантайм приложению
    не нужен.
    """
    for spec in COMPONENTS:
        for package in spec.packages:
            assert "torch" not in package, f"{spec.id}: в компоненте заявлен torch"


def test_закреплены_релизы_ncnn_движков() -> None:
    """R4: версии и суммы закреплены — как у остальных компонентов."""
    for component_id, sha256 in (
        ("span-ncnn-vulkan", "d30b7bf59a30cad37202ca097c97043a3669f9a616e3572cc06c7adb98af00ce"),
        ("waifu2x-ncnn-vulkan", "848e0fba55657d34da90b775b8139e9806dc754798b029f95e106ba8850a731f"),
    ):
        spec = component_by_id(component_id)
        assert spec is not None, f"{component_id}: нет в каталоге"
        assert spec.sha256 == sha256, f"{component_id}: другая контрольная сумма"
        assert spec.url.startswith("https://github.com/"), f"{component_id}: нет адреса релиза"
