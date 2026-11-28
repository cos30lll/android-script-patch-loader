# Android 脚本补丁驱动的原生库加载：V5 从零实现

本项目公开加载方式及离线工具源码，随仓库保留原始 EndPoem V5 二进制包。EndPoem 本体没有提供源码，源码许可证不覆盖该二进制及宿主原模块。具体范围见 [第三方说明](../THIRD_PARTY.md) 和 [二进制说明](../artifacts/NOTICE.md)。

## 1. 代码结构

- `src/runtimeBootstrap.py`：宿主内运行的引导模板，按 MIT 许可发布。
- `tools/patchCodec.py`：固定脚本资源的编解码与模块尾部修改。
- `tools/buildPatch.py`：读取固定原件、预编译库和模板，离线生成替换资源。
- `tools/releaseTools.py`：原始 V5 包的摘要、Ed25519 签名校验及构建输入提取。
- `config/`：目标版本、已确认的 opcode 映射和发布者公钥。
- `validation/`：原始验证记录及本次电脑端重建结果。

本仓库可以重建补丁资源；EndPoem 本体的编译产物来自原始发布包，无法从这里重建其本体。

## 2. 已经完成与尚未证明的事

固定环境：Android 官服包 `com.netease.cfxf`，版本名称 5.5、versionCode 103、ARM64，主用户 0；固定补丁版本 `202611271658`。本机成功记录来自 2026-11-28，不保证其他日期的更新版本仍兼容。

| 项目 | 当前证据 |
| --- | --- |
| 资源尾部引导被实际执行 | 已确认；V4 的解释器哨兵捕获了具体异常 |
| V5 解包和私有文件生成 | UID 10449 实际自行创建，无 Root 预部署 |
| 引擎加载接口返回符号 | 已确认，PID 20235 与干净冷启动 PID 24257 |
| 本体原生启动 | PID 24257 到达 queue-overlay-hook |
| 绘制入口与上下文初始化 | overlayHookInstalled、overlayInitialized、overlayContextPresent 均为 true |
| 干净会话无排障桥 | PID 24257 无桥映射，最终 171 线程 TracerPid=0 |
| 可见菜单、真实登录、各功能效果 | 未由本次记录独立验收，不据初始化字段推断 |
| 无 Root 设备独立测试 | 未做；本机曾用 Root 替换文件和观察状态 |
| VPN 热更新端到端 | 未实现，不是本方案的安装方式 |

“免 Root”描述的是**正式引导在宿主 UID 内完成解包与加载，不依赖 su、ptrace、Root 目录或预部署**。Android/data 文件替换的权限取决于设备；如果某设备没有可用的免 Root 文件写入方法，本文并不凭空提供这种访问权限。本机自动替换曾使用 Root，不能把它表述为禁用 Root 设备的端到端实测。

## 3. 原理和完整调用链

```mermaid
flowchart TD
    A[电脑端读取固定原始脚本资源] --> B[解码外层资源并离线解析 marshal]
    B --> C[保留原模块 追加少量尾部指令]
    C --> D[源码字符串与压缩 SO bytes 分开存常量]
    D --> E[重新封装为唯一替换资源]
    E --> F[用户退出游戏 替换 Android/data 对应文件]
    F --> G[正常冷启动 宿主导入原模块]
    G --> H[模块尾部 exec 小源码并传入压缩库]
    H --> I[检查进程身份及私有路径 创建必要目录]
    I --> J[解压固定 SO 校验长度与 SHA256 写出只读库]
    J --> K[MMyLighting 原生加载接口 查询 JNI_OnLoad]
    K --> L[动态链接器运行 SO 自身初始化器]
```

它依赖宿主本来就会导入的脚本资源和已经存在的原生加载接口。不是把任意 `.py` 放入目录就能执行，也不是另一个进程的常规 ptrace 注入；宿主导入时会在自己的 Python 解释器中执行增加的尾部代码。Root 取证桥只用于过去定位故障，不在发布包或运行依赖里。

SO 不能假定直接从共享存储执行映射。本设备共享存储 noexec；本方案把库字节存于资源内，由宿主解压到自己的私有目录。系统仍可拒绝映射或链接，遇到拒绝应保留原始错误，不修改系统安全策略。

## 4. 从零开始：先固定输入与能力

### 4.1 收集同一版本的必要输入

