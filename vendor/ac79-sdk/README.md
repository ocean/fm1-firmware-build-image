# The AC79 SDK's package files

Three files from JieLi's AC79 SDK, which every FM-1 firmware package takes (the boot loader, the config tool's table
and the default EQ settings), copied unchanged from
[fw-AC79_AIoT_SDK](https://gitee.com/Jieli-Tech/fw-AC79_AIoT_SDK) at tag `AC79NN_SDK_V1.2.1_2023-12-13`, commit
`d179b4484759423312073f5fbb232501aa491047`, under the SDK's Apache-2.0 licence ([LICENSE](LICENSE), from the same
commit). The `:llvm` image carries them in `/opt/ac79-sdk`, so a firmware build needs no copy of the SDK and no
download from Gitee. [images/llvm/layer.toml](../../images/llvm/layer.toml) pins each by SHA-256.
