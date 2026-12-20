# SPDX-License-Identifier: MPL-2.0
# Copyright (C) 2026 Drew Robinson
"""Add an image's own layer (images/VARIANT/layer.toml) on top of the Wolfi base apko built (build/VARIANT.tar), for
every architecture in it, the same way every time, so the result is reproducible like apko's own images:
  - each archive fetched (into .toolchain/downloads) and checked against its pinned SHA-256, each file against its own;
  - the layer: every entry sorted by path, owned by root, dated by the image's date, a tar compressed by gzip at level
    9 with no name or time in its header (Python's own zlib, so the bytes are the same on every machine);
  - the image's date: the newer of apko's (its newest package) and each archive's release date, so a new toolchain is
    always a new dated tag;
  - each architecture's config (a diff_id and a history entry), manifest (the layer) and the index rewritten in place.
Also adds the layer's contents to apko's SBOM (build/VARIANT-sbom/sbom-ARCH.spdx.json).
  uv run --frozen python -I tools/layer.py VARIANT
Only the standard library."""
import gzip
import hashlib
import io
import json
import lzma
import sys
import tarfile
import time
import tomllib
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ARCH = {"amd64": "x86_64", "arm64": "aarch64"}       # OCI's names -> apko's (and layer.toml's)
DOWNLOADS = Path(".toolchain/downloads")


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def fetch(url, want):
    """the file at url, from .toolchain/downloads when it is there, checked against want (three tries to get it)"""
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    path = DOWNLOADS / url.rsplit("/", 1)[1]
    if not path.exists():
        for wait in (5, 15, None):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "fm1-firmware-build-image"})
                with urllib.request.urlopen(req, timeout=120) as r:
                    path.with_suffix(".part").write_bytes(r.read())
                path.with_suffix(".part").rename(path)
                break
            except OSError as e:
                if wait is None:
                    raise SystemExit(f"layer: couldn't fetch {url}: {e}")
                print(f"layer: {url}: {e}; again in {wait} s", file=sys.stderr)
                time.sleep(wait)
    got = sha256(path.read_bytes())
    if got != want:
        path.unlink()
        raise SystemExit(f"layer: {path.name}: SHA-256 {got}, pinned {want} (removed)")
    return path


def entries(spec, arch):
    """the layer's entries for one architecture: (path, TarInfo, data or None)"""
    out = {}
    for a in spec.get("archive", []):
        pin = a["arch"][arch]
        archive = fetch(pin["url"], pin["sha256"])
        strip = a.get("strip", 0)
        with tarfile.open(fileobj=io.BytesIO(lzma.decompress(archive.read_bytes()))) as t:
            for m in t.getmembers():
                parts = Path(m.name).parts[strip:]
                if not parts:
                    continue
                path = "/".join((a["dest"], *parts))
                data = t.extractfile(m).read() if m.isfile() else None
                if not (m.isfile() or m.isdir() or m.issym()):
                    raise SystemExit(f"layer: {archive.name}: {m.name} is neither a file, a folder nor a symlink")
                out[path] = (m, data)
    for f in spec.get("files", []):
        for rel, want in sorted(f["sha256"].items()):
            data = (Path(f["src"]) / rel).read_bytes()
            if sha256(data) != want:
                raise SystemExit(f"layer: {f['src']}/{rel}: not the pinned file (SHA-256 {sha256(data)})")
            info = tarfile.TarInfo(rel)
            info.type, info.mode = tarfile.REGTYPE, 0o644
            out[f"{f['dest']}/{rel}"] = (info, data)
    # every folder on the way, as its own entry
    for path in list(out):
        parts = path.split("/")
        for i in range(1, len(parts)):
            d = "/".join(parts[:i])
            if d not in out:
                info = tarfile.TarInfo(d)
                info.type, info.mode = tarfile.DIRTYPE, 0o755
                out[d] = (info, None)
    return out


def layer_bytes(spec, arch, mtime):
    """the layer for one architecture: (gzip bytes, the uncompressed tar's SHA-256)"""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.GNU_FORMAT) as t:
        for path, (m, data) in sorted(entries(spec, arch).items()):
            info = tarfile.TarInfo(path + "/" if m.isdir() else path)
            info.type = m.type
            info.mode = m.mode & 0o7777 if not m.isdir() else 0o755
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            info.mtime = mtime
            if m.issym():
                info.linkname = m.linkname
            if data is not None:
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
            else:
                t.addfile(info)
    tar = raw.getvalue()
    return gzip.compress(tar, compresslevel=9, mtime=0), sha256(tar)


