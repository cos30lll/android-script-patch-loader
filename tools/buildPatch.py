"""在电脑端从固定原资源和已编译SO生成V5单文件补丁，不执行宿主代码。

加载器工具开源，SO仅作独立二进制输入；此构建器完全不依赖EndPoem本体源码。
只支持已核验目标，拒绝未知原件、不同SO和重复插入；输出不可写回输入目录。
"""
from pathlib import Path
import argparse
import ast
import hashlib
import json
import zlib
from patchCodec import generatePatch

repositoryRoot = Path(__file__).resolve().parents[1]


def sha256(content):
    """返回内容摘要；不上传或隐式信任包内自带哈希。"""
    return hashlib.sha256(content).hexdigest()


def buildCandidate(original, library, template, profile):
    """核对固定输入后注入小源码和bytes常量，返回成品、源码及反汇编。

    对真实生产输入做资源往返，不调用compile/exec执行目标代码；普通开发机
    Python版本不用于创建游戏CodeType。压缩库保持bytes，源码上限32KiB。
    """
    if sha256(original) != profile['originalSha256'] or len(original) != profile['originalBytes']:
        raise ValueError('原资源不是固定已验证版本；不要使用未知游戏更新')
    if sha256(library) != profile['librarySha256'] or len(library) != profile['libraryBytes']:
        raise ValueError('SO不是V5固定独立二进制输入；移植需要新配置和重新实机验证')
    tree = ast.parse(template)
    if not isinstance(tree.body[-1], ast.Expr) or not isinstance(tree.body[-1].value, ast.Call) or tree.body[-1].value.func.id != 'runBootstrap':
        raise ValueError('引导缺少runBootstrap入口')
    candidateId = 'noRootPatchV5-' + profile['originalSha256'][:12] + '-' + sha256(library + template.encode())[:16]
    source = template
    for name, value in {'__CANDIDATE_ID__': candidateId, '__LIBRARY_SHA256__': sha256(library),
                        '__LIBRARY_SIZE__': len(library)}.items():
        if source.count(name) != 1:
            raise ValueError('占位符数量异常: ' + name)
        source = source.replace(name, repr(value))
    if len(source.encode()) > 32768:
        raise ValueError('源码超过32KiB；不要把SO转成hex源码')
    ast.parse(source)
    compressed = zlib.compress(library, 9)
    if zlib.decompress(compressed) != library:
        raise ValueError('真实SO压缩往返失败')
    replacement, disassembly = generatePatch(original, source, compressed)
    return replacement, source, disassembly, candidateId


def main():
    """将生成物写入显式输出目录，保留原件和构建快照，不自动安装或启动游戏。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--original', type=Path, required=True)
    parser.add_argument('--library', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    options = parser.parse_args()
    outputRoot = options.output.resolve()
    for inputPath in (options.original, options.library):
        if inputPath.resolve().is_relative_to(outputRoot):
            raise ValueError('输出目录不能包含输入文件')
    if outputRoot.exists() and any(outputRoot.iterdir()):
        raise ValueError('输出目录非空，拒绝覆盖旧构建')
    profile = json.loads((repositoryRoot / 'config/target.json').read_text(encoding='utf-8'))
    original, library = options.original.read_bytes(), options.library.read_bytes()
    template = (repositoryRoot / 'src/runtimeBootstrap.py').read_text(encoding='utf-8')
    replacement, source, disassembly, candidateId = buildCandidate(original, library, template, profile)
    outputRoot.mkdir(parents=True, exist_ok=True)
    for directory, body in (('replacement', replacement), ('restore', original)):
        destination = outputRoot / directory / profile['resource']
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(body)
        if destination.read_bytes() != body:
            raise ValueError('产物回读不符')
    (outputRoot / 'bootstrapGenerated.py').write_text(source, encoding='utf-8')
    (outputRoot / 'moduleTailDisassembly.txt').write_text(disassembly, encoding='utf-8')
    result = {'candidateId': candidateId, 'replacementBytes': len(replacement),
              'replacementSha256': sha256(replacement), 'bootstrapSha256': sha256(source.encode()),
              'matchesPublishedV5Bytes': sha256(replacement) == profile['replacementSha256'],
              'matchesPublishedV5Source': sha256(source.encode()) == profile['bootstrapSha256'],
              'zlibVersion': zlib.ZLIB_VERSION, 'zlibRuntimeVersion': zlib.ZLIB_RUNTIME_VERSION,
              'executedTargetCode': False, 'deployedToGame': False,
              'publisherSignatureCreated': False}
    # zlib实现可能影响外层压缩字节；只有完整摘要相同才允许称“逐字节复现”。
    (outputRoot / 'buildResult.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
