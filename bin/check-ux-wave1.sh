#!/usr/bin/env bash
# Оракул задачи 020-ux-improvements: волна 1 улучшений интерфейса.
#
# Возвращает 0 тогда и только тогда, когда критерии выполнены. Печатает имя
# упавшего критерия и причину.
#
# Критерии проверяются тестами задачи: процент в строке загрузки, вставка
# нескольких ссылок, переключение вкладки при перетаскивании, управление
# списком загрузок, пустое состояние, горячие клавиши и мнемоники, объяснения
# отключённых контролов, действия над файлами — и всё это вместе с линтером,
# типами и знаменателем обязательств.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1

TESTS=(
  tests/unit/test_ux_wave1.py
  tests/ui/test_ux_wave1.py
  tests/integration/test_ux_wave1.py
  tests/e2e/test_ux_wave1.py
)

FAILED=0

fail() {
    echo "КРИТЕРИЙ НЕ ВЫПОЛНЕН: $1 — $2" >&2
    FAILED=1
}

# 1. Тесты задачи: волна 1 работает.
if ! uv run pytest "${TESTS[@]}" -q --tb=line; then
    fail "волна 1 улучшений работает" "тесты задачи не зелёные"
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
    echo "OK: волна 1 улучшений на месте"
fi
exit "$FAILED"
