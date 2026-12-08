#!/bin/sh
# SPDX-License-Identifier: MPL-2.0
# Copyright (C) 2026 Drew Robinson
# Scan each built image (build/VARIANT.tar, from tools/build.sh) with osv-scanner against the OSV database. Findings
# accepted for a while, each with a reason and an expiry, are in images/VARIANT/accepted.toml; any other finding fails
# the scan, and so does an accepted one past its expiry. Accepted ids the image no longer has are reported, and with
# --prune removed from the list. Reports (JSON) in build/osv/.
#   tools/scan.sh [--prune] [VARIANT ...]          (default: every folder in images/)
set -u
cd "$(dirname "$0")/.."
# Python through uv only: the interpreter pyproject.toml pins (uv.lock), isolated; tools/*.py use only the standard
# library, so nothing is installed for them.
command -v uv >/dev/null 2>&1 || { echo "scan: needs uv (https://docs.astral.sh/uv/)"; exit 1; }
PY="uv run --frozen --quiet python -I"
OSV=.toolchain/bin/osv-scanner
[ -x $OSV ] || { echo "scan: no osv-scanner (tools/setup.sh)"; exit 1; }
PRUNE=0 VARIANTS=
for a in "$@"; do
    case "$a" in
        --prune) PRUNE=1 ;;
        -*) echo "usage: tools/scan.sh [--prune] [VARIANT ...]"; exit 2 ;;
        *) VARIANTS="$VARIANTS $a" ;;
    esac
done
[ -n "$VARIANTS" ] || VARIANTS=$(cd images && for d in */; do printf ' %s' "${d%/}"; done)
mkdir -p build/osv
fail=0

for v in $VARIANTS; do
    tar=build/$v.tar accepted=images/$v/accepted.toml
    [ -f "$tar" ] || { echo "scan: $v: FAILED, no $tar (tools/build.sh $v)"; fail=1; continue; }
    # Once with the accepted list (what fails), once without it (what the image has, to find ids that can go).
    "$OSV" scan image --archive "$tar" --config "$accepted" --format json --all-packages > "build/osv/$v.json" \
        2> "build/osv/$v.log"
    "$OSV" scan image --archive "$tar" --format json --all-packages > "build/osv/$v-all.json" 2>> "build/osv/$v.log"
    $PY - "$v" "build/osv/$v.json" "build/osv/$v-all.json" "$accepted" "$PRUNE" <<'PY' || fail=1
import json, re, sys
v, report, report_all, accepted_file, prune = sys.argv[1:]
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
if found:
    print(f"scan: {v}: {len(found)} FINDINGS in {len(packages)} packages (build/osv/{v}.json):")
    for f in found:
        print("    %s  %s %s" % f)
    sys.exit(1)
print(f"scan: {v}: {len(packages)} packages, {len(have)} known vulnerabilities, all accepted" if have else
      f"scan: {v}: {len(packages)} packages, no known vulnerabilities")
PY
done
[ $fail = 0 ] && echo "scan: clean" || echo "scan: FAILED"
exit $fail
