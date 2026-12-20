# fm1-firmware-build-image

Small, signed container images for building firmware for the M-VAVE FM-1. `:llvm` carries a whole open toolchain for
the AC79's pi32v2 CPU, so a firmware build downloads nothing from JieLi or Gitee. `:wolfi` and `:wolfi-shell` run
JieLi's own toolchain (clang 4.0.1, a closed Linux x86-64 binary) on a Mac or any machine that isn't Linux x86-64, and
hold only what it needs to run.

| Image | What's in it | For |
| --- | --- | --- |
| `ghcr.io/ocean/fm1-firmware-build-image:llvm` | [pi32v2-llvm](https://github.com/jvitkauskas/pi32v2-llvm) (Julius Vitkauskas's clang, ld.lld and LLVM's binary tools for pi32v2) in `/opt/pi32v2-llvm/bin`, and the three files of JieLi's AC79 SDK a firmware package takes in `/opt/ac79-sdk`. No shell, no package manager, no C library. For `linux/amd64` and `linux/arm64`. | Firmware built with the open toolchain: CLEANSWEEP, and the others as each moves. |
| `ghcr.io/ocean/fm1-firmware-build-image:wolfi` | glibc, libstdc++ and libgcc_s from [Wolfi](https://wolfi.dev). No shell, no package manager. | Builds that start a container for each tool: Felucca and its forks, ESTAMPIE. |
| `ghcr.io/ocean/fm1-firmware-build-image:wolfi-shell` | The same, plus Wolfi's busybox (`sh`, `sleep`, `touch`, `date`, `stat`). Still no package manager. | Builds that keep one container running and `docker exec` each tool in it, as [fm1-base](https://github.com/charlesvestal/fm1-base) does. |

All run as `nonroot` (uid 65532). `:wolfi` and `:wolfi-shell` are about 5 MB compressed and contain no JieLi toolchain:
you mount your own copy, so none of JieLi's tools are redistributed here. `:llvm` is about 60 MB compressed.

## Using them

Pin the image by digest, not by tag. [images.lock](images.lock) lists the current digests, and each build also gets a
dated tag (`:wolfi-20261204`) that never moves.

```sh
docker run --rm --platform linux/amd64 --network none --cap-drop ALL --security-opt no-new-privileges \
    --read-only --tmpfs /tmp --user "$(id -u):$(id -g)" \
    -v "$PWD:/work" -v "$JIELI_TOOLCHAIN:/opt/jieli:ro" -w /work \
    ghcr.io/ocean/fm1-firmware-build-image@sha256:... /opt/jieli/pi32v2/bin/clang -target pi32v2 ...
```

With `:llvm`, pin its index digest and leave out `--platform`, so each machine runs its own architecture. Copy the
SDK files out with `docker create` and `docker cp` (the image has no shell):

```sh
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges --read-only --tmpfs /tmp \
    --user "$(id -u):$(id -g)" -v "$PWD:/work" -w /work \
    ghcr.io/ocean/fm1-firmware-build-image@sha256:... /opt/pi32v2-llvm/bin/clang -c ...
```

In a Felucca-family build, set `JIELI_DOCKER_IMAGE` to `ghcr.io/ocean/fm1-firmware-build-image@sha256:...` (the
`:wolfi` digest). For fm1-base, use the `:wolfi-shell` digest. For a big link, JieLi suggests
`--ulimit nofile=8192:8192`.

## Checking them

Every image is signed, keyless, by this repository's rebuild workflow, and carries a SLSA build provenance attestation
and an SBOM. [tools/verify.sh](tools/verify.sh) checks all three. By hand:

```sh
cosign verify ghcr.io/ocean/fm1-firmware-build-image@sha256:... \
    --certificate-identity https://github.com/ocean/fm1-firmware-build-image/.github/workflows/rebuild.yml@refs/heads/main \
    --certificate-oidc-issuer https://token.actions.githubusercontent.com
gh attestation verify oci://ghcr.io/ocean/fm1-firmware-build-image@sha256:... --repo ocean/fm1-firmware-build-image
```

Every image is also reproducible. `tools/setup.sh && tools/build.sh` rebuilds each image from its lock and checks it
against the published one, byte for byte. CI does the same on every push.

## How they're kept up to date

Every five days the rebuild workflow takes Wolfi's newest packages. If any have changed, or `:llvm`'s
[layer.toml](images/llvm/layer.toml) has, it:
- scans the images with osv-scanner, and stops without publishing if it finds anything;
- publishes, signs and attests the new images;
- records them in [images.lock](images.lock).

A new pi32v2-llvm release is taken by hand, once it is a week old: the rebuild workflow opens an issue when one is
waiting. Every file in `:llvm` that isn't Wolfi's is pinned by SHA-256 in layer.toml, and tools/layer.py adds it the same
way every time, so `:llvm` is reproducible too. Wolfi usually ships a fix within days. [SECURITY.md](SECURITY.md) covers how everything here is pinned, checked and
signed.

## Licences and source

This repository's own files are under the [MPL-2.0](LICENSE). The images contain Wolfi's builds of other people's
software, each under its own licence: glibc and libxcrypt under the LGPL, GCC's runtime libraries under the GPL with
the GCC Runtime Library Exception, and busybox in `:wolfi-shell` under GPL-2.0. In `:llvm`, pi32v2-llvm is under
LLVM's licence (Apache-2.0 with LLVM exceptions; its runtime functions MIT-0), and the AC79 SDK's files under the SDK's
Apache-2.0 ([vendor/ac79-sdk](vendor/ac79-sdk/README.md)).

Each image's [PACKAGES.md](images/wolfi/PACKAGES.md) ([`:wolfi-shell`'s](images/wolfi-shell/PACKAGES.md),
[`:llvm`'s](images/llvm/PACKAGES.md)) lists every
package in it with its licence and the exact source it was built from: the Wolfi recipe at the matching
[wolfi-dev/os](https://github.com/wolfi-dev/os) commit, with Wolfi's patches, and the upstream source the recipe pins
by commit or checksum. Every published image's list is kept in this repository's history.

**Written offer.** For at least three years after we last publish an image, we will give anyone who asks the complete
corresponding source code for any GPL or LGPL package in it, for no more than the cost of providing it. Ask through
this repository's issues, or contact Drew Robinson ([@ocean](https://github.com/ocean)), naming the image's digest.

## Thanks

To Chainguard for Wolfi and apko, and to everyone whose FM-1 work this serves, above all Leo Kuroshita (Felucca,
felucca-bsp), Charles Vestal (fm1-base) and Jason Persinger (GHOULBOX).
