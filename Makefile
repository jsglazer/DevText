# make app     build and sign build/DevText.app
# make dmg     build, notarize and package dist/DevText-<version>.dmg
# make test    editor tests and Swift tests
# make lint    ruff and SwiftLint
# make check   test and lint
.PHONY: app dmg test lint check

app:
	scripts/build-app.sh

dmg:
	scripts/make-dmg.sh

test:
	cd editor && uv run pytest -q
	swift test

lint:
	cd editor && uv run ruff check . && uv run ruff format --check .
	swiftlint lint --quiet --strict

check: test lint
