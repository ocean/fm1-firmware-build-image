# SPDX-License-Identifier: MPL-2.0
# Copyright (C) 2026 Drew Robinson
"""Read an image from a public OCI registry anonymously, with Python's standard library only (no Docker).
  uv run --frozen python -I tools/registry.py REPO REF        prints the index digest and its linux/amd64 manifest digest
REPO is e.g. ghcr.io/ocean/fm1-firmware-build-image; REF a tag or sha256:... digest. Exits 1 when the image isn't
there or not public, 2 on any other failure."""
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request

INDEX = "application/vnd.oci.image.index.v1+json"
MANIFEST = "application/vnd.oci.image.manifest.v1+json"


def fetch(req):
    """a request's body, tried three times over 7 s when the network or the registry fails for a moment (a 5xx, a
    429, a reset); a 4xx answers at once, since it won't change"""
    for wait in (1, 2, 4, None):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if wait is None or (e.code < 500 and e.code != 429):
                raise
        except OSError:
            if wait is None:
                raise
        print(f"registry: {getattr(req, 'full_url', req)}: retrying in {wait} s", file=sys.stderr)
        time.sleep(wait)


def token(host, name):
    """an anonymous pull token (GHCR and Docker Hub both hand one out for public images)"""
    url = f"https://{host}/token?scope=repository:{name}:pull&service={host}"
    return json.loads(fetch(url))["token"]


def manifest(repo, ref):
    """the raw manifest (index or image) at ref, and its digest: the SHA-256 of the bytes the registry sent"""
    host, name = repo.split("/", 1)
    req = urllib.request.Request(f"https://{host}/v2/{name}/manifests/{ref}",
                                 headers={"Accept": f"{INDEX}, {MANIFEST}",
                                          "Authorization": f"Bearer {token(host, name)}"})
    body = fetch(req)
    digest = "sha256:" + hashlib.sha256(body).hexdigest()
    if ref.startswith("sha256:") and ref != digest:
        raise ValueError(f"the registry sent {digest} for {ref}")
    return json.loads(body), digest


def amd64(index):
    """the linux/amd64 image manifest's digest in an index"""
    for m in index.get("manifests", []):
        if m.get("platform", {}).get("architecture") == "amd64" and m["platform"].get("os") == "linux":
            return m["digest"]
    raise ValueError("no linux/amd64 image in the index")


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    try:
        index, digest = manifest(sys.argv[1], sys.argv[2])
        print(digest, amd64(index))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404):           # (GHCR answers 403 for a package that doesn't exist, as for a private one)
            print(f"registry: {sys.argv[1]}:{sys.argv[2]} is not there, or not public (HTTP {e.code})", file=sys.stderr)
            sys.exit(1)
        print(f"registry: {sys.argv[1]}:{sys.argv[2]}: HTTP {e.code}", file=sys.stderr)
        sys.exit(2)
    except (OSError, ValueError, KeyError) as e:
        print(f"registry: {sys.argv[1]}:{sys.argv[2]}: {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
