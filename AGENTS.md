# AGENTS.md: working on fm1-firmware-build-image

This repository builds container images for anyone building M-VAVE FM-1 firmware:
`ghcr.io/ocean/fm1-firmware-build-image`, `:llvm` (Julius Vitkauskas's open pi32v2-llvm toolchain and the AC79 SDK's
package files), and `:wolfi` (no shell) and `:wolfi-shell` (busybox) for JieLi's x86-64 Linux toolchain to run in.
They are built with apko from Wolfi's packages (`:llvm` with a layer of its own on top), rebuilt every five days,
signed and attested. [README.md](README.md) says what
they are and how to use and check them; [SECURITY.md](SECURITY.md) how they are secured. This file is the map.

The maintainer is Drew Robinson (GitHub `ocean`). He is friendly and kind to people and to agents; be the same.

## House rules

- **Spelling.** Australian/British English everywhere ("colour", "licence", "initialise").
- **Comments.** Plain English, why rather than what. A one-line comment ends with a full stop. Blank lines carry no
  indentation.
- **Git.** `git --no-pager ...`. Commits are authored with the name and email set in this repository's own git config.
  Commit messages explain the change in prose.
- **Scratch work** goes in `.artifacts/` (git-ignored): `.artifacts/tmp/`, `.artifacts/scripts/`.
- **Before every commit:** `tools/setup.sh`, `tools/build.sh` (every image must still be the published one, byte for
  byte), `tools/scan.sh`, and `uv run --frozen --group audit zizmor .github/workflows`.
- **Python** through uv only, never pip or a bare `python3`: `uv run --frozen python -I tools/...` (the scripts do this
  themselves), with the interpreter `pyproject.toml` pins and the packages hash-pinned in `uv.lock`.
- **Anything new that runs** (a tool, a package, an action) is pinned by content, its publisher's signature checked
  where there is one, scanned, and at least a week old unless it is a security release. See SECURITY.md.
- **Accepting a vulnerability finding** (an entry in `images/*/accepted.toml`) needs Drew's explicit OK.
- **Ask before anything outward-facing**: publishing images by hand, changing the package's settings, contacting
  other people or opening PRs on their repositories. Committing and pushing to `main` is routine.

## The repository

| Where | What |
|---|---|
| `images/VARIANT/apko.yaml` | What goes in each image. |
| `images/VARIANT/apko.lock.json` | Every package, pinned by checksum (`apko lock`). |
| `images/VARIANT/accepted.toml` | Findings accepted for a while, each with a reason and an expiry. |
| `images/VARIANT/PACKAGES.md` | Every package in the image, its licence and its exact source (`tools/packages.py`, run by each build). |
| `images/llvm/layer.toml` | `:llvm`'s own layer: pi32v2-llvm's archives and the SDK files, each pinned by SHA-256 (`tools/layer.py`). |
| `vendor/ac79-sdk/` | The AC79 SDK's three package files and its licence, as published at the pinned commit. |
| `recipes.json` | The wolfi-dev/os recipe commit found for each package version, kept so a version always maps to the same one. |
| `images.lock` | The published images: each one's date, index digest and linux/amd64 manifest digest (and `:llvm`'s layer.toml's SHA-256). |
| `keys/wolfi-signing.rsa.pub` | Wolfi's package signing key, pinned in `tools/toolchain.lock`. |
| `tools/toolchain.lock` | apko and osv-scanner, pinned by SHA-256 for macOS arm64 and Linux x86-64. |
| `tools/setup.sh` | Fetches and checks them into `.toolchain/bin`. |
| `tools/build.sh` | Builds each image, checks it against `images.lock` and the registry; `--update`, `--publish`. |
| `tools/scan.sh` | osv-scanner over each built image; `--prune` drops accepted ids that are gone. |
| `tools/packages.py` | Writes each PACKAGES.md from the built image's apk database and Wolfi's public recipes. |
| `tools/layer.py` | Adds `:llvm`'s own layer on top of apko's image, reproducibly, and to its SBOM. |
| `tools/registry.py` | Reads the registry anonymously, and pushes `:llvm` as built (standard library only). |
| `tools/verify.sh` | Checks a published image's signature and attestations, as a user would. |
| `.github/workflows/` | `check.yml` (every push, PR and week) and `rebuild.yml` (every five days: publish, sign, attest). |

## Things that will surprise you

- **The GPL's source duty** is met by PACKAGES.md and README.md's written offer: never remove a published image's
  PACKAGES.md from history, and keep `recipes.json`.
- **The images hold no toolchain.** JieLi's toolchain is mounted into the container at run time; it is never baked
  in or redistributed here.
- **Reproducible by design.** apko dates an image by its newest package and `--vcs=false` keeps the commit out, so the
  same lock gives the same image, index and all. If a build stops matching `images.lock`, find out why before
  publishing anything.
- **GHCR answers 403 for a package that doesn't exist**, as for a private one (`tools/registry.py`).
- **Kata:** this repo's label is `build-image`, in the shared `fm-1` project; sign work with `--teammate build-image`.

<!-- BEGIN KATA (managed by `kata init --with-agents`) -->
Use kata for requested changes, not questions, explanations, or reviews that
change nothing.

Before a change, search for an issue:

    kata search "<one or two distinctive words>" --agent

Search matches every word. Reuse an open issue, or create one:

    kata create "<title>" --body "<what and why>" --idempotency-key <key> --agent

Labels p0 through p4 and labels starting with priority: are rejected; use --priority.

If create reports a look-alike, reuse it unless the work differs (--force-new).
Link related work with --related <ref>, or its parent with --parent <ref>.

Claim before you work:

    kata claim <ref> --if-unowned --ttl 2h --agent

Renew before expiry by claiming again with --ttl, without --if-unowned.
When asked only to record something, create the issue and stop.

Comment only with findings a later reader needs. Pass the text through a
quoted heredoc so the shell leaves backticks and $ alone; replies such as
--reply c:<id> take --body-stdin too:

    kata comment <ref> --body-stdin --agent <<-'EOF'
	<finding>
	EOF

Correct your own comment with kata comment edit <ref> <comment-uid>. Keep
live status in work.attention_msg and an open PR's URL in work.pr_url:

    kata meta set <ref> work.attention_msg "<what remains>"
    kata meta set <ref> work.pr_url <url>

A PR that is open and not merged is unfinished. If you stop before the work is
done, leave the issue open, update work.attention and work.attention_msg, and
run kata label add <ref> needs-review.

Close a done issue that has a PR with --pr <url>; otherwise --commit <sha> or
--test "<command>" is valid evidence.

Close verified work with a message of 40+ characters and evidence.
For work without a PR:

    kata close <ref> --done --message "<what changed and how you verified it>" --test "<command>" --agent

Never run kata delete or kata purge unless the user asks for that exact action.

For subagents, inboxes, attention signals, scheduling, and relationship rules,
run kata quickstart.
<!-- END KATA -->