def dump(obj):
    return json.dumps(obj, separators=(",", ":")).encode()


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    v = sys.argv[1]
    spec = tomllib.loads(Path("images", v, "layer.toml").read_text())
    image = Path("build", f"{v}.tar")
    with tarfile.open(image) as t:
        files = {m.name: t.extractfile(m).read() for m in t.getmembers() if m.isfile()}
    index = json.loads(files["index.json"])
    created = index["annotations"]["org.opencontainers.image.created"]
    for a in spec.get("archive", []):
        created = max(created, a["date"] + "T00:00:00Z")
    mtime = int(datetime.fromisoformat(created.replace("Z", "+00:00")).replace(tzinfo=timezone.utc).timestamp())
    index["annotations"]["org.opencontainers.image.created"] = created
    docker = []
    for desc in index["manifests"]:
        arch = ARCH[desc["platform"]["architecture"]]
        old_digest = desc["digest"]
        manifest = json.loads(files[desc["digest"]])
        config = json.loads(files[manifest["config"]["digest"]])
        gz, diff_id = layer_bytes(spec, arch, mtime)
        layer = f"sha256:{sha256(gz)}"
        files[f"{sha256(gz)}.tar.gz"] = gz
        config["created"] = created
        config["rootfs"]["diff_ids"].append(f"sha256:{diff_id}")
        config["history"].append({"author": "tools/layer.py", "created": created, "created_by": f"images/{v}/layer.toml",
                                  "comment": ", ".join(f"{x['name']} {x['version']}" for x in
                                                       [*spec.get("archive", []), *spec.get("files", [])])})
        if "Labels" in config.get("config", {}):
            config["config"]["Labels"]["org.opencontainers.image.created"] = created
        cb = dump(config)
        files[f"sha256:{sha256(cb)}"] = cb
        manifest["config"].update(digest=f"sha256:{sha256(cb)}", size=len(cb))
        manifest["layers"].append({"mediaType": "application/vnd.oci.image.layer.v1.tar+gzip", "size": len(gz),
                                   "digest": layer})
        if "annotations" in manifest:
            manifest["annotations"]["org.opencontainers.image.created"] = created
        mb = dump(manifest)
        files[f"sha256:{sha256(mb)}"] = mb
        desc.update(digest=f"sha256:{sha256(mb)}", size=len(mb))
        docker.append({"Config": f"sha256:{sha256(cb)}", "RepoTags": [f"fm1-firmware-build-image:{v}-{desc['platform']['architecture']}"],
                       "Layers": [l["digest"].split(":", 1)[1] + ".tar.gz" for l in manifest["layers"]]})
        add_to_sbom(Path("build", f"{v}-sbom", f"sbom-{arch}.spdx.json"), spec, arch, old_digest, desc["digest"])
    files["index.json"] = dump(index)
    files["manifest.json"] = dump(docker)
    # only what the new index reaches: the old configs and manifests go
    keep = {"index.json", "manifest.json"}
    for desc in index["manifests"]:
        m = json.loads(files[desc["digest"]])
        keep |= {desc["digest"], m["config"]["digest"], *(l["digest"].split(":", 1)[1] + ".tar.gz" for l in m["layers"])}
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.GNU_FORMAT) as t:
        for name in sorted(keep):
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(files[name]), 0o644
            t.addfile(info, io.BytesIO(files[name]))
    image.write_bytes(out.getvalue())


def add_to_sbom(path, spec, arch, old_digest, new_digest):
    """the layer's contents as SPDX packages in apko's SBOM, each contained by the image's own package, and the image
    named by its new manifest digest rather than apko's"""
    if not path.exists():
        return
    old_hex, new_hex = old_digest.split(":", 1)[1], new_digest.split(":", 1)[1]
    doc = json.loads(path.read_text().replace(old_hex, new_hex))
    root = doc["documentDescribes"][0] if doc.get("documentDescribes") else doc["packages"][0]["SPDXID"]
    for x in [*spec.get("archive", []), *spec.get("files", [])]:
        sid = f"SPDXRef-Package-{x['name']}-{x['version']}".replace(".", "-")
        if any(p["SPDXID"] == sid for p in doc["packages"]):
            continue
        src = (x["arch"][arch]["url"] if "arch" in x else f"{x['repository']}/tree/{x['commit']}")
        doc["packages"].append({"SPDXID": sid, "name": x["name"], "versionInfo": x["version"],
                                "licenseDeclared": x["licence"], "licenseConcluded": "NOASSERTION",
                                "downloadLocation": src, "copyrightText": "NOASSERTION",
                                "supplier": "NOASSERTION", "filesAnalyzed": False,
                                **({"checksums": [{"algorithm": "SHA256", "checksumValue": x["arch"][arch]["sha256"]}]}
                                   if "arch" in x else {})})
        doc.setdefault("relationships", []).append({"spdxElementId": root, "relationshipType": "CONTAINS",
                                                    "relatedSpdxElement": sid})
    path.write_text(json.dumps(doc, indent=2) + "\n")


if __name__ == "__main__":
    main()
