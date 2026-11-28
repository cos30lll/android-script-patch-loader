# Android Script Patch Loader [ECAPI 中转站](https://ecmod.zhake.win)的许愿编程生成

通过脚本补丁在《超凡先锋》Android 版中加载 EndPoem 的工具，提供补丁构建、验签和运行时引导源码。EndPoem 本体仅提供编译产物。

适配 5.5（versionCode 103）、ARM64、脚本资源版本 `202611271658`。V5 已有冷启动、原生库加载和绘制初始化的实机记录；测试用过 Root，全程免 Root 尚未验证。菜单、登录和具体功能的验证情况见[测试记录](docs/VALIDATION.md)。

## 怎么用

准备 Python 3.12，在虚拟环境中安装依赖，然后在仓库根目录运行：

```sh
python -m pip install -r requirements.txt
python -B tools/releaseTools.py verify
python -B tools/releaseTools.py extract --output work/inputs
python -B tools/buildPatch.py --original work/inputs/original.bin --library work/inputs/libEndPoem.so --output work/rebuilt
```

补丁输出到 `work/rebuilt/`。环境配置、手机使用和恢复方法见[构建与使用](docs/BUILD.md)。游戏更新后需重新适配。

## 文档

- [构建与使用](docs/BUILD.md) · [实现原理](docs/ARCHITECTURE.md)
- [测试记录](docs/VALIDATION.md) · [第三方依赖](THIRD_PARTY.md)

离线工具采用 [GPL-2.0-or-later](LICENSE)，运行时引导采用 [MIT](src/LICENSE)。EndPoem 成品和宿主脚本资源的归属见[二进制说明](artifacts/NOTICE.md)。

<!-- 文档整理：2026-11-28。 -->
