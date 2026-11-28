# 测试记录

## 电脑端验证

2026-11-28，使用独立 Python 3.12 虚拟环境，在 Windows 上完成原始发布包验签、构建输入提取和 V5 补丁重建。依赖沿用 `requirements.txt` 中的 `xdis==6.1.8`、`cryptography==41.0.7`。

| 检查 | 结果 |
| --- | --- |
| 原始交接归档中的 21 项文件清单 | 大小、SHA-256 全部一致 |
| V5 ZIP 整包 SHA-256 | 与固定值一致 |
| 发布者公钥指纹与 Ed25519 签名 | 通过 |
| 原件、替换资源、固定库、引导源码摘要 | 通过 |
| 重建补丁 | 2,437,404 字节，与原始 V5 逐字节一致 |
| 重建引导源码 | 与原始 V5 一致 |

本次构建使用 zlib 1.3.1。完整结果见 [Windows 重建记录](../validation/windowsBuildResult.json)。原交接包中的 [Ubuntu / Python 3.12 记录](../validation/packagingValidation.json) 保留原样，属于此前验证。

补丁资源 SHA-256：

```text
d4694b5582ccc63c1b553ac166fdf6e28c250977a47876f35a15c4fffe95637d
```

外层原始交接文件 `AndroidScriptPatchLoaderV5SourceAndBinary.zip` 的 SHA-256：

```text
5a0faddd68cdd3c17f000a06eddd585b58468ccd5740b6bae2117e56b79e7179
```

仓库整理更新了 README、维护说明和相关文档，新增 CI 与本次验证记录；四份 Python 源码、目标配置、原始签名 V5 ZIP 和原有验证记录均保持原字节。`FILE_MANIFEST.json` 已按整理后的仓库更新，不包含自身、虚拟环境和临时构建目录。

[GitHub Actions](https://github.com/cos30lll/android-script-patch-loader/actions) 会分别使用 Windows 和 Linux、Python 3.12 运行验签和重建，并比较解码后的完整资源。不同 zlib 版本可能改变压缩结果，工作流会同时输出是否逐字节一致；构建成功本身不代表逐字节一致。

## 原包中的实机记录

[runtimeSummary.json](../validation/runtimeSummary.json) 记录了 2026-11-28 的固定设备测试：冷启动后成功请求加载原生库，观察到 EndPoem 启动、绘制入口安装和绘制上下文初始化。

测试曾使用 Root 替换补丁文件和读取状态；运行库和目录由宿主自行创建，没有用 Root 预部署。设备没有禁用 Root 做对照，所以不能把这份记录称为无 Root 设备上的完整流程验证。

以下项目仍未验证：

- 菜单实际外观、登录与各项功能效果。
- 禁用 Root 的设备上，从文件写入到运行的完整流程。
- 其他设备、脚本资源版本或游戏更新版本。

本次开源整理只进行了电脑端文件与构建验证，没有新增手机实测。
