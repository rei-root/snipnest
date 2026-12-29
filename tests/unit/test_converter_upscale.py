"""Нейросетевое увеличение: команда движка, его модель и прогресс.

Требования, которые закрывают эти проверки:

* R3 — требования: движок запускается отдельным процессом, с нужной моделью
  и каталогом моделей рядом с ним;
* R4 — правила: нейросеть умеет только ×2 и ×4, и ошибка её видна по выводу;
* R5 — нефункциональные: потоки процесса ограничены, прогресс читается из
  вывода.
"""

from __future__ import annotations

from pathlib import Path

from snipnest.convert.upscale import (
    ENGINES,
    build_engine_command,
    engine_by_id,
    engine_missing_message,
    parse_engine_progress,
)


def _command(engine_id: str, scale: int, binary: str = "/opt/bin/span-ncnn-vulkan") -> list[str]:
    """Команда запуска движка."""
    engine = engine_by_id(engine_id)
    assert engine is not None
    return build_engine_command(
        engine,
        binary,
        Path("/tmp/source.png"),
        Path("/tmp/result.png"),
        scale,
        2,
    )


def test_команда_движка_указывает_вход_выход_и_масштаб() -> None:
    """R3: движок получает вход, выход и масштаб."""
    command = _command("span", 4)

    assert command[0] == "/opt/bin/span-ncnn-vulkan"
    assert command[command.index("-i") + 1] == "/tmp/source.png"
    assert command[command.index("-o") + 1] == "/tmp/result.png"
    assert command[command.index("-s") + 1] == "4"


def test_каталог_моделей_рядом_с_движком() -> None:
    """R3: модель ищется рядом с движком, а не в текущем каталоге."""
    command = _command("span", 4, binary="/home/user/.local/share/x/bin/span-ncnn-vulkan")

    assert command[command.index("-m") + 1] == "/home/user/.local/share/x/bin/models"


def test_у_span_своя_модель_для_каждого_масштаба() -> None:
    """R4: ×2 и ×4 SPAN делает разными моделями."""
    assert _command("span", 2)[_command("span", 2).index("-n") + 1] == "spanx2_ch48"
    assert _command("span", 4)[_command("span", 4).index("-n") + 1] == "spanx4_ch48"


def test_у_waifu2x_уровень_шума_а_не_имя_модели() -> None:
    """R4: у waifu2x ключ -n — это уровень шума, модель выбирается каталогом."""
    command = _command("waifu2x", 4, binary="/opt/bin/waifu2x-ncnn-vulkan")

    assert command[command.index("-n") + 1] == "0"
    assert command[command.index("-m") + 1] == "/opt/bin/models-upconv_7_photo"


def test_потоки_движка_ограничены() -> None:
    """R5: движку отдают столько потоков, сколько решено, а не все ядра."""
    command = _command("span", 4)

    assert command[command.index("-j") + 1] == "1:2:1"


def test_движок_умеет_только_двойку_и_четвёрку() -> None:
    """R4: нейросеть не умеет увеличивать «по ширине»."""
    for engine in ENGINES.values():
        assert engine.scales == (2, 4)


def test_свой_масштаб_движка_не_меньше_запрошенного() -> None:
    """R3: при дробном множителе движок берёт ближайший свой масштаб.

    ×1,5 — это ×2 с последующим уменьшением, а не ×1 с растягиванием.
    """
    engine = engine_by_id("span")
    assert engine is not None

    assert engine.native_scale_for(1.5) == 2
    assert engine.native_scale_for(2.0) == 2
    assert engine.native_scale_for(2.5) == 4
    assert engine.native_scale_for(4.0) == 4


def test_движок_выбирается_по_идентификатору() -> None:
    """R3: в настройках лежит идентификатор движка."""
    assert engine_by_id("span") is not None
    assert engine_by_id("waifu2x") is not None
    assert engine_by_id("plain") is None


def test_сообщение_о_не_установленном_движке_про_компонент() -> None:
    """R3: человек должен знать, что ставить и где."""
    engine = engine_by_id("span")
    assert engine is not None

    message = engine_missing_message(engine)

    assert "SPAN" in message
    assert "Компоненты" in message


def test_прогресс_движка_читается_из_процентов() -> None:
    """R5: SPAN печатает проценты — по ним видно, что движок работает."""
    assert parse_engine_progress("16.67%") == 16.67
    assert parse_engine_progress("  0.00%") == 0.0
    assert parse_engine_progress("100%") == 100.0


def test_строка_без_процентов_не_прогресс() -> None:
    """R5: любая другая строка вывода — не процент."""
    assert parse_engine_progress("Completed") is None
    assert parse_engine_progress("[0 llvmpipe (LLVM 22.1.8, 256 bits)]") is None
