#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Copyright (C) 2026 Drew Robinson
# Check published images as anyone pulling them can: each index digest's cosign signature (keyless, from this
# repository's rebuild workflow on main, in sigstore's transparency log), its SLSA build provenance and its SBOM
# attestation (gh attestation verify). With no digest, the ones images.lock records. Needs cosign and gh (gh wants a
# login, or GH_TOKEN, to read attestations).
#   tools/verify.sh [sha256:... ...]
set -eu
cd "$(dirname "$0")/.."
REPO=ghcr.io/ocean/fm1-firmware-build-image
SOURCE=ocean/fm1-firmware-build-image
WORKFLOW=https://github.com/$SOURCE/.github/workflows/rebuild.yml@refs/heads/main
ISSUER=https://token.actions.githubusercontent.com
command -v cosign >/dev/null 2>&1 || { echo "verify: needs cosign (https://docs.sigstore.dev)"; exit 1; }
command -v gh >/dev/null 2>&1 || { echo "verify: needs gh (https://cli.github.com)"; exit 1; }
[ $# -gt 0 ] || set -- $(awk '!/^#/ && NF { print $3 }' images.lock)
[ $# -gt 0 ] || { echo "verify: nothing to check (images.lock has no image)"; exit 1; }
fail=0
for d in "$@"; do
    ref=$REPO@$d
    if cosign verify --certificate-identity "$WORKFLOW" --certificate-oidc-issuer "$ISSUER" "$ref" >/dev/null 2>&1; then
        echo "verify: $d: signed by $SOURCE's rebuild workflow on main"
    else
        echo "verify: $d: FAILED, no valid cosign signature from $WORKFLOW"; fail=1
    fi
    for p in https://slsa.dev/provenance/v1 https://spdx.dev/Document/v2.3; do
        if gh attestation verify "oci://$ref" --repo "$SOURCE" --signer-workflow "$SOURCE/.github/workflows/rebuild.yml" \
                --predicate-type "$p" >/dev/null 2>&1; then
            echo "verify: $d: attestation $p"
        else
            echo "verify: $d: FAILED, no valid $p attestation from $SOURCE's rebuild workflow"; fail=1
        fi
    done
done
exit $fail
