#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Copyright (C) 2026 Drew Robinson
# Fetch the pinned tools into .toolchain/bin: apko and osv-scanner, each checked against tools/toolchain.lock before
# it is unpacked; a mismatch stops the script. Also checks keys/wolfi-signing.rsa.pub against its pin. A tool already
# at its pinned hash is kept.
#   tools/setup.sh
set -eu
cd "$(dirname "$0")/.."
TC=.toolchain
DL=$TC/downloads
mkdir -p "$DL" "$TC/bin"

case "$(uname -s)-$(uname -m)" in
    Darwin-arm64) PLATFORM=darwin-arm64 ;;
    Linux-x86_64) PLATFORM=linux-x64 ;;
    *) echo "setup: no pins for $(uname -s) $(uname -m) (tools/toolchain.lock)"; exit 1 ;;
esac

die() { echo "setup: $*" >&2; exit 1; }

# The lock line for NAME on this platform ("any" matches every platform): version, hash, url.
pin() {
    awk -v n="$1" -v p="$PLATFORM" '$1 == n && ($2 == p || $2 == "any") { print $3, $4, $5; found = 1; exit }
        END { if (!found) exit 1 }' tools/toolchain.lock || die "no $1 for $PLATFORM in tools/toolchain.lock"
}

sha256() { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }

# Download URL into $DL once, over HTTPS only, and check it against the pinned hash (also when cached). Prints the
# file's path.
fetch() {
    url=$1 want=$2 file=$DL/$(basename "$1")
    if [ ! -f "$file" ]; then
        curl --proto '=https' --tlsv1.2 -fsSL --retry 3 -o "$file.part" "$url"
        mv "$file.part" "$file"
    fi
    got=$(sha256 "$file")
    [ "$got" = "$want" ] || { rm -f "$file"; die "$(basename "$file"): SHA-256 $got, pinned $want (removed; not used)"; }
    echo "$file"
}

current() { [ "$(cat "$TC/bin/$1.pin" 2>/dev/null)" = "$2" ]; }

set -- $(pin wolfi-key)
[ "$(sha256 keys/wolfi-signing.rsa.pub)" = "$2" ] || die "keys/wolfi-signing.rsa.pub is not the pinned key"

# apko: an archive holding a folder with the binary; only the binary is kept.
set -- $(pin apko)
if ! current apko "$2"; then
    file=$(fetch "$3" "$2") || exit 1
    tar -xzf "$file" -C "$TC/bin" --strip-components 1 "$(tar -tzf "$file" | grep '/apko$')"
    chmod 755 "$TC/bin/apko"
    echo "$2" > "$TC/bin/apko.pin"
fi
"$TC/bin/apko" version 2>/dev/null | grep -q "v$1\$" || die "$TC/bin/apko doesn't run, or isn't $1"

# osv-scanner: the binary itself.
set -- $(pin osv-scanner)
if ! current osv-scanner "$2"; then
    file=$(fetch "$3" "$2") || exit 1
    cp "$file" "$TC/bin/osv-scanner"
    chmod 755 "$TC/bin/osv-scanner"
    echo "$2" > "$TC/bin/osv-scanner.pin"
fi
"$TC/bin/osv-scanner" --version 2>/dev/null | grep -q "$1" || die "$TC/bin/osv-scanner doesn't run, or isn't $1"

echo "setup: apko and osv-scanner in $TC/bin"
