# Packages in :llvm

Written by tools/build.sh from the image itself (its apk database). The image this describes is the one
images.lock records for `llvm`. For each package: its licence, and the Wolfi recipe that built it, at the
public wolfi-dev/os commit whose version and epoch match. Below the table, what each recipe fetches: the
upstream source, pinned by checksum or commit. README.md, "Licences and source", has the offer of the
source this specifies.

| Package | Version | Licence | Wolfi recipe |
| --- | --- | --- | --- |
| ca-certificates-bundle | 20261118-r0 | MPL-2.0 AND MIT | [ca-certificates.yaml at f56ec10740e3](https://github.com/wolfi-dev/os/blob/f56ec10740e3a48c48ec5744887414677fa7d4ef/ca-certificates.yaml) |
| wolfi-baselayout | 20230201-r31 | MIT | [wolfi-baselayout.yaml at ac21608c2044](https://github.com/wolfi-dev/os/blob/ac21608c20448c74f534be1a900fbc8ed33230cd/wolfi-baselayout.yaml) |

## Upstream sources

- **ca-certificates** (recipe of 2026-12-03):
  - `https://gitlab.alpinelinux.org/alpine/ca-certificates` (`2058424fda70ee478bcce872dcf141a0c5499ee0`)
- **wolfi-baselayout** (recipe of 2026-12-07):
  - none fetched

## Not from Wolfi

tools/layer.py adds these on top, each pinned by SHA-256 in images/llvm/layer.toml.

| Name | Version | Licence | Source | In the image |
| --- | --- | --- | --- | --- |
| pi32v2-llvm | 23.1.7-3 | Apache-2.0 WITH LLVM-exception AND MIT-0 | [jvitkauskas/pi32v2-llvm at 2041b67f4ce6](https://github.com/jvitkauskas/pi32v2-llvm/tree/2041b67f4ce6a29d8f7e3a2b14a218872be1c35e) | /opt/pi32v2-llvm |
| ac79-sdk | AC79NN_SDK_V1.2.1_2023-12-13 | Apache-2.0 | [gitee.com/Jieli-Tech/fw-AC79_AIoT_SDK at d179b4484759](https://gitee.com/Jieli-Tech/fw-AC79_AIoT_SDK/tree/d179b4484759423312073f5fbb232501aa491047) | /opt/ac79-sdk |

The archives, by architecture:

- `https://github.com/jvitkauskas/pi32v2-llvm/releases/download/pi32v2-23.1.7-3/pi32v2-llvm-23.1.7-3-linux-arm64.tar.xz` (sha256 `0baa7a711fa312ddc8d7d778cde9b56b783575b3067fa7f0ceb11ebf0ca53661`)
- `https://github.com/jvitkauskas/pi32v2-llvm/releases/download/pi32v2-23.1.7-3/pi32v2-llvm-23.1.7-3-linux-x64.tar.xz` (sha256 `5776ba1842f72c91a1a4eb31535cd4c268f76a6835e34727dce36f2c616cd729`)
