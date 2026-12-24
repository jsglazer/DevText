#!/usr/bin/env bash
# Runs every test. The parts don't depend on each other, so they run at the same time.
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOGS="$(mktemp -d)"
trap 'rm -rf "$LOGS"' EXIT
cd "$ROOT/editor"
uv sync --quiet

# The app tests are split by name. The last part is everything that the others leave out.
A="save or search or recent or outside or refresh"
B="mode or sidebar or outline or list or line"
names=(app-1 app-2 app-3 swift)
part() { uv run pytest -q -p no:cacheprovider "$@"; }
part tests/test_app.py -k "$A" >"$LOGS/app-1" 2>&1 & pids=($!)
part tests/test_app.py -k "($B) and not ($A)" >"$LOGS/app-2" 2>&1 & pids+=($!)
part tests/test_app.py -k "not ($A) and not ($B)" >"$LOGS/app-3" 2>&1 & pids+=($!)
swift test --package-path "$ROOT" >"$LOGS/swift" 2>&1 & pids+=($!)
for file in tests/test_*.py; do
    [ "$file" = tests/test_app.py ] && continue
    names+=("$(basename "$file" .py)")
    part "$file" >"$LOGS/$(basename "$file" .py)" 2>&1 & pids+=($!)
done

failed=0
for index in "${!names[@]}"; do
    if wait "${pids[$index]}"; then
        echo "ok      ${names[$index]}: $(tail -1 "$LOGS/${names[$index]}")"
    else
        failed=1
        echo "FAILED  ${names[$index]}"
        tail -60 "$LOGS/${names[$index]}"
    fi
done
exit "$failed"
