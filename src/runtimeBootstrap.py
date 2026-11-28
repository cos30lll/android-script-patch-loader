"""固定免Root正式加载入口：原生描述符IO、完整摘要校验和一次性引擎装载。

只在批准的EndPoem子树写库和必要失败状态，不使用Root预部署或外部进程。
宿主的普通open属于定制环境；内核身份、文件校验及写出统一使用posix描述符，
不以静态登记/函数__module__名称替代实际操作结果，也不修改宿主全局os。
"""
import sys

runtimeRoot = '/data/user/0/com.netease.cfxf/files/EndPoem'
runRoot = runtimeRoot + '/run'
stateRoot = runRoot + '/state'
codeRoot = runtimeRoot + '/code'
candidateId = __CANDIDATE_ID__
libraryHash = __LIBRARY_SHA256__
librarySize = __LIBRARY_SIZE__
# compressedLibrary由同一资源的bytes常量直接传入隔离globals；不在源码中展开
# 数百万字符的hex字面量，也不读取外部载荷。解包后仍核对固定长度与完整SHA-256。


def readKernelFile(path, maxBytes):
    """用内核描述符有界读取固定/proc身份文件，避开宿主普通open的资源层行为。"""
    descriptor = posix.open(path, posix.O_RDONLY | posix.O_CLOEXEC | posix.O_NOFOLLOW)
    try:
        blocks = []
        totalBytes = 0
        while True:
            block = posix.read(descriptor, min(4096, maxBytes + 1 - totalBytes))
            if not block:
                return b''.join(blocks)
            totalBytes += len(block)
            if totalBytes > maxBytes:
                raise RuntimeError('内核身份文件超过固定上限')
            blocks.append(block)
    finally:
        posix.close(descriptor)


def readProcessUid():
    """核对四个内核UID；仅在一致应用身份时继续，不依赖裁剪掉的getuid。"""
    for line in readKernelFile('/proc/self/status', 65536).splitlines():
        if line.startswith(b'Uid:'):
            values = line.split()[1:]
            if len(values) != 4 or not all(value.isdigit() for value in values):
                raise RuntimeError('内核UID格式无效')
            userIds = tuple(int(value) for value in values)
            if userIds[0] < 10000 or any(value != userIds[0] for value in userIds):
                raise RuntimeError('不是一致的应用UID')
            return userIds[0]
    raise RuntimeError('内核未提供UID')


def readPrivateMetadata(path):
    """逐层核对批准子树，只有已实测的Android主用户系统别名允许定向解析。

    PID14870的宿主挂载视角中/data/user/0是root持有、指向/data/data的链接，
    与Root查询视角不同。只接受这个确切别名及root持有、不可由组/其他用户写的
    目标目录；应用目录和EndPoem子树仍完全拒绝链接。保留原逻辑路径供原生模块
    使用，不把其他私有路径加入读写范围，也不调用全局realpath放行任意链接。
    POSIX类型掩码来自固定Android/Linux文件ABI，不依赖另一个Python stat模块。
    """
    if path != runtimeRoot and not path.startswith(runtimeRoot + '/'):
        raise RuntimeError('路径不在批准子树')
    components = path.split('/')[1:]
    if not components or any(part in ('', '.', '..') for part in components):
        raise RuntimeError('私有路径不是规范绝对路径')
    currentPath = ''
    for index, component in enumerate(components):
        currentPath += '/' + component
        metadata = posix.lstat(currentPath)
        fileType = metadata.st_mode & 0o170000
        if fileType == 0o120000:
            # Android系统目录别名是唯一例外，不接受任意root链接或相对/其他目标。
            if currentPath != '/data/user/0' or metadata.st_uid != 0 or posix.readlink(currentPath) != '/data/data':
                raise RuntimeError('私有路径包含未批准链接: ' + currentPath)
            metadata = posix.lstat('/data/data')
            fileType = metadata.st_mode & 0o170000
            if fileType != 0o040000 or metadata.st_uid != 0 or metadata.st_mode & 0o022:
                raise RuntimeError('系统主用户目录目标边界不符')
        if index != len(components) - 1 and fileType != 0o040000:
            raise RuntimeError('私有路径祖先不是目录: ' + currentPath)
    return metadata


