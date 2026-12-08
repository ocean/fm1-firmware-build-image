# Packages in :wolfi-shell

Written by tools/build.sh from the image itself (its apk database). The image this describes is the one
images.lock records for `wolfi-shell`. For each package: its licence, and the Wolfi recipe that built it, at the
public wolfi-dev/os commit whose version and epoch match. Below the table, what each recipe fetches: the
upstream source, pinned by checksum or commit. README.md, "Licences and source", has the offer of the
source this specifies.

| Package | Version | Licence | Wolfi recipe |
| --- | --- | --- | --- |
| busybox | 1.38.0-r4 | GPL-2.0-only | [busybox.yaml at b19cb01582e8](https://github.com/wolfi-dev/os/blob/b19cb01582e88a7acd876b7113595ecc0cbfdc3f/busybox.yaml) |
| ca-certificates-bundle | 20261118-r0 | MPL-2.0 AND MIT | [ca-certificates.yaml at f56ec10740e3](https://github.com/wolfi-dev/os/blob/f56ec10740e3a48c48ec5744887414677fa7d4ef/ca-certificates.yaml) |
| glibc-2.44 | 2.44-r32 | LGPL-2.1-or-later | [glibc-2.44.yaml at 57b9818a2540](https://github.com/wolfi-dev/os/blob/57b9818a254034eb75adaff97f0658db56793e38/glibc-2.44.yaml) |
| glibc-2.44-locale-posix | 2.44-r32 | LGPL-2.1-or-later | [glibc-2.44.yaml at 57b9818a2540](https://github.com/wolfi-dev/os/blob/57b9818a254034eb75adaff97f0658db56793e38/glibc-2.44.yaml) |
| ld-linux-2.44 | 2.44-r32 | LGPL-2.1-or-later | [glibc-2.44.yaml at 57b9818a2540](https://github.com/wolfi-dev/os/blob/57b9818a254034eb75adaff97f0658db56793e38/glibc-2.44.yaml) |
| libcrypt1-2.44 | 2.44-r32 | LGPL-2.1-or-later | [glibc-2.44.yaml at 57b9818a2540](https://github.com/wolfi-dev/os/blob/57b9818a254034eb75adaff97f0658db56793e38/glibc-2.44.yaml) |
| libgcc | 16.2.0-r5 | GPL-3.0-or-later WITH GCC-exception-3.1 | [gcc.yaml at 324d1c77d4fa](https://github.com/wolfi-dev/os/blob/324d1c77d4fa0b89738e796a7373a48173cfebf7/gcc.yaml) |
| libstdc++ | 16.2.0-r5 | GPL-3.0-or-later WITH GCC-exception-3.1 | [gcc.yaml at 324d1c77d4fa](https://github.com/wolfi-dev/os/blob/324d1c77d4fa0b89738e796a7373a48173cfebf7/gcc.yaml) |
| libxcrypt | 4.5.2-r8 | GPL-2.0-or-later AND LGPL-2.1-or-later | [libxcrypt.yaml at 3291d50d3c22](https://github.com/wolfi-dev/os/blob/3291d50d3c2218f88d7da4e4aa1c3339ece5e57b/libxcrypt.yaml) |
| wolfi-baselayout | 20230201-r31 | MIT | [wolfi-baselayout.yaml at ac21608c2044](https://github.com/wolfi-dev/os/blob/ac21608c20448c74f534be1a900fbc8ed33230cd/wolfi-baselayout.yaml) |

## Upstream sources

- **busybox** (recipe of 2026-11-23):
  - `https://github.com/vda-linux/busybox_mirror` (`fc71374dfccd46448c62947269a35f1420d7ee28`)
- **ca-certificates** (recipe of 2026-12-03):
  - `https://gitlab.alpinelinux.org/alpine/ca-certificates` (`2058424fda70ee478bcce872dcf141a0c5499ee0`)
- **glibc-2.44** (recipe of 2026-12-04):
  - `https://gitlab.com/gnutools/glibc.git` (`a19add984c222ca8da3a788990126a05e358b97f`)
- **gcc** (recipe of 2026-11-18):
  - `https://gitlab.com/gnutools/gcc.git` (`78d4ac73dd391005b895a6148cd9831e28e1208b`)
- **libxcrypt** (recipe of 2026-11-05):
  - `https://github.com/besser82/libxcrypt` (`db70b42bd7b2a5b00a8580c8dec0aa66791c950a`)
- **wolfi-baselayout** (recipe of 2026-12-07):
  - none fetched
