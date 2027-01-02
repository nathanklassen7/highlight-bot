#!/bin/bash
set -euo pipefail
revision=d0c4ae548aef696293ad268bbf179b992656865e
bin="$PWD/.runtime/bin"
mkdir -p "$bin"
if [[ -x "$bin/jack_capture" && $(cat "$bin/revision" 2>/dev/null) == "$revision" ]] &&
    ldd "$bin/jack_capture" | grep -q 'liblo.so'; then
    exit 0
fi
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
git -C "$tmp" init -q
git -C "$tmp" fetch --depth=1 https://github.com/kmatheussen/jack_capture.git "$revision"
git -C "$tmp" checkout -q --detach "$revision"
make -C "$tmp"
ldd "$tmp/jack_capture" | grep 'liblo.so'
install -m 755 "$tmp/jack_capture" "$bin/jack_capture.new"
mv "$bin/jack_capture.new" "$bin/jack_capture"
echo "$revision" > "$bin/revision"
