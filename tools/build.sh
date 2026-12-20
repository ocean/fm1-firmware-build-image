#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Copyright (C) 2026 Drew Robinson
# Build the images (images/*/apko.yaml) with apko from the Wolfi packages each apko.lock.json pins, into
# build/VARIANT.tar, with each image's SBOM in build/VARIANT-sbom/. The same lock always makes the same image, byte for
# byte: apko dates an image by its newest package, and --vcs=false keeps the commit out of it. So each build is checked
# against what images.lock says is published, and that against the registry. Each build also rewrites
# images/VARIANT/PACKAGES.md: every package, its licence and the exact source it was built from.
#   tools/build.sh [VARIANT ...]                      build, and check each is the published image
#   tools/build.sh --update [VARIANT ...]             first re-resolve each lock to Wolfi's newest packages
#   tools/build.sh [--update] --publish [VARIANT ...] push each (docker login to the registry first) as :VARIANT and
#                                                     :VARIANT-YYYYMMDD (its date), and record it in images.lock
# With no VARIANT, every folder in images/.
set -eu
cd "$(dirname "$0")/.."
# Python through uv only: the interpreter pyproject.toml pins (uv.lock), isolated; tools/*.py use only the standard
# library, so nothing is installed for them.
command -v uv >/dev/null 2>&1 || { echo "build: needs uv (https://docs.astral.sh/uv/)"; exit 1; }
PY="uv run --frozen --quiet python -I"
REPO=ghcr.io/ocean/fm1-firmware-build-image
APKO=.toolchain/bin/apko
UPDATE=0 PUBLISH=0 VARIANTS=
for a in "$@"; do
    case "$a" in
        --update) UPDATE=1 ;;
        --publish) PUBLISH=1 ;;
        -*) echo "usage: tools/build.sh [--update] [--publish] [VARIANT ...]"; exit 2 ;;
        *) [ -f "images/$a/apko.yaml" ] || { echo "build: no images/$a/apko.yaml"; exit 2; }; VARIANTS="$VARIANTS $a" ;;
    esac
done
[ -n "$VARIANTS" ] || VARIANTS=$(cd images && for d in */; do printf ' %s' "${d%/}"; done)
[ -x $APKO ] || { echo "build: no apko (tools/setup.sh)"; exit 1; }
unset SOURCE_DATE_EPOCH                             # (a set one would date the image by it, not by its packages)
mkdir -p build
fail=0

