#!/usr/bin/env bash
# Оракул задачи 017-media-converter: конвертер переводит файлы и меняет качество.
#
# Возвращает 0 тогда и только тогда, когда критерии выполнены. Печатает
# каждый невыполненный критерий и причину.
#
# Критерии проверяются тестами задачи: каталог целевых форматов, команда
# ffmpeg для каждого вида файла, перевод фото средствами Qt, выбор в окне и
# сценарий целиком — файл на диске в том формате, который выбрал владелец.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1

FAILED=0

fail() {
  echo "КРИТЕРИЙ НЕ ВЫПОЛНЕН: $1" >&2
  FAILED=1
}

# 1. В приложении есть вкладка конвертера.
if [ ! -f src/snipnest/convert/targets.py ]; then
  fail "в приложении нет конвертера файлов"
fi

# 2. В главном окне есть переключатель вкладок с конвертером.
if ! grep -q '"Конвертер"' src/snipnest/ui/window.py 2>/dev/null; then
  fail "в главном окне нет вкладки «Конвертер»"
fi

# 3. Каталог целевых форматов полон: фото, звук и видео.
if [ -f src/snipnest/convert/targets.py ]; then
  if ! uv run python - <<'PY'
import sys

from snipnest.convert.targets import AUDIO_TARGETS, IMAGE_TARGETS, VIDEO_TARGETS

wanted = {
    "photo": {"jpeg", "png", "webp", "bmp", "tiff"},
    "audio": {"mp3", "m4a", "opus", "flac", "wav", "ogg"},
    "video": {"mp4", "webm", "mkv", "mov", "avi"},
}
groups = {
    "photo": {target.id for target in IMAGE_TARGETS},
    "audio": {target.id for target in AUDIO_TARGETS},
    "video": {target.id for target in VIDEO_TARGETS},
}
missing = [name for name, ids in wanted.items() if ids - groups[name]]
if missing:
    print("не хватает форматов:", ", ".join(missing), file=sys.stderr)
    raise SystemExit(1)
PY
  then
    fail "каталог целевых форматов неполон"
  fi
fi

# 4. Конвертер переводит файлы, меняет качество и не трогает оригинал.
TESTS=(
  tests/unit/test_converter_targets.py
  tests/unit/test_converter_plan.py
  tests/unit/test_converter_probe.py
  tests/unit/test_converter_progress.py
  tests/unit/test_converter_settings.py
  tests/unit/test_converter_images.py
  tests/integration/test_converter_ffmpeg.py
  tests/e2e/test_converter_scenario.py
)

if [ -f tests/unit/test_converter_targets.py ]; then
  if ! uv run pytest "${TESTS[@]}" -q --tb=line; then
    fail "конвертер переводит файлы и меняет качество"
  fi
fi

if [ "$FAILED" -ne 0 ]; then
  exit 1
fi

echo "OK: конвертер переводит файлы и меняет качество"
