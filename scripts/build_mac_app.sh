#!/bin/bash
# Build native macOS double-clickable App bundle: "Ink & Systems.app"
# Usage:
#   bash scripts/build_mac_app.sh
#   bash scripts/build_mac_app.sh --install-desktop   # also copy to ~/Desktop

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
APP_NAME="Ink & Systems.app"
APP_DIR="${PROJECT_DIR}/${APP_NAME}"
STUDIO_PORT="${INK_STUDIO_PORT:-8787}"

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT

BASE_PNG="${TMP_DIR}/AppIcon-1024.png"
ICONSET_DIR="${TMP_DIR}/AppIcon.iconset"
mkdir -p "${ICONSET_DIR}"

echo "[1/4] Rendering 1024x1024 Retina icon..."
swift "${PROJECT_DIR}/scripts/generate_icon.swift" "${BASE_PNG}"

# Save a preview copy inside static/images so user/docs can reference it too
cp "${BASE_PNG}" "${PROJECT_DIR}/static/images/app-icon.png"

echo "[2/4] Generating multi-resolution macOS .icns icon..."
sips -z 16 16     "${BASE_PNG}" --out "${ICONSET_DIR}/icon_16.png" >/dev/null
sips -z 32 32     "${BASE_PNG}" --out "${ICONSET_DIR}/icon_32.png" >/dev/null
sips -z 64 64     "${BASE_PNG}" --out "${ICONSET_DIR}/icon_64.png" >/dev/null
sips -z 128 128   "${BASE_PNG}" --out "${ICONSET_DIR}/icon_128.png" >/dev/null
sips -z 256 256   "${BASE_PNG}" --out "${ICONSET_DIR}/icon_256.png" >/dev/null
sips -z 512 512   "${BASE_PNG}" --out "${ICONSET_DIR}/icon_512.png" >/dev/null
cp "${BASE_PNG}"  "${ICONSET_DIR}/icon_1024.png"

echo "[3/4] Assembling ${APP_NAME} bundle..."
rm -rf "${APP_DIR}"
mkdir -p "${APP_DIR}/Contents/MacOS" "${APP_DIR}/Contents/Resources"

/usr/bin/python3 - "${ICONSET_DIR}" "${APP_DIR}/Contents/Resources/AppIcon.icns" <<'PY'
import struct, sys
from pathlib import Path

iconset = Path(sys.argv[1])
out_icns = Path(sys.argv[2])

# Standard modern macOS PNG-backed ICNS chunk types
entries = [
    (b"icp4", "icon_16.png"),    # 16x16
    (b"icp5", "icon_32.png"),    # 32x32
    (b"ic11", "icon_32.png"),    # 16x16@2x
    (b"icp6", "icon_64.png"),    # 64x64
    (b"ic12", "icon_64.png"),    # 32x32@2x
    (b"ic07", "icon_128.png"),   # 128x128
    (b"ic13", "icon_256.png"),   # 128x128@2x
    (b"ic08", "icon_256.png"),   # 256x256
    (b"ic14", "icon_512.png"),   # 256x256@2x
    (b"ic09", "icon_512.png"),   # 512x512
    (b"ic10", "icon_1024.png"),  # 512x512@2x (1024x1024)
]

chunks = bytearray()
for tag, fname in entries:
    data = (iconset / fname).read_bytes()
    chunks += tag + struct.pack(">I", len(data) + 8) + data

header = b"icns" + struct.pack(">I", len(chunks) + 8)
out_icns.write_bytes(header + chunks)
PY

cat > "${APP_DIR}/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleName</key>
    <string>Ink &amp; Systems</string>
    <key>CFBundleDisplayName</key>
    <string>Ink &amp; Systems</string>
    <key>CFBundleIdentifier</key>
    <string>local.wangsujia.inkandsystems.studio</string>
    <key>CFBundleVersion</key>
    <string>1.0.0</string>
    <key>CFBundleShortVersionString</key>
    <string>1.0</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleExecutable</key>
    <string>InkAndSystems</string>
    <key>CFBundleIconFile</key>
    <string>AppIcon</string>
    <key>InkProjectDir</key>
    <string>${PROJECT_DIR}</string>
    <key>InkStudioPort</key>
    <string>${STUDIO_PORT}</string>
    <key>LSMinimumSystemVersion</key>
    <string>12.0</string>
    <key>NSHighResolutionCapable</key>
    <true/>
</dict>
</plist>
PLIST

echo "      Compiling native $(uname -m) Mach-O launcher binary..."
swiftc -O \
    -framework AppKit \
    -framework Foundation \
    "${PROJECT_DIR}/scripts/launcher.swift" \
    -o "${APP_DIR}/Contents/MacOS/InkAndSystems"

chmod +x "${APP_DIR}/Contents/MacOS/InkAndSystems"
# Ad-hoc sign so macOS LaunchServices & Gatekeeper run it smoothly locally
codesign --force --deep --sign - "${APP_DIR}" >/dev/null 2>&1 || true
# Refresh Finder icon cache timestamp
touch "${APP_DIR}"

echo "[4/4] Done! Created macOS App bundle:"
echo "      ${APP_DIR}"

if [ "${1:-}" = "--install-desktop" ]; then
    rm -rf "${HOME}/Desktop/${APP_NAME}"
    cp -R "${APP_DIR}" "${HOME}/Desktop/${APP_NAME}"
    touch "${HOME}/Desktop/${APP_NAME}"
    echo "      Copied to ${HOME}/Desktop/${APP_NAME}"
fi
