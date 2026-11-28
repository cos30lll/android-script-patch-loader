# 依赖与许可

## Python 依赖

- `xdis 6.1.8` 为离线工具提供字节码读取器。原项目通过 Python 包依赖使用 xdis，随附其 GPL 许可文本。[上游项目](https://github.com/rocky/python-xdis) · [随附许可](LICENSES/xdis-COPYING.txt)
- `cryptography 41.0.7` 用于 Ed25519 验签。上游提供 Apache-2.0 或 BSD-3-Clause 双许可证。[上游项目](https://github.com/pyca/cryptography)
- Python 标准库和 zlib 由运行环境提供。第三方 Python 包的固定版本列在[依赖清单](requirements.txt)。

## 项目源码

`tools/` 下的 Python 源码及项目自编的构建文档和配置采用 GPL-2.0-or-later。`src/` 下的运行时引导采用 MIT 许可证。[工具与文档许可](LICENSE) · [引导代码许可](src/LICENSE)

## 二进制材料

原 V5 归档保存宿主脚本字节码和编译后的 EndPoem 原生库。源码许可证的范围不包括这些材料。第三方权利仍归各自权利人，二进制再发行须依据相应授权。EndPoem 本体的源码和完整构建依赖未随原项目提供。[二进制材料说明](artifacts/NOTICE.md)

<!-- 2026-11-28：整理依赖、许可与维护说明，移除交接时的对话式授权表述。 -->
