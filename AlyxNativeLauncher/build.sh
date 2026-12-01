#!/bin/bash
set -eu
project=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
python3 "$project/prepare-resources.py"
staging=$(mktemp -d /tmp/alyx-launcher-build.XXXXXX)
trap 'rm -rf "$staging"' EXIT
app="$staging/Alyx Native.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
clang -arch arm64 -fobjc-arc -fblocks -O2 -mmacosx-version-min=14.2 -framework Cocoa  "$project/Sources/main.m" -o "$app/Contents/MacOS/AlyxNative"
ditto --norsrc --noextattr "$project/Resources" "$app/Contents/Resources"
python3 - "$app" <<'PY'
import plistlib,sys
from pathlib import Path
app=Path(sys.argv[1])
info={
 'CFBundleName':'Alyx Native',
 'CFBundleDisplayName':'Alyx Native',
 'CFBundleIdentifier':'com.armax.alyx-native-launcher',
 'CFBundleVersion':'2',
 'CFBundleShortVersionString':'1.0.1',
 'CFBundlePackageType':'APPL',
 'CFBundleExecutable':'AlyxNative',
 'CFBundleIconFile':'AppIcon',
 'LSMinimumSystemVersion':'14.2',
 'NSHighResolutionCapable':True,
 'NSRequiresAquaSystemAppearance':False,
}
(app/'Contents/Info.plist').write_bytes(plistlib.dumps(info))
import shutil
for path in list((app/'Contents/Resources').rglob('__pycache__')):
    shutil.rmtree(path)
for path in (app/'Contents/Resources').rglob('.DS_Store'):
    path.unlink()
PY
# Sign nested native code before the outer bundle.
find "$app/Contents/Resources/package/runtime" -type f -print0 | while IFS= read -r -d '' item; do
 if file -b "$item" | grep -q 'Mach-O'; then
  codesign --force --sign - "$item" >/dev/null 2>&1
 fi
done
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
mkdir -p "$project/dist"
ditto -c -k --norsrc --noextattr --keepParent "$app" "$project/dist/Alyx-Native-1.0.1.zip"
rm -rf "$project/dist/Alyx Native.app"
ditto --norsrc --noextattr "$app" "$project/dist/Alyx Native.app"
# Finder may restore its folder metadata when replacing an app at the same path.
xattr -drs com.apple.FinderInfo "$project/dist/Alyx Native.app" 2>/dev/null || true
xattr -drs com.apple.ResourceFork "$project/dist/Alyx Native.app" 2>/dev/null || true
codesign --verify --deep --strict "$project/dist/Alyx Native.app"
printf '%s\n' "$project/dist/Alyx Native.app"