def requirePrivateDirectory(path, userId):
    """单层创建并核对内核所有者/类型/0700边界，失败不改权限强行放行。"""
    try:
        metadata = readPrivateMetadata(path)
    except FileNotFoundError:
        posix.mkdir(path, 0o700)
        metadata = readPrivateMetadata(path)
    if metadata.st_mode & 0o170000 != 0o040000 or metadata.st_uid != userId or metadata.st_mode & 0o077:
        raise RuntimeError('私有目录边界不符: uid=' + str(metadata.st_uid) +
                           ', mode=' + oct(metadata.st_mode) + ', path=' + path)


def writeExclusive(path, content, mode):
    """原生独占写出并处理短写，始终关闭描述符；不覆盖未知临时文件。"""
    descriptor = posix.open(path, posix.O_WRONLY | posix.O_CREAT | posix.O_EXCL |
                            posix.O_NOFOLLOW | posix.O_CLOEXEC, mode)
    try:
        offset = 0
        while offset < len(content):
            writtenBytes = posix.write(descriptor, content[offset:])
            if writtenBytes <= 0:
                raise RuntimeError('原生文件写入未前进')
            offset += writtenBytes
    finally:
        posix.close(descriptor)


def reportError(message):
    """只输出一次必要失败信息，不依赖traceback/json等可选模块。"""
    stream = getattr(sys, '__stderr__', None) or getattr(sys, 'stderr', None)
    if stream is not None:
        try:
            stream.write(message + '\n')
            stream.flush()
        except BaseException:
            # 原始stderr可能也被宿主关闭；不为日志启动进程、联网或重复加载。
            return


def publishResult(result):
    """批准根核验后先落必要状态；日志故障明确记录，但不再阻断正式装载。

    使用repr纯文本，取消json/time导入和普通open/x模式依赖。一个会话出现写日志
    错误便停止后续落盘尝试，错误保留在哨兵内并向stderr报告；不重试库装载。
    """
    if not result.get('canPublish', False):
        return
    try:
        resultPath = runtimeRoot + '/noRootResult-' + str(result['pid']) + '.txt'
        temporaryPath = resultPath + '.tmp'
        writeExclusive(temporaryPath, (repr(result) + '\n').encode('utf-8'), 0o600)
        posix.replace(temporaryPath, resultPath)
    except BaseException as error:
        result['canPublish'] = False
        result['statePublishError'] = type(error).__name__ + ': ' + str(error)
        reportError('EndPoem noRoot state publish failed: ' + result['statePublishError'])


def fileIdentity(metadata):
    """仅比较实际原生stat基础字段，不假定纳秒扩展存在。"""
    return (metadata.st_dev, metadata.st_ino, metadata.st_size,
            metadata.st_mtime, metadata.st_ctime, metadata.st_uid, metadata.st_mode)


def verifyLibrary(path, userId):
    """核对路径、打开描述符和回读元数据的一致性，以及固定库完整SHA-256。

    O_NOFOLLOW防止叶节点链接，fstat确认真正读到的对象与路径校验为同一文件。
    普通open/资源加载器不参与校验；不降低大小、所有者及只读权限检查。
    """
    before = readPrivateMetadata(path)
    if before.st_mode & 0o170000 != 0o100000 or before.st_uid != userId or before.st_mode & 0o222:
        raise RuntimeError('库所有者/只读权限不匹配')
    if before.st_size != librarySize:
        raise RuntimeError('库长度不匹配')
    descriptor = posix.open(path, posix.O_RDONLY | posix.O_NOFOLLOW | posix.O_CLOEXEC)
    try:
        if fileIdentity(posix.fstat(descriptor)) != fileIdentity(before):
            raise RuntimeError('打开的库对象与已检查路径不同')
        digest = hashlib.sha256()
        totalBytes = 0
        while True:
            block = posix.read(descriptor, 262144)
            if not block:
                break
            totalBytes += len(block)
            if totalBytes > librarySize:
                raise RuntimeError('读取库超过固定长度')
            digest.update(block)
        if totalBytes != librarySize or digest.hexdigest() != libraryHash:
            raise RuntimeError('库长度或完整SHA-256不匹配')
        if fileIdentity(posix.fstat(descriptor)) != fileIdentity(before):
            raise RuntimeError('读取期间库发生变化')
    finally:
        posix.close(descriptor)
    if fileIdentity(readPrivateMetadata(path)) != fileIdentity(before):
        raise RuntimeError('校验期间库路径发生变化')


