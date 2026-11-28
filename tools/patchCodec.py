"""固定资源的离线编解码、根marshal字段定位与最小模块尾部插入。

从已实测V5格式实现提取，仅xdis解析数据，不创建函数、不执行宿主字节码。
不依赖EndPoem本体源码、Android Root部署工具或原工程证据目录。
"""
from pathlib import Path
import copy
import io
import json
import struct
import zlib
from xdis import Bytecode, get_opcode_module
from xdis.codetype.code311 import Code311
from xdis.unmarshal import load_code, _VersionIndependentUnmarshaller

repositoryRoot = Path(__file__).resolve().parents[1]

def walkCodes(code):
    """只遍历解析后的代码数据；不构造函数或导入目标模块。"""
    yield code
    for value in code.co_consts:
        if isinstance(value, Code311):
            yield from walkCodes(value)

def normalize(code, opcodeMap, binaryMap):
    """保留代码对象全部元数据，只替换已证实的 opcode 与二元运算参数。"""
    result = copy.deepcopy(code)
    for child in walkCodes(result):
        body = bytearray(child.co_code)
        for offset in range(0, len(body), 2):
            body[offset] = opcodeMap[body[offset]]
            if body[offset] == 122:
                body[offset + 1] = binaryMap[body[offset + 1]]
        child.co_code = bytes(body)
    return result

def decodePatch(packed):
    """按既有资源读取格式解压，验证长度尾、magic 后只返回可遍历的数据对象。

    格式来自固定版本实际资源；长度尾、压缩层或magic异常立即拒绝，
    不回退其他版本原件。此函数仅离线返回xdis数据，不运行目标。
    """
    if len(packed) <= 8:
        raise ValueError('补丁过短')
    lengthText = bytes(value ^ 0x53 for value in packed[-8:])
    if not lengthText.isdigit() or int(lengthText) != len(packed) - 8:
        raise ValueError('补丁长度尾不匹配')
    length = len(packed) - 8
    prefix = min(length, 128 - length % 37)
    decoded = zlib.decompress(bytes(value ^ 0x99 for value in packed[:prefix]) + packed[prefix:-8])
    if decoded[:4] != b'\xa7\r\r\n':
        raise ValueError('补丁 magic 不匹配')
    return load_code(io.BytesIO(decoded[8:]), 3495, code_objects={})

class RootSpanReader(_VersionIndependentUnmarshaller):
    """只在xdis解析时记录根对象字段的原始字节范围；不执行/创建任何Python函数。

    使用当前已安装xdis的私有读接口是明确兼容边界：字段数量/标签及往返结构都要
    再核对，接口变化直接拒绝构建，不靠猜测去定位二进制字节。
    """
    def __init__(self, body):
        super().__init__(io.BytesIO(body), 3495, False, code_objects={})
        self.depth = 0
        self.spans = []

    def r_object(self, bytes_for_s=False):
        """bytes_for_s为xdis规定参数名；仅记录根code直接包含的marshal对象。"""
        start = self.fp.tell()
        self.depth += 1
        try:
            return super().r_object(bytes_for_s)
        finally:
            self.depth -= 1
            if self.depth == 1:
                self.spans.append((start, self.fp.tell()))

def unpackResource(packed):
    """严格核对既有长度尾、压缩层及magic；失败不回退归档旧版本。"""
    decodePatch(packed)
    size = len(packed) - 8
    prefixSize = min(size, 128 - size % 37)
    return zlib.decompress(bytes(value ^ 0x99 for value in packed[:prefixSize]) + packed[prefixSize:-8])

def packResource(body):
    """按已证实的读取格式逆向封装，保留原8字节头；不改资源清单或校验策略。"""
    compressed = zlib.compress(body, 9)
    size = len(compressed)
    if size > 99999999:
        raise ValueError('压缩内容超过长度尾范围')
    prefixSize = min(size, 128 - size % 37)
    return bytes(value ^ 0x99 for value in compressed[:prefixSize]) + compressed[prefixSize:] + bytes(
        value ^ 0x53 for value in ('%08d' % size).encode('ascii'))

