# Security

These images run a closed-source compiler on people's firmware sources, so every part of how they are made is
pinned, checked, scanned and signed, and anyone can rebuild them byte for byte.

## What goes in, and how it is pinned

| Part | Pinned in | Checked by |
| --- | --- | --- |
| Wolfi packages (glibc, ld-linux, libgcc, libstdc++, wolfi-baselayout; busybox in `:wolfi-shell`, and what they pull in) | `images/*/apko.lock.json`, by checksum | apko, against Wolfi's signing key |
| Wolfi's signing key | `keys/wolfi-signing.rsa.pub`, its SHA-256 in `tools/toolchain.lock` | `tools/setup.sh`; the same as wolfi-dev/os's copy |
| apko 1.5.3 | `tools/toolchain.lock`, SHA-256 | its sigstore signature (cosign verify-blob), checked before pinning |
| osv-scanner 2.7.1 | `tools/toolchain.lock`, SHA-256 | the release's sums, and its SLSA provenance (cosign verify-blob-attestation) |
| zizmor | `uv.lock`, by hash | uv |
| GitHub Actions | the workflows, by commit | zizmor, including impostor commits |

Nothing new is taken until it has been out two weeks (uv's `exclude-newer`, Dependabot's `cooldown`), unless it is a
security release. Wolfi's packages are the exception, by design: the rebuild takes them within five days, because
taking fixes quickly is the reason these images exist.

## How the images are made

- **Reproducible.** apko builds each image from its lock. It dates the image by its newest package, and
  `--vcs=false` keeps the commit out, so the same lock gives the same image: layer, manifest and index. The check
  workflow rebuilds both images on every push and fails if either differs from the published one in
  [images.lock](images.lock), and fails if the registry's image differs from images.lock.
- **Minimal.** Only the libraries JieLi's binaries load, plus busybox in `:wolfi-shell`. No package manager, no
  toolchain, no network tools. Both run as `nonroot`.
- **Scanned before publishing.** The rebuild scans each new image with osv-scanner against a scan of the published
  one. It publishes nothing if the new image has a finding that is neither accepted nor already in the published
  image. A finding the published image has too doesn't hold back an image that fixes others: it goes in an issue,
  "The build image needs a decision", which the rebuild keeps up to date and closes once nothing is left. The check
  workflow scans the published images again every week.
- **Signed and attested.** The rebuild workflow signs each image with cosign (keyless: its GitHub OIDC identity,
  recorded in sigstore's transparency log). It also adds a SLSA build provenance attestation and an SPDX SBOM
  attestation, all stored in the registry beside the image. `tools/verify.sh` checks all three.
- **Dated tags never move.** `:VARIANT-YYYYMMDD` is refused if it already names another image. `:wolfi` and
  `:wolfi-shell` follow the newest build; pin by digest.

## The workflows

- `permissions: {}` at the top of each workflow; each job asks only for what it needs.
- `check.yml` only reads.
- `rebuild.yml` runs only from `main`. It writes the commit that records the new digests, pushes the images, and
  takes the OIDC token for signing. Its credentials are the workflow's own short-lived token. There are no stored
  secrets.
- Checkouts keep no credentials (`persist-credentials: false`), and every action is pinned to a commit.

Recommended settings on GitHub:
- secret scanning with push protection;
- Dependabot alerts;
- branch protection on `main` requiring the `check` workflow, with the rebuild workflow allowed to push its record;
- Actions limited to the pinned ones these workflows use.

## Accepted findings

A finding goes in `images/VARIANT/accepted.toml` only when Wolfi has no fix yet and JieLi's compiler can't reach it.
Each entry has a reason and an expiry at most eight weeks away. The rebuild removes an entry as soon as the image no
longer has the finding.

## Updating a pin

Check the new release's signature or provenance where its project publishes one. Wait out the cooldown, and scan the
release. Then record its hash in `tools/toolchain.lock`, run `tools/setup.sh` and `tools/build.sh`, and see whether the
images still come out byte for byte the same.

## Reporting a vulnerability

Please use GitHub's private vulnerability reporting on this repository, or contact Drew Robinson
([@ocean](https://github.com/ocean)) directly.
