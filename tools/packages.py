# SPDX-License-Identifier: MPL-2.0
# Copyright (C) 2026 Drew Robinson
"""Write images/VARIANT/PACKAGES.md from a built image (build/VARIANT.tar): every package in it, its version and
licence, and the exact specification of its source. That is the Wolfi recipe (wolfi-dev/os) at the public commit
whose package version and epoch match the package's, which carries Wolfi's patches, and the upstream source the
recipe fetches, with the checksum or commit it pins. With these anyone, us included, can fetch or rebuild the
corresponding source of each package, which README.md's written offer relies on. tools/build.sh runs this on every
build; the record is committed with each published image.
  uv run --frozen python -I tools/packages.py VARIANT
Reads the GitHub API (one call per new package version, GH_TOKEN if set) and raw.githubusercontent.com; each answer
is kept in recipes.json (committed), so a package version always maps to the same recipe commit."""
import io
import json
import os
import re
import sys
import tarfile
import tomllib
import urllib.request
from pathlib import Path

OS = "wolfi-dev/os"
CACHE = Path("recipes.json")                   # (committed: each package version keeps the recipe commit found for it)


def installed(image_tar):
    """the image's apk database (usr/lib/apk/db/installed), as one dict per package"""
    with tarfile.open(image_tar) as outer:
        # Wolfi's packages are apko's layer, the first of the linux/amd64 image (any after it are tools/layer.py's).
        index = json.loads(outer.extractfile("index.json").read())
        amd64 = [m["digest"] for m in index["manifests"] if m["platform"]["architecture"] == "amd64"]
        if len(amd64) != 1:
            raise SystemExit(f"packages: {image_tar}: expected one linux/amd64 image, found {len(amd64)}")
        manifest = json.loads(outer.extractfile(amd64[0]).read())
        layer = outer.extractfile(manifest["layers"][0]["digest"].split(":", 1)[1] + ".tar.gz").read()
    with tarfile.open(fileobj=io.BytesIO(layer), mode="r:gz") as fs:
        db = fs.extractfile("usr/lib/apk/db/installed").read().decode()
    packages = []
    for block in db.strip().split("\n\n"):
        fields = {}
        for line in block.splitlines():
            if len(line) > 2 and line[1] == ":":
                fields.setdefault(line[0], line[2:])
        packages.append(fields)
    return packages


def get(url, api=False):
    headers = {"User-Agent": "fm1-firmware-build-image"}
    if api:
        headers["Accept"] = "application/vnd.github+json"
        if os.environ.get("GH_TOKEN"):
            headers["Authorization"] = f"Bearer {os.environ['GH_TOKEN']}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
        return r.read().decode()


def version_epoch(recipe):
    """the recipe's package version and epoch"""
    head = recipe.split("\npipeline:")[0]
    v = re.search(r'^  version: "?([^"\n#]+?)"?\s*(#.*)?$', head, re.M)
    e = re.search(r"^  epoch: (\d+)", head, re.M)
    return (v.group(1) if v else None), (int(e.group(1)) if e else None)


def sources(recipe, version):
    """what the recipe fetches: (uri, sha256) from fetch steps, (repository, commit) from git-checkout steps"""
    out = []
    for step in re.split(r"\n  - uses: ", recipe)[1:]:
        kind = step.split("\n", 1)[0].strip()
        get_ = lambda k: (re.search(rf"^\s+{k}: (\S+)", step, re.M) or [None, None])[1]
        if kind == "fetch":
            out.append((get_("uri"), get_("expected-sha256") or get_("expected-sha512")))
        elif kind == "git-checkout":
            out.append((get_("repository"), get_("expected-commit")))
    subs = {"${{package.version}}": version}
    return [(re.sub(r"\$\{\{package\.version\}\}", version, u or "?"), s or "?") for u, s in out]


