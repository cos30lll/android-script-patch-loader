# Android Script Patch Loader

《超凡先锋》Android 版的脚本补丁与原生库加载研究工具。保留原脚本模块，在末尾加入引导代码，由游戏进程解包并加载固定的 EndPoem 库。仓库提供资源编解码、补丁构建、运行时引导和发布包验签源码；EndPoem 本体仅提供编译产物。

V5 对应 `com.netease.cfxf` 5.5（versionCode 103）、ARM64、脚本资源版本 `202611271658`。资源、库和接口均针对这一版本，游戏更新后需要重新适配。

原包的 2026 年 11 月 28 日实机记录确认了冷启动、原生库加载和绘制上下文初始化。测试中用过 Root 替换文件和读取状态，尚未在禁用 Root 的设备上完成全流程测试；菜单外观、登录和具体功能也未逐项验收。正式引导不调用 `su` 或 `ptrace`。详细范围见[测试记录](docs/VALIDATION.md)。

## 怎么用

准备 Python 3.12，在虚拟环境中安装依赖，然后在仓库根目录运行：

```sh
python -m pip install -r requirements.txt
python -B tools/releaseTools.py verify
python -B tools/releaseTools.py extract --output work/inputs
python -B tools/buildPatch.py --original work/inputs/original.bin --library work/inputs/libEndPoem.so --output work/rebuilt
```

这些命令在电脑上校验原始 V5 包并重建补丁，输出到 `work/rebuilt/`。输入来自仓库内的[原始发布包](artifacts/EndPoemNoRootPatchV5.zip)，不需要 EndPoem 本体源码。构建结果见 `work/rebuilt/buildResult.json`；只有 `matchesPublishedV5Bytes` 为 `true`，才表示与原资源逐字节相同。重复构建请另选空目录。

手机上的文件替换、冷启动和恢复步骤见[使用说明](docs/fromZeroAndCodex.md#10-安装验证与恢复)。设备需匹配上述版本，并能写入对应的 `Android/data` 目录；本项目不提供通用的免 Root 文件写入权限。

## 文档

- [从零实现与构建说明](docs/fromZeroAndCodex.md) · [目标版本](config/target.json)
- [测试记录与已知限制](docs/VALIDATION.md) · [原始实机摘要](validation/runtimeSummary.json)
- [第三方依赖](THIRD_PARTY.md) · [二进制材料说明](artifacts/NOTICE.md)

运行时引导在 `src/`，离线工具在 `tools/`，版本配置在 `config/`。GitHub Actions 会在 Windows 和 Linux 上校验文件清单、验证签名并重建补丁。

离线工具及自编文档、配置采用 [GPL-2.0-or-later](LICENSE)，运行时引导采用 [MIT](src/LICENSE)。这两份许可不覆盖 EndPoem 编译产物和宿主脚本资源。

<!-- 2026-11-28：按 UDP Aim 的介绍结构整理，补充公开范围、构建入口和验证边界。 -->
