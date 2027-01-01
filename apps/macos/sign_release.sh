#!/bin/bash
set -euo pipefail

app="$1"
work="$2"
identity="${STUDIO_MAC_SIGN_IDENTITY:?}"
profile="${STUDIO_MAC_NOTARY_PROFILE:?}"

# Sign real Mach-O files once. The bundled Python runtime also contains symlinks.
while IFS= read -r -d '' candidate; do
    if [[ $(file -b "$candidate") == *Mach-O* ]]; then
        codesign --force --sign "$identity" --timestamp --options runtime "$candidate"
    fi
done < <(find "$app/Contents/Resources/runtime" -type f -print0)
beam="$app/Contents/Resources/beam/SkilltoBeam.app"
codesign --verify --deep --strict "$beam"
signature=$(codesign -dv --verbose=4 "$beam" 2>&1)
if [[ "$signature" != *"Authority=$identity"* ]]; then
    echo 'Beam must be signed with the Studio Developer ID Application identity' >&2
    exit 2
fi
codesign --force --sign "$identity" --timestamp --options runtime "$app"
codesign --verify --deep --strict "$app"

ditto -c -k --keepParent "$app" "$work/notary.zip"
xcrun notarytool submit "$work/notary.zip" --keychain-profile "$profile" --wait --output-format json > "$work/notary.json"
python3 - "$work/notary.json" <<'PY'
import json
from pathlib import Path
import sys

result = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
status = result.get('status')
submission = result.get('id')
if status != 'Accepted' or not submission:
    raise SystemExit(f'Apple notarization did not accept submission {submission}: {status}')
print(f'Apple notarization accepted submission {submission}')
PY
xcrun stapler staple "$app"
xcrun stapler validate "$app"
