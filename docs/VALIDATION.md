# 测试记录

## 电脑端构建 · 2026-11-28

Windows 本机使用 Python 3.12.10、zlib 1.3.1，完成 V5 包验签、输入提取和补丁重建。生成资源为 2,437,404 字节，与原始 V5 逐字节一致，引导源码也一致。

- [Windows 本机构建记录](../validation/windowsBuildResult.json)
- [原包附带的 Ubuntu 构建记录](../validation/packagingValidation.json)
- [Windows / Linux 自动检查](https://github.com/cos30lll/android-script-patch-loader/actions)

自动检查会核对文件清单、Python 语法和签名，重建补丁并比较解码后的完整资源，同时报告压缩结果是否逐字节一致。

## 原设备实测 · 2026-11-28

[原包运行记录](../validation/runtimeSummary.json)确认了冷启动、原生库加载、EndPoem 启动和绘制上下文初始化。本次发布未新增设备测试。

测试用过 Root 替换文件、读取状态；运行库和目录由宿主自行创建。以下情况尚未验证：

- 禁用 Root 后，从文件写入到运行的完整流程。
- 菜单外观、登录和各项功能效果。
- 其他设备或游戏版本。

## 文件校验

原交接归档的 21 项清单均通过大小和 SHA-256 核对。整理后源码、配置、原始 V5 ZIP 和原有测试记录未改，仓库文件摘要已更新到 [FILE_MANIFEST.json](../FILE_MANIFEST.json)。

| 文件 | SHA-256 |
| --- | --- |
| 原交接归档 `AndroidScriptPatchLoaderV5SourceAndBinary.zip` | `5a0faddd68cdd3c17f000a06eddd585b58468ccd5740b6bae2117e56b79e7179` |
| 原始 V5 ZIP | `e57e80c2eac7727f7303ad2423edfae7876fcb6571211f967a7883b225a8c902` |
| 重建的替换资源 | `d4694b5582ccc63c1b553ac166fdf6e28c250977a47876f35a15c4fffe95637d` |

<!-- 文档整理：2026-11-28。 -->
