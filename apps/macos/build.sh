#!/bin/bash
set -euo pipefail
[[ $(uname -sm) == "Darwin arm64" ]]
out="$(mktemp -d)"
app="$out/Skillto Studio Test.app"
res="$app/Contents/Resources"
mkdir -p "$app/Contents/MacOS" "$res/program"
cp apps/macos/Info.plist "$app/Contents/"
swiftc -swift-version 5 -target arm64-apple-macosx14.0 -O apps/macos/main.swift -o "$app/Contents/MacOS/Studio"
git archive --format=tar --output="$out/program.tar" HEAD:apps/stass
tar -xf "$out/program.tar" -C "$res/program"
cp apps/macos/server_mac.py "$res/program/"
git rev-parse HEAD > "$res/program/commit.txt"
python3 -c 'import sys,pathlib;sys.path.insert(0,"apps/stass");from build_offline import build_today_assets;build_today_assets(pathlib.Path(sys.argv[1]))' "$res/program/modules/today"
uv python install 3.13 --install-dir "$out/py" --no-bin
runtime=$(find "$out/py" -type d -name 'cpython-3.13.*-macos-aarch64-none' -print -quit)
test -n "$runtime"
mv "$runtime" "$res/runtime"
grep -Ev '^(pywin32|playwright|yt-dlp)==' apps/stass/requirements-windows.lock.txt > "$out/deps.txt"
uv pip install --python "$res/runtime/bin/python3" --target "$res/runtime/lib/python3.13/site-packages" --only-binary :all: -r "$out/deps.txt"
codesign --force --sign - "$app"
codesign --verify --strict "$app"
ditto -c -k --keepParent "$app" Studio-macOS-arm64.zip
ditto -x -k Studio-macOS-arm64.zip "$out/extracted"
python3 apps/macos/smoke.py "$out/extracted/Skillto Studio Test.app"
shasum -a 256 Studio-macOS-arm64.zip > Studio-macOS-arm64.sha256
