#!/bin/bash
set -euo pipefail
[[ $(uname -sm) == "Darwin arm64" ]]
release_version=""
archive='Studio-macOS-arm64.zip'
edition=${1:-minimal}
if [[ "$edition" == --release ]]; then
    if [[ $# -ne 2 || "$1" != --release || ! "$2" =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]]; then
        echo 'Usage: bash apps/macos/build.sh [minimal|full|--release MAJOR.MINOR.PATCH]' >&2
        exit 2
    fi
    edition=full
    release_version="$2"
    : "${STUDIO_MAC_SIGN_IDENTITY:?Developer ID Application identity required}"
    : "${STUDIO_MAC_NOTARY_PROFILE:?notarytool keychain profile required}"
    if [[ "$STUDIO_MAC_SIGN_IDENTITY" != 'Developer ID Application: '* ]]; then
        echo 'A Developer ID Application identity is required for a release' >&2
        exit 2
    fi
    if [[ -n $(git status --porcelain --untracked-files=no) ]]; then
        echo 'A clean, reviewed source commit is required for a release' >&2
        exit 2
    fi
    upstream='https://github.com/skilltoAI/skillto-ai-studio.git'
    remote_main=$(git ls-remote "$upstream" refs/heads/main)
    remote_tag=$(git ls-remote "$upstream" "refs/tags/v$release_version")
    if [[ "$remote_main" != "$(git rev-parse HEAD)"$'\trefs/heads/main' || -n "$remote_tag" ]]; then
        echo 'Build from the verified GitHub main commit and choose a new release version' >&2
        exit 2
    fi
    archive="Skillto-Studio-$release_version-macOS-arm64.zip"
    if [[ -e "$archive" || -e "${archive%.zip}.sha256" ]]; then
        echo 'Release outputs already exist' >&2
        exit 2
    fi
    xcrun notarytool history --keychain-profile "$STUDIO_MAC_NOTARY_PROFILE" --output-format json > /dev/null
elif [[ $# -gt 1 || ( "$edition" != minimal && "$edition" != full ) ]]; then
    echo 'Usage: bash apps/macos/build.sh [minimal|full|--release MAJOR.MINOR.PATCH]' >&2
    exit 2
fi
out="$(mktemp -d)"
trap 'rm -rf -- "$out"' EXIT
app_name='Skillto.ai Studio.app'
app="$out/$app_name"
res="$app/Contents/Resources"
mkdir -p "$app/Contents/MacOS" "$res/program"
cp apps/macos/Info.plist "$app/Contents/"
if [[ -n "$release_version" ]]; then
    /usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $release_version" "$app/Contents/Info.plist"
    /usr/libexec/PlistBuddy -c "Set :CFBundleVersion $release_version" "$app/Contents/Info.plist"
fi
cp apps/macos/launcher.js "$res"
swiftc -swift-version 5 -target arm64-apple-macosx14.0 -O apps/macos/main.swift -o "$app/Contents/MacOS/Studio"
git archive --format=tar --output="$out/program.tar" HEAD:apps/stass
tar -xf "$out/program.tar" -C "$res/program"
cp apps/macos/server_mac.py "$res/program/"
git archive --format=tar --output="$out/skills.tar" HEAD skills scripts/install.py
tar -xf "$out/skills.tar" -C "$res"
if [[ "$edition" == full || ${STUDIO_MAC_BUNDLE_BEAM:-0} == 1 ]]; then
  python3 -B apps/stass/build_beam.py --output "$out/beam-build"
  ditto "$out/beam-build/beam" "$res/beam"
  ditto "$out/beam-build/beam-notices" "$res/beam-notices"
  cp "$out/beam-build/beam-corresponding-source.zip" "$res/"
fi
if [[ "$edition" == full ]]; then
  npm ci --cache "$out/npm-cache" --prefix "$res/program/modules/stcomp" --omit=dev --ignore-scripts --no-audit --no-fund
  for binary in node ffmpeg ffprobe; do
    command -v "$binary" >/dev/null || { echo "Missing StComp runtime: $binary" >&2; exit 1; }
  done
  node -e 'if (Number(process.versions.node.split(".")[0]) < 22) process.exit(1)'
  ffmpeg -version >/dev/null
  ffprobe -version >/dev/null
  (cd "$res/program/modules/stcomp" && node -e "import('./project.mjs')")
fi
printf '%s\n' "$edition" > "$res/program/edition.txt"
git rev-parse HEAD > "$res/program/commit.txt"
python3 -c 'import sys,pathlib;sys.path.insert(0,"apps/stass");from build_offline import build_today_assets;build_today_assets(pathlib.Path(sys.argv[1]))' "$res/program/modules/today"
uv python install 3.13 --install-dir "$out/py" --no-bin
runtime=$(find "$out/py" -type d -name 'cpython-3.13.*-macos-aarch64-none' -print -quit)
test -n "$runtime"
mv "$runtime" "$res/runtime"
if [[ "$edition" == full ]]; then
  grep -Ev '^pywin32==' apps/stass/requirements-windows.lock.txt > "$out/deps.txt"
else
  grep -Ev '^(pywin32|playwright|yt-dlp)==' apps/stass/requirements-windows.lock.txt > "$out/deps.txt"
fi
uv pip install --python "$res/runtime/bin/python3" --target "$res/runtime/lib/python3.13/site-packages" --only-binary :all: -r "$out/deps.txt"
if [[ -n "$release_version" ]]; then
    bash apps/macos/sign_release.sh "$app" "$out"
else
    codesign --force --sign - "$app"
fi
ditto -c -k --keepParent "$app" "$out/$archive"
ditto -x -k "$out/$archive" "$out/extracted"
extracted="$out/extracted/$app_name"
if [[ -n "$release_version" ]]; then
    codesign --verify --deep --strict "$extracted"
    xcrun stapler validate "$extracted"
    spctl --assess --type execute --verbose=2 "$extracted"
else
    codesign --verify --strict "$extracted"
fi
python3 apps/macos/smoke.py "$extracted"
(cd "$out" && shasum -a 256 "$archive" > "${archive%.zip}.sha256")
mv "$out/$archive" "$out/${archive%.zip}.sha256" .
