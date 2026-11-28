"""在电脑端核验原V5发布包并提取固定构建输入；不安装、不启动、不执行资源内容。

只读取白名单ZIP成员，不使用extractall；发布者私钥绝不属于源码依赖。
提取的libEndPoem.so是用户明确准许公开的成品，不是其本体源码。
"""
from pathlib import Path
from zipfile import ZipFile
import argparse
import hashlib
import json
import zlib
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from patchCodec import decodePatch

repositoryRoot = Path(__file__).resolve().parents[1]
Domain = b'EndPoemNoRootPatch01\0'
PublicKeyFingerprint = '3aa40ebe4503267fd8195174f80cc2562983e8cc371ab235bd917632dab71168'
ExpectedZipHash = 'e57e80c2eac7727f7303ad2423edfae7876fcb6571211f967a7883b225a8c902'
ResourceName = '0a/0acd3ce7da64a9d78fbe9ab330c576f2'
SignedNames = ('replacement/' + ResourceName, 'restore/' + ResourceName, 'README.md', 'buildManifest.json')
DeliveredNames = set(SignedNames) | {'SHA256SUMS', 'publisherSignature.bin', 'publisherVerification.json'}


def readVerifiedRelease(archivePath):
    """固定ZIP完整摘要、公钥指纹、Ed25519名单和每项真实内容全部匹配才返回。

    固定七项、单项/总量上限拒绝重复条目、路径穿越和异常大压缩输入；只读数据，
    不运行载荷或将二进制当作源码。返回dict用于核验或显式输入提取。
    """
    archiveBytes = archivePath.read_bytes()
    if hashlib.sha256(archiveBytes).hexdigest() != ExpectedZipHash:
        raise ValueError('发布ZIP不是已独立记录的V5版本')
    public = bytes.fromhex((repositoryRoot / 'config/publisherPublicKey.hex').read_text(encoding='utf-8').strip())
    if hashlib.sha256(public).hexdigest() != PublicKeyFingerprint:
        raise ValueError('登记公钥指纹不同')
    with ZipFile(archivePath) as archive:
        rows = archive.infolist()
        if len(rows) != 7 or {row.filename for row in rows} != DeliveredNames:
            raise ValueError('发布名单不同或包含重复条目')
        if any(row.file_size > 8000000 for row in rows) or sum(row.file_size for row in rows) > 12000000:
            raise ValueError('发布包解压长度超出固定预算')
        files = {row.filename: archive.read(row) for row in rows}
    checksum = ''.join(hashlib.sha256(files[name]).hexdigest() + '  ' + name + '\n' for name in SignedNames).encode()
    if checksum != files['SHA256SUMS']:
        raise ValueError('四项受签内容摘要不符')
    Ed25519PublicKey.from_public_bytes(public).verify(files['publisherSignature.bin'], Domain + checksum)
    return files


def extractInputs(files, outputRoot):
    """从已验签成品恢复原件、已编译SO和引导，逐项核对后只写空的显式目录。

    不反编译SO、不解出其内嵌业务脚本；marshal仅由xdis离线解析，绝不exec。
    输出便于重建补丁，不承诺能够从闭源SO重建EndPoem本体。
    """
    if outputRoot.is_symlink() or (outputRoot.exists() and any(outputRoot.iterdir())):
        raise ValueError('输出目录为链接或非空，拒绝覆盖')
    profile = json.loads((repositoryRoot / 'config/target.json').read_text(encoding='utf-8'))
    original = files['restore/' + ResourceName]
    replacement = files['replacement/' + ResourceName]
    code = decodePatch(replacement)
    source, key, compressed = code.co_consts[-3:]
    if type(source) is not str or key != 'compressedLibrary' or type(compressed) is not bytes:
        raise ValueError('V5尾部常量结构不同')
    library = zlib.decompress(compressed)
    for body, expected in ((original, profile['originalSha256']),
                           (replacement, profile['replacementSha256']),
                           (library, profile['librarySha256']),
                           (source.encode(), profile['bootstrapSha256'])):
        if hashlib.sha256(body).hexdigest() != expected:
            raise ValueError('提取内容与固定摘要不符')
    if len(library) != profile['libraryBytes']:
        raise ValueError('库长度不符')
    outputRoot.mkdir(parents=True, exist_ok=True)
    for name, body in {'original.bin': original, 'libEndPoem.so': library,
                       'bootstrapPublished.py': source.encode()}.items():
        with (outputRoot / name).open('xb') as output:
            output.write(body)
    return {'originalBytes': len(original), 'libraryBytes': len(library),
            'bootstrapBytes': len(source.encode()), 'executedTargetCode': False,
            'endPoemBodySourceIncluded': False}


def main():
    """verify仅验签；extract额外写显式指定目录，不触发任何设备操作。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('verify', 'extract'))
    parser.add_argument('--archive', type=Path, default=repositoryRoot / 'artifacts/EndPoemNoRootPatchV5.zip')
    parser.add_argument('--output', type=Path)
    options = parser.parse_args()
    files = readVerifiedRelease(options.archive)
    result = {'signatureVerified': True, 'archiveSha256': ExpectedZipHash,
              'endPoemBodySourceIncluded': False}
    if options.action == 'extract':
        if options.output is None:
            parser.error('extract需要显式--output')
        result['inputs'] = extractInputs(files, options.output)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()