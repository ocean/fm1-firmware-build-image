# fm1-firmware-build-image

Small, signed container images for running JieLi's toolchain when you build firmware for the M-VAVE FM-1. The
toolchain (clang 4.0.1 for the AC79's pi32v2 CPU) is a closed Linux x86-64 binary, so on a Mac, or on any machine that
isn't Linux x86-64, it runs in a `linux/amd64` container. These images hold only what it needs to run.

| Image | What's in it | For |
| --- | --- | --- |
| `ghcr.io/ocean/fm1-firmware-build-image:wolfi` | glibc, libstdc++ and libgcc_s from [Wolfi](https://wolfi.dev). No shell, no package manager. | Builds that start a container for each tool: Felucca and its forks, ESTAMPIE. |
| `ghcr.io/ocean/fm1-firmware-build-image:wolfi-shell` | The same, plus Wolfi's busybox (`sh`, `sleep`, `touch`, `date`, `stat`). Still no package manager. | Builds that keep one container running and `docker exec` each tool in it, as [fm1-base](https://github.com/charlesvestal/fm1-base) does. |

Both run as `nonroot` (uid 65532) and are about 5 MB compressed. Neither contains the JieLi toolchain: you mount your
own copy, so nothing of JieLi's is redistributed here.

## Using them

Pin the image by digest, not by tag. [images.lock](images.lock) lists the current digests, and each build also gets a
dated tag (`:wolfi-20261204`) that never moves.

```sh
docker run --rm --platform linux/amd64 --network none --cap-drop ALL --security-opt no-new-privileges \
    --read-only --tmpfs /tmp --user "$(id -u):$(id -g)" \
    -v "$PWD:/work" -v "$JIELI_TOOLCHAIN:/opt/jieli:ro" -w /work \
    ghcr.io/ocean/fm1-firmware-build-image@sha256:... /opt/jieli/pi32v2/bin/clang -target pi32v2 ...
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

Every five days the rebuild workflow takes Wolfi's newest packages. If any have changed, it:
- scans the images with osv-scanner, and stops without publishing if it finds anything;
- publishes, signs and attests the new images;
- records them in [images.lock](images.lock).

Wolfi usually ships a fix within days. [SECURITY.md](SECURITY.md) covers how everything here is pinned, checked and
signed.

## Licences and source

This repository's own files are under the [MPL-2.0](LICENSE). The images contain Wolfi's builds of other people's
software, each under its own licence: glibc and libxcrypt under the LGPL, GCC's runtime libraries under the GPL with
the GCC Runtime Library Exception, and busybox in `:wolfi-shell` under GPL-2.0.

Each image's [PACKAGES.md](images/wolfi/PACKAGES.md) ([`:wolfi-shell`'s](images/wolfi-shell/PACKAGES.md)) lists every
package in it with its licence and the exact source it was built from: the Wolfi recipe at the matching
[wolfi-dev/os](https://github.com/wolfi-dev/os) commit, with Wolfi's patches, and the upstream source the recipe pins
by commit or checksum. Every published image's list is kept in this repository's history.

**Written offer.** For at least three years after we last publish an image, we will give anyone who asks the complete
corresponding source code for any GPL or LGPL package in it, for no more than the cost of providing it. Ask through
this repository's issues, or contact Drew Robinson ([@ocean](https://github.com/ocean)), naming the image's digest.

## Thanks

To Chainguard for Wolfi and apko, and to everyone whose FM-1 work this serves, above all Leo Kuroshita (Felucca,
felucca-bsp), Charles Vestal (fm1-base) and Jason Persinger (GHOULBOX).