def recipe_for(origin, version, epoch, cache):
    """the public wolfi-dev/os commit whose ORIGIN.yaml has this version and epoch, and that recipe's text"""
    key = f"{origin} {version} {epoch}"
    if key in cache:
        return cache[key]
    found = None
    try:
        commits = json.loads(get(f"https://api.github.com/repos/{OS}/commits?path={origin}.yaml&per_page=40", api=True))
    except OSError as e:
        # GitHub answers 500 for some paths' history (wolfi-baselayout.yaml): try the recipe at the tip of main instead.
        print(f"packages: {origin}: couldn't read {OS}'s history of {origin}.yaml ({e}); trying main", file=sys.stderr)
        try:
            head = json.loads(get(f"https://api.github.com/repos/{OS}/commits/main", api=True))
            commits = [head]
        except OSError as e2:
            print(f"packages: {origin}: couldn't read {OS}'s main either ({e2})", file=sys.stderr)
            return None
    for c in commits:
        text = get(f"https://raw.githubusercontent.com/{OS}/{c['sha']}/{origin}.yaml")
        if version_epoch(text) == (version, epoch):
            found = {"commit": c["sha"], "date": c["commit"]["committer"]["date"][:10], "recipe": text}
            break
    cache[key] = found
    return found


def layer_section(v):
    """PACKAGES.md's lines for what images/VARIANT/layer.toml adds on top of Wolfi's packages, if anything"""
    spec_path = Path("images", v, "layer.toml")
    if not spec_path.exists():
        return []
    spec = tomllib.loads(spec_path.read_text())
    out = ["", "## Not from Wolfi", "",
           f"tools/layer.py adds these on top, each pinned by SHA-256 in images/{v}/layer.toml.", "",
           "| Name | Version | Licence | Source | In the image |", "| --- | --- | --- | --- | --- |"]
    for a in spec.get("archive", []):
        src = f"[{a['repository']} at {a['commit'][:12]}](https://github.com/{a['repository']}/tree/{a['commit']})"
        out.append(f"| {a['name']} | {a['version']} | {a['licence']} | {src} | /{a['dest']} |")
    for f in spec.get("files", []):
        src = f"[{f['repository'].removeprefix('https://')} at {f['commit'][:12]}]({f['repository']}/tree/{f['commit']})"
        out.append(f"| {f['name']} | {f['version']} | {f['licence']} | {src} | /{f['dest']} |")
    out += ["", "The archives, by architecture:", ""]
    for a in spec.get("archive", []):
        out += [f"- `{pin['url']}` (sha256 `{pin['sha256']}`)" for _, pin in sorted(a["arch"].items())]
    return out


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    v = sys.argv[1]
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    rows, specs, missing = [], [], []
    for p in sorted(installed(Path("build") / f"{v}.tar"), key=lambda p: p["P"]):
        origin = p.get("o", p["P"])
        m = re.fullmatch(r"(.+)-r(\d+)", p["V"])
        version, epoch = (m.group(1), int(m.group(2))) if m else (p["V"], None)
        r = recipe_for(origin, version, epoch, cache)
        if r:
            link = f"[{origin}.yaml at {r['commit'][:12]}](https://github.com/{OS}/blob/{r['commit']}/{origin}.yaml)"
            if origin not in [s[0] for s in specs]:
                specs.append((origin, r, sources(r["recipe"], version)))
        else:
            link = f"not found in {OS}'s public history ([{origin}.yaml](https://github.com/{OS}/commits/main/{origin}.yaml))"
            missing.append(p["P"])
        rows.append(f"| {p['P']} | {p['V']} | {p.get('L', 'NOASSERTION')} | {link} |")
    CACHE.write_text(json.dumps({k: c for k, c in sorted(cache.items()) if c}, indent=1) + "\n")
    out = [f"# Packages in :{v}", "",
           "Written by tools/build.sh from the image itself (its apk database). The image this describes is the one",
           f"images.lock records for `{v}`. For each package: its licence, and the Wolfi recipe that built it, at the",
           "public wolfi-dev/os commit whose version and epoch match. Below the table, what each recipe fetches: the",
           "upstream source, pinned by checksum or commit. README.md, \"Licences and source\", has the offer of the",
           "source this specifies.", "",
           "| Package | Version | Licence | Wolfi recipe |", "| --- | --- | --- | --- |", *rows, "",
           "## Upstream sources", ""]
    for origin, r, srcs in specs:
        out.append(f"- **{origin}** (recipe of {r['date']}):")
        out += [f"  - `{u}` ({'sha256 ' if len(s) == 64 else ''}`{s}`)" for u, s in srcs] or ["  - none fetched"]
    out += layer_section(v)
    Path("images", v, "PACKAGES.md").write_text("\n".join(out) + "\n")
    if missing:
        print(f"packages: {v}: no public recipe found for {' '.join(missing)} (PACKAGES.md says so)")


if __name__ == "__main__":
    main()
