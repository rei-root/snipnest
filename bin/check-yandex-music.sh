#!/usr/bin/env bash
# Оракул задачи 025-yandex-music: музыка с Яндекс.Музыки качается тем же
# алгоритмом, что картинки с Pinterest и видео с YouTube.
#
# Возвращает 0 тогда и только тогда, когда критерии выполнены. Печатает имя
# упавшего критерия и причину.
#
# Критерии проверяются тестами задачи: разбор ссылок Яндекс.Музыки, клиент
# мобильного API, имя файла и теги, раскладка по папкам, выбор формата и
# сценарий целиком — файл на диске — и всё это вместе с линтером, типами и
# знаменателем обязательств.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1

TESTS=(
  tests/unit/test_yandex_music.py
  tests/unit/test_music_tags.py
  tests/unit/test_sources_music.py
  tests/integration/test_yandex_music.py
  tests/e2e/test_yandex_music_scenario.py
)

FAILED=0

fail() {
  echo "КРИТЕРИЙ НЕ ВЫПОЛНЕН: $1 — $2" >&2
  FAILED=1
}

# 1. Тесты задачи: разбор ссылок, клиент, имя файла, теги и раскладка.
if ! uv run pytest "${TESTS[@]}" -q --tb=line; then
  fail "музыка с Яндекс.Музыки качается" "тесты задачи не зелёные"
fi

# 2. Остальной набор не разъехался.
if ! uv run pytest tests -m "not live" -q --tb=line; then
  fail "весь набор тестов зелёный" "падают тесты вне задачи"
fi

# 3. Линтер и типы.
if ! uv run ruff check src tests; then
  fail "линтер" "ruff нашёл ошибки"
fi
if ! uv run ruff format --check src tests; then
  fail "формат кода" "ruff format нашёл расхождения"
fi
if ! uv run mypy; then
  fail "типы" "mypy нашёл ошибки"
fi

# 4. Знаменатель обязательств модели предметной области.
if ! uv run python tests/spec_mini/run_denominator.py; then
  fail "знаменатель обязательств" "прогон по знаменателю не зелёный"
fi

if [[ "$FAILED" -eq 0 ]]; then
  echo "OK: музыка с Яндекс.Музыки качается"
fi
exit "$FAILED"
