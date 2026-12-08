#!/usr/bin/env bash
# Provision published stable 45.x Electron Linux x64 runtime.
# Source-verified 2026-12-08: https://github.com/electron/electron/releases/tag/v45.6.1
# Preserve official SHA-256, HTTPS-only download and binary version check.
set -euo pipefail

test "$(uname -s):$(uname -m)" = Linux:x86_64
version=45.6.1
archive="electron-v$version-linux-x64.zip"
digest=c0970f342bf3d1483195437015f1bb0d319478f6c3d210d538ed21e4222f6a3c
package="$PWD/node_modules/electron"
test -f "$package/index.js"
test ! -e "$package/dist"
test ! -e "$package/path.txt"

stage=$(mktemp -d "$package/.zx7-electron.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
curl --fail --silent --show-error --location --retry 1 --max-time 120 \
  --proto '=https' --proto-redir '=https' \
  --output "$stage/$archive" "https://github.com/electron/electron/releases/download/v$version/$archive"
printf '%s  %s\n' "$digest" "$stage/$archive" | sha256sum --check --status
unzip -q "$stage/$archive" -d "$stage/dist"
[[ -x "$stage/dist/electron" && ! -L "$stage/dist/electron" ]]
[[ -f "$stage/dist/chrome-sandbox" && ! -L "$stage/dist/chrome-sandbox" ]]
actual=$(cat "$stage/dist/version")
test "${actual#v}" = "$version"
# The pinned npm loader uses the complete contents of path.txt as the name.
printf '%s' electron > "$stage/path.txt"
mv -T -- "$stage/dist" "$package/dist"
mv -T -- "$stage/path.txt" "$package/path.txt"
printf 'Installed checksum-verified Electron %s\n' "$version"
