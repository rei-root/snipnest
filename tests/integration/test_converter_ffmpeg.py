"""Настоящий ffmpeg: команда конвертера делает то, что обещает.

Требования, которые закрывают эти проверки:

* R3 — требования: видео переводится в другой формат и разрешение, звук — в
  формат без потерь, метаданные пишутся в файл;
* R4 — правила: из видео делается звук и отдельный кадр, анимация GIF
  сохраняется;
* AC1 — критерии приёмки: ffprobe показывает webm 1280×720.

Программы берутся те же, что и у приложения: ffmpeg и ffprobe. Без них тест
падает — это честнее, чем пропустить его молча.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from snipnest.binaries import find_ffmpeg, find_ffprobe
from snipnest.convert.command import build_ffmpeg_args
from snipnest.convert.plan import ConversionOptions, ConversionPlan, ScaleSpec
from snipnest.convert.probe import probe_media
from snipnest.convert.targets import MediaKind, target_by_id

FFMPEG = find_ffmpeg()
FFPROBE = find_ffprobe()


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    """Запустить программу и проверить код возврата."""
    result = subprocess.run(args, capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    return result


def _make_video(path: Path, size: str = "320x240", seconds: int = 1) -> Path:
    """Настоящее видео с звуком: тестовые источники ffmpeg."""
    _run(
        [
            FFMPEG or "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=size={size}:rate=10:duration={seconds}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={seconds}",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(path),
        ],
    )
    return path


def _make_audio(path: Path) -> Path:
    """Настоящий звук: тон секундной длины."""
    _run(
        [
            FFMPEG or "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=1",
            "-c:a",
            "libmp3lame",
            str(path),
        ],
    )
    return path


def _plan(source: Path, target_id: str, output: Path, **options: object) -> ConversionPlan:
    """План конвертации по настоящему файлу.

    Размеры и длительность берутся из самого файла: план должен знать их
    настоящие, иначе масштаб посчитается не от того.
    """
    target = target_by_id(target_id)
    assert target is not None
    info = probe_media(source, FFPROBE)
    return ConversionPlan(
        source=source,
        source_kind=info.kind,
        target=target,
        options=ConversionOptions(**options),  # type: ignore[arg-type]
        output=output,
        width=info.width,
        height=info.height,
        duration=info.duration,
    )


def test_видео_переводится_в_webm_с_заданным_размером(tmp_path: Path) -> None:
    """AC1: видео 1080p переводится в webm заданного размера."""
    source = _make_video(tmp_path / "clip.mp4", size="1280x720", seconds=1)
    plan = _plan(
        source,
        "webm",
        tmp_path / "clip.webm",
        scale=ScaleSpec(mode="width", width=640),
    )

    _run(build_ffmpeg_args(plan, FFMPEG or "ffmpeg"))

    info = probe_media(plan.output, FFPROBE)
    assert info.width == 640
    assert info.height == 360
    assert info.video_codec == "vp9"


def test_звук_переводится_в_формат_без_потерь_с_метаданными(tmp_path: Path) -> None:
    """R3: MP3 переводится в FLAC, и в файл пишется название."""
    source = _make_audio(tmp_path / "tone.mp3")
    plan = _plan(
        source,
        "flac",
        tmp_path / "tone.flac",
        metadata={"title": "Заголовок", "artist": "Исполнитель"},
    )

    _run(build_ffmpeg_args(plan, FFMPEG or "ffmpeg"))

    tags = _run(
        [
            FFPROBE or "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format_tags=title,artist",
            "-of",
            "default=nw=1",
            str(plan.output),
        ],
    )
    assert "Заголовок" in tags.stdout
    assert "Исполнитель" in tags.stdout


def test_из_видео_делается_отдельный_кадр(tmp_path: Path) -> None:
    """R4: из видео получается картинка одного кадра."""
    source = _make_video(tmp_path / "clip.mp4")
    plan = _plan(source, "png", tmp_path / "frame.png")

    _run(build_ffmpeg_args(plan, FFMPEG or "ffmpeg"))

    info = probe_media(plan.output, FFPROBE)
    assert info.width == 320
    assert info.height == 240


def test_из_видео_делается_звук(tmp_path: Path) -> None:
    """R4: из видео получается звук без видеодорожки."""
    source = _make_video(tmp_path / "clip.mp4")
    plan = _plan(source, "mp3", tmp_path / "clip.mp3")

    _run(build_ffmpeg_args(plan, FFMPEG or "ffmpeg"))

    info = probe_media(plan.output, FFPROBE)
    assert info.kind is MediaKind.AUDIO
    assert info.audio_codec == "mp3"


def test_анимация_gif_сохраняется(tmp_path: Path) -> None:
    """R4: анимированный GIF переводится в webp вместе с анимацией."""
    source = tmp_path / "anim.gif"
    _run(
        [
            FFMPEG or "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=160x120:rate=5:duration=1",
            "-vf",
            "fps=5,scale=160:120:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse",
            str(source),
        ],
    )
    plan = _plan(source, "webp", tmp_path / "anim.webp")

    _run(build_ffmpeg_args(plan, FFMPEG or "ffmpeg"))

    assert plan.output.read_bytes().count(b"ANMF") > 1