首次研究时必须保存目标 APK/原生镜像的版本身份、目标模块资源、同版本脚本补丁清单及版本文件，核对清单中资源的 MD5 和大小。MD5 只复核宿主既有清单，公开成品及输入身份另用 SHA-256。

固定目标：

```text
Android/data/com.netease.cfxf/files/LocalData/Patch/0a/0acd3ce7da64a9d78fbe9ab330c576f2
```

解析后的代码对象 `co_filename` 必须为 `gclient/init_client.py`。不能只凭资源名或相似脚本判定目标。原件为 19,085 字节，SHA-256：

```text
1514be7193cf5cbda3b6ba146c3afa0b9a55d163636959f63cc3f4d256176358
```

首次取证中的清单复核已完成。为了精简公开包，不复制完整宿主 APK、原生镜像或大型分析归档；附件 restore 已提供固定原件，构建器固定核验其大小和摘要。更新后必须重新取证，不能沿用旧资源覆盖新版。

### 4.2 确认宿主有真实原生加载入口

对同一原生镜像检查 Python 模块的方法登记、函数指针及实际实现，区分“字符串存在”和“可调用登记”。本版本确认：

```python
engineModule = __import__('MMyLighting')
resolveSymbol = getattr(engineModule, 'O0O01004lIIl')
symbolAddress = resolveSymbol(libraryPath, 'JNI_OnLoad')
```

`O0O01004lIIl` 的第一个参数是库路径，第二个是待查询符号名。它请求装载并解析符号；不是标准 `ctypes` 或 `AssetBundle` 接口。不同宿主、不同版本必须从真实登记及实现重新确认，不能靠这些混淆名称推广。

`JNI_OnLoad` 查询返回的地址**不在这里调用**。这个符号的真实 JNI ABI 需要 JavaVM 等参数，不能当成整数函数指针乱调。本次 SO 的构造器会启动自己的任务，加载器没有必要调用 JNI 指针。一般 SO 是否能这样初始化取决于其真实实现，不能从本案例外推。

历史无 Hook 测试库曾确认“宿主 Python → 引擎 → SO 构造器/导出”的后半段；V5 的真实启动记录确认了本次完整文件替换加载链。不要把前一个 Root 测试等同免 Root 成功。

## 5. 从零开始：还原脚本资源格式

固定资源先编码长度尾，再异或前缀，内部是 zlib 压缩的定制 Python 数据。解码步骤：

1. 资源总长度必须大于 8；最后 8 字节分别 XOR `0x53` 得到八位十进制长度。
2. 该长度必须等于 `len(resource)-8`，否则拒绝。
3. 记压缩体长度为 `N`，计算 `prefixSize=min(N, 128-N%37)`。
4. 只对压缩体的前 prefixSize 字节 XOR `0x99`，其余压缩体字节不变。
5. zlib 解压。前 4 字节必须为 `a7 0d 0d 0a`；保留原始 8 字节头。
6. 跳过这 8 字节，通过 xdis 的 Python 3.11 marshal 读取器离线解析。

逆向封装按照相反顺序：原 8 字节头 + marshal → zlib level 9 → 对前缀 XOR `0x99` → 追加长度文本 XOR `0x53`。不要把普通 Python `.pyc` 的 16 字节头直接套进来。

`tools/patchCodec.py` 的 `decodePatch/unpackResource/packResource` 实现这些步骤。资源内容仅作为代码数据解析，不用开发机 `exec` 或 `marshal.loads` 执行游戏代码。

### 5.1 获取 opcode 映射而不是猜

目标采用重排 opcode。对**同一份代码对象**的原始与已核验标准 Python 3.11 表示逐字段配对，递归核对 co_qualname、参数、名字、嵌套结构与代码长度，然后逐两字节比较。第一个字节建立原 opcode → 标准 opcode；参数只允许已经证明的 BINARY_OP 子操作重排，其他参数不同立即报错。冲突或缺项不得猜补。

本包 `config/opcodeMap.json` 是当时多模块对照取证得到的 86 项 opcode 与 17 项 BINARY_OP 参数映射，属于已观察到的子集，**不是完整虚拟机表**。它足以处理当前真实目标。新目标若 KeyError，应重新取得映射，不放行未知字节。

新增指令需要标准 opcode 的反向映射；要求一一对应，索引和 opcode 不混用。当前尾部使用 PUSH_NULL、LOAD_NAME、LOAD_CONST、BUILD_MAP、PRECALL、CALL、CACHE 与 POP_TOP。

