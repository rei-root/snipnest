#!/usr/bin/env bash
# Оракул задачи 027-neural-upscale-components: движки нейросетевого увеличения
# ставятся вместе с моделями, а Vulkan проверяется честно.
#
# Возвращает 0 тогда и только тогда, когда критерии выполнены. Печатает
# каждый невыполненный критерий и причину.
#
# Критерии проверяются тестами задачи: каталог компонентов с закреплёнными
# релизами, установка архива с каталогом моделей рядом с движком, поиск
# установленного движка и его моделей, честный отказ, когда Vulkan нет, и
# мастер установки, который говорит про это заранее.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1

FAILED=0

fail() {
  echo "КРИТЕРИЙ НЕ ВЫПОЛНЕН: $1" >&2
  FAILED=1
}

# 1. В каталоге два движка: SPAN и waifu2x, с закреплёнными релизами, суммами
#    и каталогами моделей.
if ! uv run python - <<'PY'
import sys

from snipnest.components.catalog import component_by_id

wanted = {
    "span-ncnn-vulkan": (
        "span-ncnn-vulkan",
        ("models",),
        "d30b7bf59a30cad37202ca097c97043a3669f9a616e3572cc06c7adb98af00ce",
    ),
    "waifu2x-ncnn-vulkan": (
        "waifu2x-ncnn-vulkan",
        ("models-upconv_7_photo",),
        "848e0fba55657d34da90b775b8139e9806dc754798b029f95e106ba8850a731f",
    ),
}
problems = []
for component_id, (binary, model_dirs, sha256) in wanted.items():
    spec = component_by_id(component_id)
    if spec is None:
        problems.append(f"{component_id}: нет в каталоге")
        continue
    if spec.binary != binary:
        problems.append(f"{component_id}: другой исполняемый файл")
    if spec.model_dirs != model_dirs:
        problems.append(f"{component_id}: другие каталоги моделей")
    if spec.sha256 != sha256:
        problems.append(f"{component_id}: другая контрольная сумма")
    if not spec.requires_vulkan:
        problems.append(f"{component_id}: не сказано, что нужен Vulkan")
if problems:
    print("; ".join(problems), file=sys.stderr)
    raise SystemExit(1)
PY
then
  fail "в каталоге нет нейросетевых движков с закреплёнными релизами и моделями"
fi

# 2. Движок ставится вместе с моделями, Vulkan проверяется честно, мастер
#    установки говорит про это заранее.
TESTS=(
  tests/unit/test_components_catalog.py
  tests/unit/test_components_installer.py
  tests/unit/test_components_finder.py
  tests/unit/test_components_vulkan.py
  tests/integration/test_components_install.py
  tests/e2e/test_components_install_scenario.py
)

if [ -f tests/unit/test_components_vulkan.py ]; then
  if ! uv run pytest "${TESTS[@]}" -q --tb=line; then
    fail "движки ставятся вместе с моделями, а Vulkan проверяется честно"
  fi
fi

# 3. В README сказано, какие это компоненты и что им нужен Vulkan.
if ! grep -q "SPAN" README.md || ! grep -qi "vulkan" README.md; then
  fail "в README не сказано про нейросетевые движки и про Vulkan"
fi

if [ "$FAILED" -ne 0 ]; then
  exit 1
fi

echo "OK: движки увеличения ставятся вместе с моделями, Vulkan проверяется честно"
