# SPDX-License-Identifier: MPL-2.0
# Copyright (C) 2026 Drew Robinson
"""Read an image from a public OCI registry anonymously, or push one, with Python's standard library only (no Docker).
  uv run --frozen python -I tools/registry.py REPO REF        prints the index digest and its linux/amd64 manifest digest
  uv run --frozen python -I tools/registry.py push REPO TAR TAG [TAG ...]
                                                             pushes an image tools/build.sh built (an OCI index and its
                                                             images, as apko writes them) exactly as it is, tags it, and
                                                             prints REPO@INDEX-DIGEST
REPO is e.g. ghcr.io/ocean/fm1-firmware-build-image; REF a tag or sha256:... digest. Reading exits 1 when the image
isn't there or not public, 2 on any other failure. Pushing takes REGISTRY_USER and REGISTRY_TOKEN from the environment
(for GHCR, the workflow's actor and GITHUB_TOKEN) and exits 2 on any failure."""
import base64
import hashlib
import json
import os
import sys
import tarfile
import time
import urllib.error
import urllib.parse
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


def push_token(host, name):
    """a pull-and-push token for name, from REGISTRY_USER and REGISTRY_TOKEN"""
    user, secret = os.environ.get("REGISTRY_USER"), os.environ.get("REGISTRY_TOKEN")
    if not user or not secret:
        raise ValueError("pushing needs REGISTRY_USER and REGISTRY_TOKEN")
    basic = base64.b64encode(f"{user}:{secret}".encode()).decode()
    req = urllib.request.Request(f"https://{host}/token?scope=repository:{name}:pull,push&service={host}",
                                 headers={"Authorization": f"Basic {basic}"})
    return json.loads(fetch(req))["token"]


def push(repo, image_tar, tags):
    """every blob and manifest the tar's index reaches, then the index under each tag; returns the index's digest"""
    host, name = repo.split("/", 1)
    auth = {"Authorization": f"Bearer {push_token(host, name)}"}
    base = f"https://{host}/v2/{name}"
    with tarfile.open(image_tar) as t:
        files = {m.name: t.extractfile(m).read() for m in t.getmembers() if m.isfile()}

    def blob(digest, body):
        if sha256_of(body) != digest:
            raise ValueError(f"{image_tar}: {digest} isn't what its bytes hash to")
        try:
            fetch(urllib.request.Request(f"{base}/blobs/{digest}", method="HEAD", headers=auth))
            return                                    # (already there)
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
        start = urllib.request.Request(f"{base}/blobs/uploads/", method="POST", data=b"", headers=auth)
        with urllib.request.urlopen(start, timeout=60) as r:
            location = urllib.parse.urljoin(f"https://{host}/", r.headers["Location"])
        sep = "&" if "?" in location else "?"
        fetch(urllib.request.Request(f"{location}{sep}digest={digest}", method="PUT", data=body,
                                     headers={**auth, "Content-Type": "application/octet-stream"}))

    def put_manifest(ref, body, media_type):
        fetch(urllib.request.Request(f"{base}/manifests/{ref}", method="PUT", data=body,
                                     headers={**auth, "Content-Type": media_type}))

    index_bytes = files["index.json"]
    index = json.loads(index_bytes)
    for desc in index["manifests"]:
        manifest_bytes = files[desc["digest"]]
        manifest = json.loads(manifest_bytes)
        blob(manifest["config"]["digest"], files[manifest["config"]["digest"]])
        for layer in manifest["layers"]:
            blob(layer["digest"], files[layer["digest"].split(":", 1)[1] + ".tar.gz"])
        put_manifest(desc["digest"], manifest_bytes, desc["mediaType"])
    digest = sha256_of(index_bytes)
    for tag in tags:
        put_manifest(tag, index_bytes, index.get("mediaType", INDEX))
        print(f"registry: {repo}:{tag} -> {digest}", file=sys.stderr)
    return digest


def sha256_of(body):
    return "sha256:" + hashlib.sha256(body).hexdigest()


def main():
    if len(sys.argv) >= 5 and sys.argv[1] == "push":
        try:
            print(f"{sys.argv[2]}@{push(sys.argv[2], sys.argv[3], sys.argv[4:])}")
        except (OSError, ValueError, KeyError) as e:
            print(f"registry: pushing {sys.argv[3]} to {sys.argv[2]}: {e}", file=sys.stderr)
            sys.exit(2)
        return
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