## 6. 从零开始：最小修改 marshal 与模块尾部

不使用开发机 Python 3.12/3.13 编译目标 3.11 代码对象。xdis 提供离线数据表示，原 marshal 字节是维护基准。

`RootSpanReader` 在读取根代码对象时记录其十个 marshal 对象字段的字节区间。只改三个字段：co_code、co_consts、co_names；其他标量字段、嵌套代码、行号表及原引用编号按原字节保留。已有 FLAG_REF 标志保持，新增字面量**不登记引用**，避免原对象引用编号整体偏移。

目标末尾标准化后必须是 `LOAD_CONST None; RETURN_VALUE`，且顶层异常表/自由变量/闭包变量符合当前约束。保留最后四字节，在它们前面插入：

```text
PUSH_NULL
LOAD_NAME exec
LOAD_CONST bootstrapSource
LOAD_CONST 'compressedLibrary'
LOAD_CONST compressedSoBytes
BUILD_MAP 1
PRECALL 2
CACHE
CALL 2
CACHE
CACHE
CACHE
CACHE
POP_TOP
# 原来的 LOAD_CONST None / RETURN_VALUE 保持
```

效果等同：

```python
exec(bootstrapSource, {'compressedLibrary': compressedSoBytes})
```

V5 插入 28 字节，栈峰 5，原模块 co_stacksize=6，无需提高栈元数据。新增常量和名称索引都限制在单字节范围；不实现无依据的 EXTENDED_ARG 通用插入。原跳转不能跨入新增区域，否则拒绝。BUILD_MAP 必须是 1；若传空字典，源码会找不到压缩库。

构建后重新解码真实成品，逐字段比较原常量、原指令前缀、原元数据与新增尾部，并用标准化反汇编检查 CALL/CACHE 布局。这是直接检查真实生产输入，不执行游戏或合成场景。

### 6.1 为什么把 SO 放进 bytes 而非 hex 源码

旧版本把压缩 SO 转十六进制放进源码，宿主需要编译约 487 万字符。V4/V5 改成同一 marshal 的独立 bytes 常量，经 globals 传入，宿主只编译约 1 万字符的小引导。V5 源码为 10,927 字符、13,299 UTF-8 字节，压缩库为 2,430,994 字节。

这项优化消除了不必要开销，但它不是本次最终根因。真实根因由 V4 运行哨兵确认在路径检查，见第 8 节。

## 7. 从零开始：宿主内正式引导

完整源码见 `src/runtimeBootstrap.py`，与 V5 维护模板一致。主要顺序：

1. 在 sys 上先设置 `__endPoemLocalPatchLoadingV1__` 哨兵，同解释器只尝试一次。
2. 导入内置 posix，按实际调用结果使用文件接口，不靠 `__module__` 名称猜兼容。
3. 用 posix.open/read/close 读取 `/proc/self/status`，检查四个 UID 一致且为应用；cmdline 必须为固定官服主进程。
4. 逐层核对私有路径、系统别名、所有者和权限。
5. 由宿主创建 EndPoem、run、run/state 和 code 子目录，权限请求 0700。
6. 延迟导入 hashlib、zlib，解压固定 bytes，核对 SO 长度与 SHA-256。
7. 以 O_EXCL/O_NOFOLLOW/O_CLOEXEC 独占创建临时库，处理短写，关闭描述符。
8. 库请求 0444 权限，实际可被 umask 收紧为 0400；只要无写权限且所有者等检查通过即可。
9. 通过 lstat、打开描述符 fstat 与读取后元数据的一致性及完整回读摘要验证库，然后 posix.replace 到固定内容地址文件名。
10. 调用引擎装载接口一次；无论返回空值或异常都不盲目重试、不 dlclose。

唯一宿主私有输出根：

```text
/data/user/0/com.netease.cfxf/files/EndPoem/
  code/libEndPoem-<sha256>.so
  noRootResult-<pid>.txt
  run/state/
```

不读取其他私有账号文件。身份核验失败时不采用默认 UID，也不通过放宽目录权限“修复”。库已存在则验摘要和属性，不覆盖未知内容。

必要阶段状态用 repr 文本保存，不是 JSON；工具读取应使用可信本地数据解析而非 eval。批准根核验前错误只能向 stderr 输出，目录不存在不等于引导未执行。辅助状态写入失败记录 statePublishError 后停止后续落盘，但不阻断正式装载。

