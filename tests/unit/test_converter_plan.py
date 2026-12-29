"""План конвертации: размер, имя готового файла и команда ffmpeg.

Требования, которые закрывают эти проверки:

* R3 — требования: качество и разрешение задаются числами, у каждого типа
  файла свои параметры;
* R4 — правила: оригинал не трогается, занятое имя не перезаписывается,
  из видео делается звук и кадр, увеличение меняет размер.
"""

from __future__ import annotations

from pathlib import Path

from snipnest.convert.command import build_ffmpeg_args
from snipnest.convert.plan import (
    ConversionOptions,
    ConversionPlan,
    ScaleSpec,
    resolve_output_path,
    scaled_dimensions,
    uses_ffmpeg,
)
from snipnest.convert.targets import MediaKind, target_by_id

FFMPEG = "/usr/bin/ffmpeg"


def _plan(
    source: Path,
    target_id: str,
    source_kind: MediaKind = MediaKind.VIDEO,
    **options: object,
) -> ConversionPlan:
    """План конвертации с заданной целью."""
    target = target_by_id(target_id)
    assert target is not None
    return ConversionPlan(
        source=source,
        source_kind=source_kind,
        target=target,
        options=ConversionOptions(**options),  # type: ignore[arg-type]
        output=source.with_suffix("." + target.extension),
        width=1920,
        height=1080,
        duration=10.0,
    )


def test_размер_увеличивается_в_два_раза() -> None:
    """R4: увеличение меняет разрешение в выбранное число раз."""
    plan = _plan(Path("clip.mp4"), "mp4", scale=ScaleSpec(mode="factor", factor=2.0))

    assert scaled_dimensions(plan) == (3840, 2160)


def test_размер_задаётся_по_ширине() -> None:
    """R3: можно задать ширину, высота считается по пропорциям."""
    plan = _plan(Path("clip.mp4"), "mp4", scale=ScaleSpec(mode="width", width=1280))

    assert scaled_dimensions(plan) == (1280, 720)


def test_без_изменения_размера_фильтра_нет() -> None:
    """R3: размер не меняется — фильтр не добавляется."""
    plan = _plan(Path("clip.mp4"), "mp4")

    assert scaled_dimensions(plan) is None


def test_размер_видео_всегда_чётный() -> None:
    """R4: кодеки h264 и vp9 требуют чётных размеров."""
    plan = _plan(Path("clip.mp4"), "mp4", scale=ScaleSpec(mode="width", width=1281))

    width, height = scaled_dimensions(plan)  # type: ignore[misc]

    assert width % 2 == 0
    assert height % 2 == 0


def test_готовое_имя_рядом_с_оригиналом(tmp_path: Path) -> None:
    """R4: без папки результата файл кладётся рядом с оригиналом."""
    source = tmp_path / "photo.jpg"
    source.write_bytes(b"x")
    target = target_by_id("webp")
    assert target is not None

    assert resolve_output_path(source, target, ConversionOptions()) == tmp_path / "photo.webp"


def test_занятое_имя_не_перезаписывается(tmp_path: Path) -> None:
    """R4: занятое имя не затирается — к нему добавляется _2."""
    source = tmp_path / "photo.jpg"
    source.write_bytes(b"x")
    (tmp_path / "photo.webp").write_bytes(b"y")
    target = target_by_id("webp")
    assert target is not None

    assert resolve_output_path(source, target, ConversionOptions()) == tmp_path / "photo_2.webp"


def test_имя_в_пачке_тоже_не_повторяется(tmp_path: Path) -> None:
    """R4: два одинаковых имени в одной пачке получат разные файлы."""
    source = tmp_path / "photo.jpg"
    source.write_bytes(b"x")
    target = target_by_id("webp")
    assert target is not None

    first = resolve_output_path(source, target, ConversionOptions())
    second = resolve_output_path(source, target, ConversionOptions(), frozenset({first}))

    assert first != second
    assert second.name == "photo_2.webp"


def test_папка_результата_меняет_путь(tmp_path: Path) -> None:
    """R4: папка результата, если она задана, важна папки оригинала."""
    source = tmp_path / "photo.jpg"
    source.write_bytes(b"x")
    output = tmp_path / "out"
    output.mkdir()
    target = target_by_id("webp")
    assert target is not None
    options = ConversionOptions(output_dir=output)

    assert resolve_output_path(source, target, options) == output / "photo.webp"


def test_команда_для_видео_содержит_кодек_и_качество() -> None:
    """R3: у видео свой кодек, качество задаётся CRF."""
    plan = _plan(Path("clip.mp4"), "mp4", crf=28, audio_bitrate=128)

    command = build_ffmpeg_args(plan, FFMPEG)

    assert "-c:v" in command
    assert "libx264" in command
    assert command[command.index("-crf") + 1] == "28"
    assert command[command.index("-b:a") + 1] == "128k"


