# 构建与使用

## 适用版本

| 项目 | 版本 |
| --- | --- |
| 应用 | 超凡先锋，`com.netease.cfxf` |
| 版本 | 5.5，versionCode 103 |
| 架构 | ARM64，Android 主用户 0 |
| 脚本资源版本 | `202611271658` |

构建器会检查原件和 EndPoem 库的大小、SHA-256，其他版本会被拒绝。完整配置见 [target.json](../config/target.json)。

## 电脑端构建

使用 Python 3.12，在仓库根目录创建并激活虚拟环境：

```sh
python -m venv .venv
```

- Windows PowerShell：`.\.venv\Scripts\Activate.ps1`
- Linux / macOS：`source .venv/bin/activate`

如果 PowerShell 不允许执行激活脚本，可将下方的 `python` 换成 `.\.venv\Scripts\python.exe`，无需修改系统执行策略。Linux 上若没有 `python` 命令，用 `python3` 创建虚拟环境。macOS 尚未测试。

```sh
python -m pip install -r requirements.txt
python -B tools/releaseTools.py verify
python -B tools/releaseTools.py extract --output work/inputs
python -B tools/buildPatch.py --original work/inputs/original.bin --library work/inputs/libEndPoem.so --output work/rebuilt
```

`verify` 校验仓库内原始 V5 ZIP 的摘要和 Ed25519 签名；`extract` 提取通过校验的构建输入；`buildPatch.py` 生成替换资源。这些命令只在电脑上读写文件，不运行游戏代码。

产物位于 `work/rebuilt/`：

| 路径 | 内容 |
| --- | --- |
| `replacement/` | 重建的替换资源 |
| `restore/` | 固定版本原件 |
| `bootstrapGenerated.py` | 填入参数后的引导源码 |
| `moduleTailDisassembly.txt` | 模块尾部反汇编 |
| `buildResult.json` | 摘要及与原始 V5 的比较结果 |

`matchesPublishedV5Bytes=true` 表示替换资源逐字节一致，`matchesPublishedV5Source=true` 表示引导源码一致。不同 zlib 版本可能产生不同的压缩字节；CI 还会比较解压后的完整资源。

重复提取或构建时请指定新的空输出目录。依赖版本固定在 [requirements.txt](../requirements.txt)，源码换行由 `.gitattributes` 固定为 LF；修改源码或依赖后需重新验证，不能直接沿用原发布者的签名。

## 手机使用与恢复

先确认版本匹配、退出游戏并备份原文件。资源路径为：

```text
Android/data/com.netease.cfxf/files/LocalData/Patch/0a/0acd3ce7da64a9d78fbe9ab330c576f2
```

将[原始 V5 包](../artifacts/EndPoemNoRootPatchV5.zip)的 `replacement/0a/` 下对应文件替换到该位置，再冷启动游戏。SO 已内嵌，无需单独部署。恢复时先退出游戏，再用同版本的 `restore/` 原件还原。

设备需要有该目录的写入权限，能否免 Root 写入取决于设备。游戏更新后不要覆盖或恢复旧版本资源；已运行的模块不会因磁盘替换而自动重载。

## 常见问题

| 情况 | 处理 |
| --- | --- |
| ZIP 摘要或签名不符 | 重新获取原始归档，检查是否被修改或重新压缩 |
| 输入版本不符 | 核对目标配置，不使用其他版本原件或库 |
| 输出目录非空 | 换一个空目录，避免覆盖上次结果 |
| 替换后没有状态文件 | 检查版本、是否冷启动及早期加载错误，不能仅凭文件缺失判断 SO 是否加载 |
| 接口返回空值或报错 | 保留具体错误，不在同一进程中反复加载或卸载 |
| 系统拒绝加载 | 记录原始错误，不通过放宽系统安全策略处理 |

运行状态写在应用私有目录 `files/EndPoem/noRootResult-<pid>.txt`，目前没有免 Root 导出功能。加载调用返回不等于菜单、登录或全部功能可用，已验证范围见[测试记录](VALIDATION.md)。

<!-- 2026-11-28：由原 V5 教程整理，合并环境、构建、使用与恢复说明。 -->