## 8. 真实失败定位：Root 与宿主的目录视角不同

V4 中 readPrivateMetadata 对任何祖先链接一概拒绝。Root 查询时 `/data/user/0` 看起来不是链接，但游戏进程的挂载视角中它是 UID0 持有、指向 `/data/data` 的系统链接。真实哨兵：

```text
candidateId=noRootPatchV4-1514be7193cf-4042f965cb3a9c62
stage=prepareRuntimeDirectory
status=failed
error=RuntimeError: 私有路径包含链接: /data/user/0
libraryLoadRequested=false
```

因此 V4 已执行到目录检查，并非被资源层截断或系统拒绝 SO。

V5 仅对这一确切情况允许定向解析：当前路径必须等于 `/data/user/0`，链接所有者必须 UID0，readlink 必须严格等于 `/data/data`；目标 lstat 必须是真实 root 目录，组/其他不可写。应用目录与 EndPoem 子树仍拒绝链接。宿主两个路径下应用 files 的 dev/ino 实际相同。

禁止“直接删掉全部链接检查”或“realpath 什么都接受”。这会改变安全边界，也掩盖真实根因。

另一个已查证事实：所分析磁盘读取分支采用 fopen → fileno/fstat → fread，以实际文件大小循环读剩余字节，没有按原清单 19,085 字节截断。静态磁盘分支并不证明每次实际选它，但没有依据再把旧长度截断当根因。

## 9. 在电脑从本包重建 V5

### 9.1 环境

推荐 Python 3.12（工具要求 Python >=3.10），Windows/WSL、Linux 或 macOS 均可按相同 Python 命令运行。固定依赖：

```text
xdis==6.1.8
cryptography==41.0.7
```

原验证环境为 Python 3.12，xdis 使用私有读取接口，升级其版本可能破坏 span 记录。不要为了消除告警擅自升级并宣称仍逐字节兼容。新环境可在独立 venv 中安装，电脑安装/联网由电脑端 Codex 执行。

```sh
python -m venv .venv
# Windows: .venv\Scripts\python.exe 替代下方 python
# Linux/macOS: .venv/bin/python 替代下方 python
python -m pip install -r requirements.txt
python -B tools/releaseTools.py verify
python -B tools/releaseTools.py extract --output work/inputs
python -B tools/buildPatch.py --original work/inputs/original.bin --library work/inputs/libEndPoem.so --output work/rebuilt
```

这里 extract 只离线取得原件、已编译 SO 和公开加载引导；不反编译 SO、不解密其内嵌业务脚本。源码仓库不包含重新编译 EndPoem 本体的材料；“从零实现”指加载工具的完整实现，不代表本体源码开放。

查看 `work/rebuilt/buildResult.json`：`matchesPublishedV5Bytes=true` 才能称资源逐字节复现；`matchesPublishedV5Source=true` 表示引导身份相同。不同 zlib 实现可能产生不同压缩字节，不能只凭解析成功冒称完整摘要一致。不同字节的输出没有原发布者签名，不得套用原签名。

### 9.2 固定身份

| 内容 | 字节数 | SHA-256 |
| --- | ---: | --- |
| 原件 | 19085 | 1514be7193cf5cbda3b6ba146c3afa0b9a55d163636959f63cc3f4d256176358 |
| V5 替换资源 | 2437404 | d4694b5582ccc63c1b553ac166fdf6e28c250977a47876f35a15c4fffe95637d |
| 编译 SO | 5225096 | c96d309cbb536def9d7bc72662655f78d5fd2c7b65b922513c73d0e0928fdafb |
| V5 引导 UTF-8 | 13299 | d82b3cdb842521ece72f413ba06f9eb785f3ea2ca651653fa925600dc22d380f |
| 原始 V5 ZIP | 2464671 | e57e80c2eac7727f7303ad2423edfae7876fcb6571211f967a7883b225a8c902 |

原 ZIP 内 SHA256SUMS 为固定四项：replacement、restore、README、buildManifest，顺序固定；签名消息为 `EndPoemNoRootPatch01` + NUL + SHA256SUMS 原始字节，Ed25519 验签。登记公钥内容在 config/publisherPublicKey.hex，公钥 SHA-256 为：

```text
3aa40ebe4503267fd8195174f80cc2562983e8cc371ab235bd917632dab71168
```

