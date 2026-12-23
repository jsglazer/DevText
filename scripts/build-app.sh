#!/usr/bin/env bash
# Builds build/DevText.app: the Swift shell plus the editor and its own Python, signed with the Developer ID.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
IDENTITY="${SIGNING_IDENTITY:-Developer ID Application: Joshua Glazer (PWGXN26URQ)}"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$ROOT/editor/src/devtext/__init__.py")"
BUILD="$ROOT/build"
APP="$BUILD/DevText.app"
mkdir -p "$BUILD"

echo "==> Building DevText $VERSION"
# The two halves are independent, so they build at the same time.
(
    cd "$ROOT/editor"
    uv run --quiet --python 3.14 pyinstaller --noconfirm --log-level WARN --onedir --name devtext \
        --collect-submodules textual.widgets --collect-data devtext \
        --distpath "$BUILD/editor-dist" --workpath "$BUILD/editor-work" --specpath "$BUILD" \
        src/devtext/__main__.py
) >"$BUILD/editor.log" 2>&1 &
EDITOR_JOB=$!
swift build --package-path "$ROOT" -c release --product DevText >"$BUILD/swift.log" 2>&1 || { cat "$BUILD/swift.log"; exit 1; }
wait "$EDITOR_JOB" || { cat "$BUILD/editor.log"; exit 1; }

rm -rf "$APP"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp "$(swift build --package-path "$ROOT" -c release --show-bin-path)/DevText" "$APP/Contents/MacOS/"
cp "$ROOT/Resources/Info.plist" "$APP/Contents/"
cp "$ROOT/Resources/AppIcon.icns" "$APP/Contents/Resources/"
ditto "$BUILD/editor-dist/devtext" "$APP/Contents/Resources/editor"
plutil -replace CFBundleShortVersionString -string "$VERSION" "$APP/Contents/Info.plist"
plutil -replace CFBundleVersion -string "$VERSION" "$APP/Contents/Info.plist"

echo "==> Signing"
find "$APP/Contents/Resources/editor" -type f \( -name '*.so' -o -name '*.dylib' -o -name Python -o -name devtext \) -print0 |
    xargs -0 codesign --force --options runtime --timestamp --sign "$IDENTITY" 2>>"$BUILD/sign.log"
find "$APP/Contents/Resources/editor" -type d -name '*.framework' -print0 |
    xargs -0 -r codesign --force --options runtime --timestamp --sign "$IDENTITY" 2>>"$BUILD/sign.log"
codesign --force --options runtime --timestamp --entitlements "$ROOT/Resources/DevText.entitlements" --sign "$IDENTITY" "$APP" 2>>"$BUILD/sign.log"
codesign --verify --deep --strict "$APP"
echo "Built $APP"
