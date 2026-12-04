#!/usr/bin/env bash
# Оракул задачи 022-ux-improvements-wave3: волна 3 улучшений вкладки «Конвертер».
#
# Возвращает 0 тогда и только тогда, когда критерии выполнены. Печатает имя
# упавшего критерия и причину.
#
# Критерии проверяются тестами задачи: имя файла в колонке и путь в подсказке,
# выдвижная панель параметров, кнопка «Открыть папку с результатами», поля
# метаданных с подсказками и взятием из исходника, именованные пресеты — и всё
# это вместе с линтером, типами и знаменателем обязательств.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1

TESTS=(
  tests/unit/test_ux_wave3.py
  tests/ui/test_ux_wave3.py
  tests/integration/test_ux_wave3.py
  tests/e2e/test_ux_wave3.py
)

FAILED=0

fail() {
    echo "КРИТЕРИЙ НЕ ВЫПОЛНЕН: $1 — $2" >&2
    FAILED=1
}

# 1. Тесты задачи: волна 3 работает.
if ! uv run pytest "${TESTS[@]}" -q --tb=line; then
    fail "волна 3 улучшений работает" "тесты задачи не зелёные"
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
    echo "OK: волна 3 улучшений на месте"
fi
exit "$FAILED"