公钥可公开；私钥不在包里，不是重建加载工具的依赖。这里提供验签，不提供或复制原发布者签名私钥。后续新发行人需使用自己明确登记的身份，不能静默冒用原签名。

## 10. 安装、验证与恢复

1. 先退出官服，确认资源所属版本没有更新，备份设备原文件。
2. 将原始 V5 ZIP 中 replacement/0a 下的唯一文件覆盖第 4.1 节的固定 Android/data 路径。
3. 不另放 SO、不执行 Root 注入器、不复制本体源码，不改 APK、游戏补丁清单或系统策略。
4. 正常冷启动游戏。已导入模块不会因为磁盘文件替换自动重载；切换候选必须新进程。
5. 若失败，保留具体阶段/异常，先核对文件摘要，不同解释器环境以真实结果为准。
6. 恢复时退出游戏，使用 ZIP 的 restore 同路径原件；只适用固定版本，未知新版不允许恢复旧原件。

`engineLoadReturned/loadRequestReturned` 只证明加载调用返回；空符号也可能已经运行构造器，所以同会话禁止重试。V5 的原生启动证据在 validation/runtimeSummary.json，它额外确认了初始化字段，但没有取代视觉及实际功能验收。

历史排障桥和符号读取器未作为运行依赖收录。电脑上的构建校验不等于手机上的游戏实测。

## 11. 移植与常见问题

| 现象 | 应查内容 |
| --- | --- |
| 文件已替换但无状态目录 | 可能尚未导入、早期异常、路径校验失败；不能直接认定 SO 拒绝 |
| import posix 成功但 getuid 缺失 | 本宿主确实裁剪 getuid；使用真实 /proc UID 检查，不用默认值 |
| 普通 open 行为异常 | 宿主可能走资源层；正式引导用 posix 描述符 |
| stat 没有纳秒字段 | 用已提供的基础字段比较，不假定标准 Python 扩展完整 |
| 根路径出现 /data/user/0 链接 | 核对宿主视角与确切系统别名，按 V5 严格处理 |
| 日志文件无法读取 | 它在应用私有目录，尚无免 Root 导出功能，不承诺外部能读取 |
| SO 摘要或类型不符 | 拒绝加载，不覆盖未知同名文件 |
| O_EXCL 临时文件已存在 | 保留证据，不无条件覆盖；换新会话前分析失败与残留 |
| 接口返回空符号 | 可能已运行构造器，停止且禁止自动重试或卸载 |
| 系统/链接器拒绝 | 记录原始拒绝，不放宽 SELinux、挂载或 namespace |
| 新目标出现映射缺项 | 重新获取同版本 opcode 证据，不猜测 |

移植其他载荷必须确认其 ARM64 ABI、依赖、构造器行为、运行目录及完整摘要，改变当前固定配置需要新候选与新实机验收。移植其他宿主还必须重新确认格式、模块导入时机、opcode、原生接口和系统权限。当前构建器刻意限制同一固定目标，不能仅换包名宣称通用。

## 12. GitHub 发布结构与权限边界

源码和成品使用下列清晰结构，不上传整个原工程：

```text
README.md
AGENTS.md
LICENSE
LICENSES/
THIRD_PARTY.md
requirements.txt
.gitattributes
.gitignore
src/runtimeBootstrap.py
src/LICENSE
config/target.json
config/opcodeMap.json
config/publisherPublicKey.hex
tools/patchCodec.py
tools/buildPatch.py
tools/releaseTools.py
docs/fromZeroAndCodex.md
artifacts/EndPoemNoRootPatchV5.zip
artifacts/NOTICE.md
validation/runtimeSummary.json
validation/packagingValidation.json
FILE_MANIFEST.json
```

源码按目录展开存放，原始 V5 ZIP 保存在 `artifacts/`，二者的许可范围分别说明。新增的 GitHub Actions 工作流位于 `.github/workflows/`；电脑端验证汇总见 [测试记录](VALIDATION.md)。

加载工具、运行引导各文件的许可范围见 LICENSE 与 src/LICENSE；第三方依赖按上游许可使用，不把 GPL 依赖伪称成 MIT。EndPoem 成品不因此获得本体源码许可；宿主原始脚本 restore 与嵌在替换资源中的原模块也不是本工具作者的开源代码，不重新授权为本仓库源码。

<!-- 2026-11-28：整理为仓库使用文档，移除 Codex 交接指令和不存在的内嵌附件说明；保留原技术内容与历史验证范围。 -->