def prepareLibrary(userId, processId):
    """真实解包和回读固定内嵌库，不依赖旧Root目录，不覆盖未知同名文件。"""
    libraryPath = codeRoot + '/libEndPoem-' + libraryHash + '.so'
    try:
        readPrivateMetadata(libraryPath)
    except FileNotFoundError:
        if type(compressedLibrary) is not bytes:
            raise RuntimeError('内嵌压缩库不是二进制常量')
        libraryBytes = zlib.decompress(compressedLibrary)
        if len(libraryBytes) != librarySize or hashlib.sha256(libraryBytes).hexdigest() != libraryHash:
            raise RuntimeError('内嵌库解包或摘要不匹配')
        temporaryPath = codeRoot + '/library-' + str(processId) + '.tmp'
        # 直接以0444创建；已打开的只写描述符可完成本次写入，不需额外chmod调用。
        writeExclusive(temporaryPath, libraryBytes, 0o444)
        verifyLibrary(temporaryPath, userId)
        posix.replace(temporaryPath, libraryPath)
    verifyLibrary(libraryPath, userId)
    return libraryPath


def runBootstrap():
    """同一解释器仅一次正式装载；取消按模块名称先验拒绝，按实际接口结果处理。"""
    global posix, hashlib, zlib
    sentinelName = '__endPoemLocalPatchLoadingV1__'
    if getattr(sys, sentinelName, None) is not None:
        return
    result = {'candidateId': candidateId, 'pid': None, 'uid': None,
              'mode': 'noRootEmbeddedPatch', 'stage': 'nativeFileInterface', 'status': 'running',
              'canPublish': False, 'libraryLoadRequested': False, 'libraryInitializationVerified': False}
    setattr(sys, sentinelName, result)
    try:
        import posix
        # 不要求__module__必须等于某个字符串；函数名称不是可用性或文件安全证明。
        for name in ('getpid', 'lstat', 'mkdir', 'replace', 'open', 'read', 'write', 'close', 'fstat'):
            if not callable(getattr(posix, name, None)):
                raise RuntimeError('缺少必要原生文件接口: ' + name)
        result['pid'] = posix.getpid()
        # 读取内核Uid行，不用/proc目录所有者推断UID；进程不可转储时目录所有者
        # 可能变化。四UID和完整进程名必须在创建运行文件或解包装载前全部通过。
        result['stage'] = 'processIdentity'
        result['uid'] = readProcessUid()
        if readKernelFile('/proc/self/cmdline', 65536).split(b'\0', 1)[0] != b'com.netease.cfxf':
            raise RuntimeError('不是固定官服主进程')
        result['stage'] = 'prepareRuntimeDirectory'
        result['checkedPath'] = runtimeRoot
        requirePrivateDirectory(runtimeRoot, result['uid'])
        result['canPublish'] = True
        publishResult(result)
        result['stage'] = 'prepareRuntimeSubdirectories'
        for path in (runRoot, stateRoot, codeRoot):
            result['checkedPath'] = path
            publishResult(result)
            requirePrivateDirectory(path, result['uid'])
        result['stage'] = 'libraryDependencies'
        publishResult(result)
        import hashlib
        import zlib
        result['stage'] = 'prepareLibrary'
        publishResult(result)
        libraryPath = prepareLibrary(result['uid'], result['pid'])
        result['libraryPath'] = libraryPath
        result['stage'] = 'resolveEngineInterface'
        publishResult(result)
        engineModule = __import__('MMyLighting')
        resolveSymbol = getattr(engineModule, 'O0O01004lIIl', None)
        if not callable(resolveSymbol):
            raise RuntimeError('固定引擎加载接口不可用')
        result['stage'] = 'engineLoadRequested'
        result['libraryLoadRequested'] = True
        publishResult(result)
        # 真正请求装载，但绝不按整数ABI调用JNI函数指针，不重试或卸载。
        symbolAddress = resolveSymbol(libraryPath, 'JNI_OnLoad')
        result['symbolResolved'] = bool(symbolAddress)
        result['stage'] = 'engineLoadReturned'
        result['status'] = 'loadRequestReturned' if symbolAddress else 'indeterminate'
        if not symbolAddress:
            result['error'] = '符号为空；构造器可能已执行，本会话禁止重试或卸载'
    except BaseException as error:
        result['status'] = 'failed'
        result['error'] = type(error).__name__ + ': ' + str(error)
        reportError('EndPoem noRoot failed at ' + result['stage'] + ': ' + result['error'])
    finally:
        publishResult(result)


runBootstrap()