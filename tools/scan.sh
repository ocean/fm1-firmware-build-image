#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Copyright (C) 2026 Drew Robinson
# Scan each built image (build/VARIANT.tar, from tools/build.sh) with osv-scanner against the OSV database. Findings
# accepted for a while, each with a reason and an expiry, are in images/VARIANT/accepted.toml; any other finding fails
# the scan, and so does an accepted one past its expiry. Accepted ids the image no longer has are reported, and with
# --prune removed from the list. Reports (JSON) in build/osv/.
# With --baseline DIR (DIR/VARIANT-all.json: an earlier scan of the published image), a finding the published image has
# too is no regression: it is reported, and listed in build/osv/attention.txt for a decision, but fails nothing. So a
# rebuild that fixes some findings is never held back by one Wolfi hasn't fixed yet (.github/workflows/rebuild.yml).
#   tools/scan.sh [--prune] [--baseline DIR] [VARIANT ...]          (default: every folder in images/)
set -u
cd "$(dirname "$0")/.."
# Python through uv only: the interpreter pyproject.toml pins (uv.lock), isolated; tools/*.py use only the standard
# library, so nothing is installed for them.
command -v uv >/dev/null 2>&1 || { echo "scan: needs uv (https://docs.astral.sh/uv/)"; exit 1; }
PY="uv run --frozen --quiet python -I"
OSV=.toolchain/bin/osv-scanner
[ -x $OSV ] || { echo "scan: no osv-scanner (tools/setup.sh)"; exit 1; }
PRUNE=0 BASELINE= VARIANTS=
while [ $# -gt 0 ]; do
    case "$1" in
        --prune) PRUNE=1 ;;
        --baseline) [ $# -ge 2 ] || { echo "scan: --baseline needs a folder"; exit 2; }; BASELINE=$2; shift ;;
        -*) echo "usage: tools/scan.sh [--prune] [--baseline DIR] [VARIANT ...]"; exit 2 ;;
        *) VARIANTS="$VARIANTS $1" ;;
    esac
    shift
done
[ -n "$VARIANTS" ] || VARIANTS=$(cd images && for d in */; do printf ' %s' "${d%/}"; done)
mkdir -p build/osv
: > build/osv/attention.txt
fail=0

for v in $VARIANTS; do
    tar=build/$v.tar accepted=images/$v/accepted.toml
    [ -f "$tar" ] || { echo "scan: $v: FAILED, no $tar (tools/build.sh $v)"; fail=1; continue; }
    # osv-scanner reads one image per archive: of a multi-architecture image, the linux/amd64 one (every architecture
    # is built from the same lock, so has the same packages).
    if [ "$(tar -xOf "$tar" manifest.json | $PY -c 'import json, sys; print(len(json.load(sys.stdin)))')" != 1 ]; then
        $PY - "$tar" "build/osv/$v-amd64.tar" <<'PY' || { echo "scan: $v: FAILED, its linux/amd64 image"; fail=1; continue; }
import io, json, sys, tarfile
src, dst = sys.argv[1:]
with tarfile.open(src) as t:
    entry = [e for e in json.load(t.extractfile("manifest.json")) if e["RepoTags"][0].endswith("-amd64")]
    if len(entry) != 1:
        sys.exit(f"scan: {src}: no single linux/amd64 image")
    names = ["manifest.json", entry[0]["Config"], *entry[0]["Layers"]]
    data = {n: (json.dumps(entry).encode() if n == "manifest.json" else t.extractfile(n).read()) for n in names}
with tarfile.open(dst, "w") as out:
    for n in names:
        info = tarfile.TarInfo(n)
        info.size = len(data[n])
        out.addfile(info, io.BytesIO(data[n]))
PY
        tar=build/osv/$v-amd64.tar
    fi
    # Once with the accepted list (what fails), once without it (what the image has, to find ids that can go).
    "$OSV" scan image --archive "$tar" --config "$accepted" --format json --all-packages > "build/osv/$v.json" \
        2> "build/osv/$v.log"
    "$OSV" scan image --archive "$tar" --format json --all-packages > "build/osv/$v-all.json" 2>> "build/osv/$v.log"
    $PY - "$v" "build/osv/$v.json" "build/osv/$v-all.json" "$accepted" "$PRUNE" "${BASELINE:+$BASELINE/$v-all.json}" \
        <<'PY' || fail=1
import json, re, sys
v, report, report_all, accepted_file, prune, baseline = sys.argv[1:]
def load(path):
    try:
        return json.load(open(path)).get("results") or []
    except (OSError, ValueError):
        sys.exit(f"scan: {v}: FAILED, no report (build/osv/{v}.log)")
results, results_all = load(report), load(report_all)
packages = [p for r in results_all for p in r["packages"]]
if not packages:
    sys.exit(f"scan: {v}: FAILED, no packages seen (build/osv/{v}.log)")
found = sorted({(x["id"], p["package"]["name"], p["package"].get("version", "?"))
                for r in results for p in r["packages"] for x in p.get("vulnerabilities", [])})
have = {x["id"] for p in packages for x in p.get("vulnerabilities", [])}
text = open(accepted_file).read()
gone = [i for i in re.findall(r'^id = "([^"]+)"', text, re.M) if i not in have]
if gone and prune == "1":
    for i in gone:
        text, n = re.subn(r'\[\[IgnoredVulns\]\]\nid = "' + re.escape(i) + r'"\n(?:[a-zA-Z]+ = .*\n)*\n?', "", text)
        if n != 1:
            sys.exit(f"scan: {v}: FAILED, couldn't remove {i} from {accepted_file}")
    open(accepted_file, "w").write(text.rstrip("\n") + "\n")
    print(f"scan: {v}: {len(gone)} accepted ids no longer found, removed from {accepted_file}: {' '.join(gone)}")
elif gone:
    print(f"scan: {v}: {len(gone)} accepted ids no longer found, can go from {accepted_file}: {' '.join(gone)}")
# With a baseline: findings the published image has too are carried over, not new (a decision, not a regression).
before = set()
if baseline:
    try:
        before = {x["id"] for r in (json.load(open(baseline)).get("results") or []) for p in r["packages"]
                  for x in p.get("vulnerabilities", [])}
    except (OSError, ValueError):
        sys.exit(f"scan: {v}: FAILED, no baseline scan ({baseline})")
carried = [f for f in found if f[0] in before]
new = [f for f in found if f[0] not in before]
if carried:
    print(f"scan: {v}: {len(carried)} findings not accepted, but the published image has them too (no regression):")
    with open("build/osv/attention.txt", "a") as a:
        for f in carried:
            print("    %s  %s %s" % f)
            a.write("%s  %s  %s %s\n" % (v, *f))
if new:
    print(f"scan: {v}: {len(new)} FINDINGS in {len(packages)} packages (build/osv/{v}.json):")
    for f in new:
        print("    %s  %s %s" % f)
    sys.exit(1)
if carried:
    sys.exit(0)
print(f"scan: {v}: {len(packages)} packages, {len(have)} known vulnerabilities, all accepted" if have else
      f"scan: {v}: {len(packages)} packages, no known vulnerabilities")
PY
done
[ $fail = 0 ] && echo "scan: clean" || echo "scan: FAILED"
exit $fail