def literalUnicode(text):
    """只编码一个不登记引用的unicode值，避免改变后续原始marshal引用序号。"""
    body = text.encode('utf-8')
    return b'u' + struct.pack('<i', len(body)) + body

def appendTupleItems(original, items, count):
    """保留原tuple引用标志并追加未登记引用的值，不改变已有对象编号。

    items已由调用方编码成独立marshal字面量。短tuple总数超过255时只改为普通
    tuple头，原条目字节不动；此转换同样保留FLAG_REF，防止后续引用发生错位。
    """
    kind = original[0] & 127
    newCount = count + len(items)
    if kind == ord(')') and original[1] == count:
        if newCount <= 255:
            header = original[:1] + bytes([newCount])
        else:
            header = bytes([(original[0] & 128) | ord('(')]) + struct.pack('<i', newCount)
        return header + original[2:] + b''.join(items)
    if kind == ord('(') and struct.unpack_from('<i', original, 1)[0] == count:
        return original[:1] + struct.pack('<i', newCount) + original[5:] + b''.join(items)
    raise ValueError('根tuple表示不符合已验证结构')

def sameObject(left, right):
    """递归比较实际输入输出的原有代码与常量；只做静态布局检查，不执行模拟对象。"""
    if isinstance(left, Code311):
        if not isinstance(right, Code311):
            return False
        fields = ('co_argcount', 'co_posonlyargcount', 'co_kwonlyargcount', 'co_nlocals',
                  'co_stacksize', 'co_flags', 'co_code', 'co_names', 'co_varnames',
                  'co_freevars', 'co_cellvars', 'co_filename', 'co_name', 'co_qualname',
                  'co_firstlineno', 'co_linetable', 'co_exceptiontable')
        return all(getattr(left, field) == getattr(right, field) for field in fields) and sameObject(left.co_consts, right.co_consts)
    if type(left) is not type(right):
        return False
    if isinstance(left, (tuple, list)):
        return len(left) == len(right) and all(sameObject(a, b) for a, b in zip(left, right))
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(sameObject(left[key], right[key]) for key in left)
    return left == right