def test_команда_для_звука_из_видео_не_берёт_видео() -> None:
    """R4: из видео делается звук — видеодорожка не копируется."""
    plan = _plan(Path("clip.mp4"), "mp3")

    command = build_ffmpeg_args(plan, FFMPEG)

    assert "-vn" in command
    assert command[command.index("-map") + 1] == "0:a:0"
    assert "libmp3lame" in command


def test_команда_для_кадра_из_видео_берёт_один_кадр() -> None:
    """R4: из видео делается кадр — берётся один кадр без звука."""
    plan = _plan(Path("clip.mp4"), "jpeg")

    command = build_ffmpeg_args(plan, FFMPEG)

    assert command[command.index("-frames:v") + 1] == "1"
    assert "-an" in command
    assert "mjpeg" in command


def test_команда_меняет_размер_по_заданию() -> None:
    """R3: выбранный размер попадает в команду."""
    plan = _plan(Path("clip.mp4"), "mp4", scale=ScaleSpec(mode="width", width=1280))

    command = build_ffmpeg_args(plan, FFMPEG)

    assert command[command.index("-vf") + 1] == "scale=1280:720:flags=lanczos"


def test_команда_пишет_метаданные() -> None:
    """R3: метаданные файла передаются ffmpeg."""
    plan = _plan(Path("clip.mp4"), "mp4", metadata={"title": "Заголовок", "artist": "  "})

    command = build_ffmpeg_args(plan, FFMPEG)

    assert "title=Заголовок" in command
    assert not any(item.startswith("artist=") for item in command)


def test_фото_переводит_приложение_а_не_ffmpeg() -> None:
    """R3: фото переводит сам приложение — ffmpeg для этого не нужен."""
    plan = _plan(Path("photo.jpg"), "webp", source_kind=MediaKind.IMAGE)

    assert not uses_ffmpeg(plan)


def test_анимированный_gif_переводит_ffmpeg() -> None:
    """R4: анимированный GIF переводится ffmpeg — иначе от него остался бы кадр."""
    plan = _plan(Path("anim.gif"), "webp", source_kind=MediaKind.IMAGE)

    assert uses_ffmpeg(plan)


def test_звук_и_видео_переводит_ffmpeg() -> None:
    """R3: звук и видео переводит ffmpeg."""
    assert uses_ffmpeg(_plan(Path("song.mp3"), "flac", source_kind=MediaKind.AUDIO))
    assert uses_ffmpeg(_plan(Path("clip.mp4"), "mkv"))


def test_громкость_и_частота_попадают_в_команду() -> None:
    """R3: громкость и частота дискретизации задаются числами."""
    plan = _plan(
        Path("song.mp3"),
        "mp3",
        source_kind=MediaKind.AUDIO,
        sample_rate=44100,
        volume_db=3.0,
        normalize_loudness=True,
    )

    command = build_ffmpeg_args(plan, FFMPEG)

    filters = command[command.index("-af") + 1]
    assert "loudnorm" in filters
    assert "volume=3dB" in filters
    assert command[command.index("-ar") + 1] == "44100"


def test_движок_увеличения_по_умолчанию_обычный() -> None:
    """R3: без выбора движка увеличение обычное, интерполяцией."""
    assert ScaleSpec().engine == "plain"


def test_размер_увеличивается_в_произвольное_число_раз() -> None:
    """R3: множитель дробный — размер считается по нему."""
    plan = _plan(
        Path("photo.jpg"),
        "png",
        source_kind=MediaKind.IMAGE,
        scale=ScaleSpec(mode="factor", factor=1.5),
    )

    assert scaled_dimensions(plan) == (2880, 1620)


def test_в_единицу_размер_не_меняется() -> None:
    """R3: ×1 — размер прежний: картинку не трогают."""
    plan = _plan(
        Path("photo.jpg"),
        "png",
        source_kind=MediaKind.IMAGE,
        scale=ScaleSpec(mode="factor", factor=1.0),
    )

    assert scaled_dimensions(plan) is None


def test_план_хранит_выбранный_движок() -> None:
    """R3: выбранный движок доезжает до плана конвертации."""
    scale = ScaleSpec(mode="factor", factor=4.0, engine="span")

    plan = _plan(Path("photo.jpg"), "png", source_kind=MediaKind.IMAGE, scale=scale)

    assert plan.options.scale.engine == "span"
    assert plan.options.scale.factor == 4.0
