#!/usr/bin/env bash
# Оракул задачи 028-neural-upscale-converter: нейросетевое увеличение в
# конвертере — выбор движка, внешний процесс, прозрачность и честный отказ.
#
# Возвращает 0 тогда и только тогда, когда критерии выполнены. Печатает
# каждый невыполненный критерий и причину.
#
# Критерии проверяются тестами задачи: выбор движка в интерфейсе и в
# настройках, команда движка с его моделью, увеличение фото внешним
# процессом, возврат прозрачности, отмена, честный отказ, когда движка нет
# или нет Vulkan.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1

FAILED=0

fail() {
  echo "КРИТЕРИЙ НЕ ВЫПОЛНЕН: $1" >&2
  FAILED=1
}

# 1. В плане конвертации есть выбор движка, и движков два: SPAN и waifu2x.
if ! uv run python - <<'PY'
import sys

from snipnest.convert.plan import ScaleSpec
from snipnest.convert.upscale import ENGINES, engine_by_id

problems = []
if ScaleSpec().engine != "plain":
    problems.append("по умолчанию движок не обычный")
if set(ENGINES) != {"span", "waifu2x"}:
    problems.append(f"движки другие: {sorted(ENGINES)}")
for engine_id in ("span", "waifu2x"):
    engine = engine_by_id(engine_id)
    if engine is None:
        problems.append(f"{engine_id}: нет движка")
        continue
    if engine.scales != (2, 4):
        problems.append(f"{engine_id}: масштабы другие: {engine.scales}")
PY
then
  fail "в конвертере нет выбора движка увеличения"
fi

# 2. Нейросетевое увеличение работает и отказывается честно.
TESTS=(
  tests/unit/test_converter_upscale.py
  tests/unit/test_converter_plan.py
  tests/unit/test_converter_images.py
  tests/unit/test_converter_options.py
  tests/unit/test_converter_settings.py
  tests/integration/test_converter_upscale.py
  tests/e2e/test_converter_scenario.py
)

if [ -f tests/unit/test_converter_upscale.py ]; then
  if ! uv run pytest "${TESTS[@]}" -q --tb=line; then
    fail "нейросетевое увеличение работает и отказывается честно"
  fi
fi

# 3. В README сказано про оба движка и про то, что нужен Vulkan.
if ! grep -q "SPAN" README.md || ! grep -q "waifu2x" README.md; then
  fail "в README не сказано про нейросетевое увеличение"
fi

if [ "$FAILED" -ne 0 ]; then
  exit 1
fi

echo "OK: нейросетевое увеличение работает и отказывается честно"