def generatePatch(packed, bootstrap, compressedLibrary=None):
    """保留固定模块并在尾部执行小源码，可把固定压缩库作为二进制globals值传入。

    compressedLibrary只接受bytes或None：库数据放在marshal常量而不是源码字符串中，
    宿主编译器因此不再扫描数百万字符的十六进制字面量。未提供时保持历史Root
    变换逐字节一致；两条路径都不执行源码，不创建开发机版本的游戏代码对象。
    返回资源字节与定向反汇编；实际宿主兼容与装载仍须用户新进程验证。
    """
    if compressedLibrary is not None and type(compressedLibrary) is not bytes:
        raise TypeError('压缩库必须是独立二进制常量')
    body = unpackResource(packed)
    reader = RootSpanReader(body[8:])
    raw = reader.load()
    if len(reader.spans) != 10 or reader.fp.tell() != len(body) - 8:
        raise ValueError('根marshal结构或尾部长度不符合当前版本')
    if raw.co_filename != 'gclient/init_client.py' or raw.co_exceptiontable or raw.co_freevars or raw.co_cellvars:
        raise ValueError('目标模块顶层不符合已确认边界')
    mapping = json.loads((repositoryRoot / 'config/opcodeMap.json').read_text(encoding='utf-8'))
    opcodeMap = {int(key): value for key, value in mapping['opcode'].items()}
    binaryMap = {int(key): value for key, value in mapping['binary'].items()}
    inverse = {value: key for key, value in opcodeMap.items()}
    if len(inverse) != len(opcodeMap):
        raise ValueError('opcode映射不是一一对应')
    normal = normalize(raw, opcodeMap, binaryMap)
    if normal.co_code[-4:] != bytes([100, 1, 83, 0]) or raw.co_consts[1] is not None:
        raise ValueError('目标模块末尾不是已验证的None返回')
    extraValues = (bootstrap,) if compressedLibrary is None else (bootstrap, 'compressedLibrary', compressedLibrary)
    if len(raw.co_consts) + len(extraValues) > 256 or len(raw.co_names) > 255 or 'exec' in raw.co_names:
        raise ValueError('当前尾部插入索引边界变化')
    # 只构造exec(source, globals)；二进制库由LOAD_CONST直接放入独立字典，不经源码编译。
    # 新路径栈峰为5，原模块固定为6；拒绝栈容量不足而非悄悄改原代码元数据。
    if raw.co_stacksize < (3 if compressedLibrary is None else 5):
        raise ValueError('原模块栈容量不足以容纳固定入口')
    instructions = [(2, 0), (101, len(raw.co_names)), (100, len(raw.co_consts))]
    if compressedLibrary is not None:
        instructions += [(100, len(raw.co_consts) + 1), (100, len(raw.co_consts) + 2)]
    instructions += [(105, 0 if compressedLibrary is None else 1),
                     (166, 2), (0, 0), (171, 2), (0, 0), (0, 0), (0, 0), (0, 0), (1, 0)]
    # 新增常量不带FLAG_REF，已有指令/跳转/嵌套代码/异常表与引用编号全部保留。
    extraLiterals = [literalUnicode(bootstrap)]
    if compressedLibrary is not None:
        extraLiterals += [literalUnicode('compressedLibrary'),
                          b's' + struct.pack('<i', len(compressedLibrary)) + compressedLibrary]
    insertion = bytes(value for opcode, argument in instructions for value in (inverse[opcode], argument))
    newCode = raw.co_code[:-4] + insertion + raw.co_code[-4:]
    marshalBody = body[8:]
    codeSpan, constSpan, nameSpan = reader.spans[:3]
    if marshalBody[codeSpan[0]] & 127 != ord('s'):
        raise ValueError('co_code不是独立bytes对象')
    replacementsBySpan = [
        (codeSpan, marshalBody[codeSpan[0]:codeSpan[0] + 1] + struct.pack('<i', len(newCode)) + newCode),
        (constSpan, appendTupleItems(marshalBody[constSpan[0]:constSpan[1]], extraLiterals, len(raw.co_consts))),
        (nameSpan, appendTupleItems(marshalBody[nameSpan[0]:nameSpan[1]], [literalUnicode('exec')], len(raw.co_names))),
    ]
    for (start, end), replacement in reversed(replacementsBySpan):
        marshalBody = marshalBody[:start] + replacement + marshalBody[end:]
    generated = packResource(body[:8] + marshalBody)
    checked = decodePatch(generated)
    if (checked.co_code != newCode or checked.co_names != raw.co_names + ('exec',) or
            not sameObject(raw.co_consts, checked.co_consts[:-len(extraValues)]) or
            checked.co_consts[-len(extraValues):] != extraValues):
        raise ValueError('候选往返读取不保持原代码/常量/名称或二进制库')
    for field in ('co_argcount', 'co_posonlyargcount', 'co_kwonlyargcount', 'co_nlocals', 'co_stacksize',
                  'co_flags', 'co_varnames', 'co_freevars', 'co_cellvars', 'co_filename', 'co_name',
                  'co_qualname', 'co_firstlineno', 'co_linetable', 'co_exceptiontable'):
        if getattr(raw, field) != getattr(checked, field):
            raise ValueError('无关代码字段发生变化: ' + field)
    checkedNormal = normalize(checked, opcodeMap, binaryMap)
    normalizedInstructions = list(Bytecode(checkedNormal, get_opcode_module((3, 11))))
    oldEnd = len(raw.co_code) - 4
    for instruction in normalizedInstructions:
        if instruction.opname.startswith('<'):
            raise ValueError('生成反汇编包含未知指令')
        if instruction.opcode in get_opcode_module((3, 11)).hasjrel + get_opcode_module((3, 11)).hasjabs:
            if isinstance(instruction.argval, int) and instruction.argval > oldEnd:
                raise ValueError('既有跳转跨越插入区边界')
    disassembly = chr(10).join('%d %s arg=%s' % (op.offset, op.opname, op.arg) for op in normalizedInstructions if op.offset >= oldEnd - 10) + chr(10)
    return generated, disassembly