packages() { $PY -c 'import json, sys
for p in json.load(open(sys.argv[1]))["contents"]["packages"]: print("    " + p["name"], p["version"])' "$1"; }

# A tar's index: "MANIFEST DATE" (the linux/amd64 manifest's digest, the image's date YYYYMMDD).
tar_info() { tar -xOf "$1" index.json | $PY -c 'import json, sys
i = json.load(sys.stdin)
print(i["manifests"][0]["digest"], i["annotations"]["org.opencontainers.image.created"][:10].replace("-", ""))'; }

# images.lock's line for VARIANT: "DATE INDEX MANIFEST [LAYER]", or nothing.
recorded() { awk -v v="$1" '$1 == v { print $2, $3, $4, $5 }' images.lock 2>/dev/null; }

# The SHA-256 of images/VARIANT/layer.toml, or nothing for an image that is only apko's.
layer_hash() { [ -f "images/$1/layer.toml" ] && $PY -c 'import hashlib, sys
print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest())' "images/$1/layer.toml" || true; }

record() {                                          # VARIANT DATE INDEX MANIFEST [LAYER]
    $PY - "$@" <<'PY'
import sys
from pathlib import Path
v, date, index, manifest, *layer = sys.argv[1:]
p = Path("images.lock")
head = ("# SPDX-License-Identifier: MPL-2.0\n"
        "# The published images: tools/build.sh --publish writes a line for each; tools/build.sh checks every build\n"
        "# against its line, and the line against the registry. Pull by the index digest. An image with a layer of its\n"
        "# own (images/VARIANT/layer.toml) also records that file's SHA-256: a change to it makes a new image.\n"
        "# variant      date      index digest                                                             linux/amd64 manifest digest  [layer.toml]\n")
lines = [l for l in (p.read_text().splitlines() if p.exists() else []) if l and not l.startswith("#")]
lines = [l for l in lines if l.split()[0] != v] + [f"{v:<14}{date}  {index}  {manifest}" + "".join(f"  {h}" for h in layer if h)]
p.write_text(head + "\n".join(sorted(lines)) + "\n")
PY
}

for v in $VARIANTS; do
    cfg=images/$v/apko.yaml lock=images/$v/apko.lock.json
    if [ $UPDATE = 1 ]; then
        old=$( [ -f "$lock" ] && packages "$lock" || true)
        $APKO lock "$cfg" --output "$lock" >/dev/null 2>&1 || { echo "build: $v: FAILED, apko lock"; exit 1; }
        now=$(packages "$lock")
        if [ "$old" = "$now" ]; then
            echo "build: $v: Wolfi has no newer packages"
        else
            echo "build: $v: newer packages:"
            echo "$now" | grep -vxF "$old" || true
        fi
    fi
    rm -rf "build/$v-sbom" && mkdir -p "build/$v-sbom"
    $APKO build --vcs=false --lockfile "$lock" --sbom-path "build/$v-sbom" "$cfg" "fm1-firmware-build-image:$v" \
        "build/$v.tar" > "build/$v.log" 2>&1 || { echo "build: $v: FAILED, apko build (build/$v.log)"; exit 1; }
    # An image with a layer of its own (images/VARIANT/layer.toml: the :llvm image's toolchain) gets it on top.
    if [ -f "images/$v/layer.toml" ]; then
        $PY tools/layer.py "$v" >> "build/$v.log" 2>&1 || { echo "build: $v: FAILED, its layer (build/$v.log)"; exit 1; }
    fi
    set -- $(tar_info "build/$v.tar")
    built=$1 date=$2
    $PY tools/packages.py "$v" || { echo "build: $v: FAILED, the package list (tools/packages.py)"; exit 1; }

    if [ $PUBLISH = 1 ]; then
        # A dated tag already there must already be this image: a dated tag never moves.
        if dated=$($PY tools/registry.py "$REPO" "$v-$date" 2>/dev/null); then
            [ "${dated#* }" = "$built" ] || { echo "build: $v: FAILED, $REPO:$v-$date is already another image"; exit 1; }
        fi
        # apko publishes its own images; one with a layer of its own is pushed as built (tools/registry.py push).
        if [ -f "images/$v/layer.toml" ]; then
            ref=$($PY tools/registry.py push "$REPO" "build/$v.tar" "$v" "$v-$date" 2>>"build/$v.log" | tail -1)
        else
            ref=$($APKO publish --vcs=false --lockfile "$lock" --sbom=false "$cfg" "$REPO:$v" "$REPO:$v-$date" \
                2>>"build/$v.log" | tail -1)
        fi
        index=${ref##*@}
        case "$index" in sha256:????????????????????????????????????????????????????????????????) ;;
            *) echo "build: $v: FAILED, apko publish printed no digest (build/$v.log)"; exit 1 ;; esac
        record "$v" "$date" "$index" "$built" "$(layer_hash "$v")"
        echo "build: $v: published $REPO@$index (:$v, :$v-$date)"
    fi

    set -- $(recorded "$v")
    if [ $# = 0 ]; then
        echo "build: $v: $built ($date), not published yet"
        continue
    fi
    rdate=$1 rindex=$2 rmanifest=$3 rlayer=${4:-}
    # The registry's image at the recorded index digest must be the recorded manifest.
    if ! reg=$($PY tools/registry.py "$REPO" "$rindex"); then
        echo "build: $v: FAILED, couldn't read $REPO@$rindex"; fail=1; continue
    fi
    [ "${reg#* }" = "$rmanifest" ] ||
        { echo "build: $v: FAILED, the registry's $rindex is ${reg#* }, images.lock says $rmanifest"; fail=1; continue; }
    if [ "$built" = "$rmanifest" ]; then
        echo "build: $v: build/$v.tar is the published image, byte for byte ($REPO@$rindex, $rdate)"
    elif [ $UPDATE = 1 ]; then
        echo "build: $v: the newer packages make a new image ($built, $date): --publish takes it"
    elif [ "$(layer_hash "$v")" != "$rlayer" ]; then
        echo "build: $v: images/$v/layer.toml has changed, so a new image ($built, $date): --publish takes it"
    else
        echo "build: $v: FAILED, this build ($built) isn't the published image ($rmanifest)"; fail=1
    fi
done
exit $fail
