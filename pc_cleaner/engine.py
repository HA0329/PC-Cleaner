"""删除引擎。

职责：
- 把一批 Target 执行删除，支持「进入回收站」或「永久删除」；
- 目录目标按 action 处理：清空内容（保留目录）或删除整个目录；
- 逐项容错：文件被占用/无权限时跳过并继续；
- 删除前做二次防御：拒绝磁盘根路径与受保护路径（即使扫描器漏判）；
- 清空 Windows 回收站（通过 shell32.SHEmptyRecycleBinW）；
- 提供简单的进度回调。

安全增强（v0.8.1）：
- 导入系统关键文件黑名单（SYSTEM_CRITICAL_FILES），拒绝删除。
- 使用 path.resolve() 解析真实路径，防止 .. 和符号链接绕过。
- 删除前重新执行保护检查（TOCTOU 防护）。
- 白名单清空例外（ALLOWED_CLEAR_ROOTS）：只允许清空*根目录本身*；位于白名单
  根之下的子项视作「正在清空的内容」，允许删除（否则系统 Temp 等永远清不干净）。
- shred 兼容 Windows：os.O_SYNC 在 Windows 上不存在，改为条件启用，并用
  fsync 保证落盘；覆写完成后由调用方删除文件。
- 非预期异常记录日志。

v0.9.2 改进：
- **实际释放量核算**：CLEAR 目标按删除前后体积差计入 ``freed``（此前用的是
  扫描时的估计值，被占用/受保护文件也算进去了，导致"释放了 400MB"实际只有 200MB）；
  ``audit`` 回调新增 ``freed`` 参数，审计日志不再恒为 0。
- **部分失败不再静默**：清空目录时若有子项被占用，返回 ``skipped`` 计数；
  一个子项都没删掉时计为 ``failed``，不再"假装成功"。
- **重解析点保护**：删除前拒绝符号链接 / junction（含链接自身），
  避免越界删到链接目标。
- 回收站恢复成功后清理对应的 ``$I`` 元数据文件，避免残留孤立记录。

v0.9.10 安全修复：
- **回收站不可用时不再静默永久删除**：此前 ``_delete_path`` 的条件写作
  ``mode is RECYCLE and HAS_SEND2TRASH``，条件不成立就直接落到「永久删除」——
  用户以为文件进了回收站（可撤销），实际被永久删除。现在回收站不可用时
  **一律拒绝删除并计入 failed**（``RECYCLE_UNAVAILABLE_REASON``），
  与 README「send2trash 是必需依赖，不再静默降级」的承诺一致。
- **删除计数与释放量如实**：目标在扫描后、删除前被外部删掉时记入 ``vanished``
  （不再算作 ``deleted``，也不再虚报 ``freed``）；``freed`` 统一按**删除前后
  实测体积差**计算，而不是扫描时的估计值。
"""

from __future__ import annotations

import ctypes
import logging
import os
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import Any, Callable

from .config import load_config
from .models import CleanMode, Target, TargetAction, TargetKind, format_size
from .rules import (
    SYSTEM_CRITICAL_FILES,  # 安全增强
    is_clear_root,
    is_clear_under_protected,
)

# ===========================================================================
# 可选依赖：send2trash
# ===========================================================================
try:  # 可选依赖：删除到回收站
    import send2trash
    HAS_SEND2TRASH = True
except Exception:  # noqa: BLE001
    send2trash = None
    HAS_SEND2TRASH = False


def recycle_available() -> bool:
    """是否支持删除到回收站。"""
    return HAS_SEND2TRASH


#: 请求了「进回收站」但 send2trash 不可用时的统一文案。
#: v0.9.10 安全修复：此前这种情况会**静默降级为永久删除**（见 _delete_path），
#: 与 README「send2trash 是必需依赖，不再静默降级为永久删除」的承诺矛盾：
#: 用户以为进回收站（可撤销），实际文件被永久删除且再也找不回来。
RECYCLE_UNAVAILABLE_REASON = (
    "请求「进回收站」但 send2trash 不可用（未安装或导入失败）："
    "已保留原文件，未做任何删除。请先 pip install send2trash，"
    "或用 --permanent 显式确认要永久删除。"
)


# ===========================================================================
# 日志配置
# ===========================================================================
logger = logging.getLogger("pc_cleaner.engine")
if not logger.handlers:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.WARNING)


# 进度回调类型
ProgressCB = Callable[[int, int, str], None]


# ===========================================================================
# 删除前的二次防御（安全增强）
# ===========================================================================
def _guard_path(
    path: Path,
    is_protected,
    action: TargetAction,
    *,
    allow_clear_under_protected: bool = False,
) -> None:
    """删除前的二次防御：拒绝磁盘根路径、系统关键文件、受保护路径。

    安全增强：
    - 首先使用 resolve() 解析真实路径（不要求存在），防止 .. 和符号链接绕过。
    - 检查是否系统关键文件黑名单。
    - 检查是否磁盘根。
    - 白名单清空目录（ALLOWED_CLEAR_ROOTS）：
        * CLEAR 动作：允许清空内容；
        * DELETE 动作：仅当路径**恰好等于**某个白名单根目录时拒绝删除目录本身；
        * 白名单根之下的子项 = 「正在被清空的内容」，放行交给后续删除
          （否则 C:\\Windows\\Temp 等白名单目录会永远清不干净）。
    - 受保护前缀下的清空白名单（ALLOWED_CLEAR_UNDER_PROTECTED）：
        * DELETE 动作默认一律拒绝，包括清空根之下的子目录；
        * 只有正在执行 CLEAR 的调用方显式传 ``allow_clear_under_protected=True``
          才放行子项，避免正常清空 System32\\LogFiles 时被整体挡住。
    - 受保护路径匹配使用传入的 is_protected 函数。
    """
    # 1. 解析真实路径（防止 .. 和符号链接）；不要求路径存在，避免误伤
    try:
        real = path.resolve(strict=False)
    except (OSError, ValueError):
        raise PermissionError(f"无法解析路径: {path}") from None

    # 2. 拒绝删除磁盘根路径
    if real == Path(real.anchor) or len(real.parts) <= 1:
        raise PermissionError(f"拒绝删除磁盘根路径: {real}")

    # 3. 系统关键文件黑名单检查
    if real.name.lower() in SYSTEM_CRITICAL_FILES:
        raise PermissionError(f"拒绝删除系统关键文件: {real}")

    # 4. 白名单清空例外（只允许清空内容；禁止删除白名单根目录本身）
    #
    # v0.9.8 安全修复：此处原先在 `is_clear_root(real)` 判断之后有一句无条件的
    # `return`，使白名单根**之下的子项**直接放行，第 5 步的 is_protected 永远
    # 不会被调用。结果 `C:\Windows\Temp\xwechat_files`、`C:\Windows\Temp\.git`
    # 这类"混在可清空缓存目录里的受保护名"会被真的删掉——正是 scanner.py
    # make_protect_check() 在 v0.9.3 专门修掉的那种「白名单整体短路」，
    # 引擎侧当时漏改了。
    #
    # 现在不再提前 return，一律落到第 5 步由 is_protected 判定：
    # make_protect_check() 对白名单根内的**普通缓存内容**返回 False（放行），
    # 只对真正混入的受保护名返回 True（拒绝），因此清空功能不受影响。
    if action is not TargetAction.CLEAR and is_clear_root(real):
        raise PermissionError(f"白名单目录只允许清空内容，拒绝删除整个目录: {real}")
    if (
        action is not TargetAction.CLEAR
        and not allow_clear_under_protected
        and is_clear_under_protected(real)
    ):
        raise PermissionError(
            f"受保护清空目录只允许清空内容，拒绝删除目录/子项: {real}"
        )

    # 5. 受保护路径检查
    if is_protected(real):
        raise PermissionError(f"受保护路径，拒绝删除: {real}")


# ===========================================================================
# 文件覆写（shred）
# ===========================================================================
def _shred_file(path: Path, passes: int = 1) -> None:
    """多遍随机覆写文件内容（不删除文件，删除由调用方负责）。

    Windows 兼容：``os.O_SYNC`` 在 Windows 上不存在，因此仅在平台提供时
    启用，并统一调用 ``os.fsync`` 强制物理落盘，保证覆写可靠性。

    passes：覆写遍数（默认 1，上限 7）。任何写入或 fsync 失败均抛出 OSError；
    调用方必须中止删除，不能在覆写未完成时继续永久删除。
    """
    if passes < 1:
        passes = 1
    passes = min(passes, 7)
    size = path.stat().st_size
    # Windows 上 os.open 必须显式加 O_BINARY，否则随机字节里的 \n 会被翻译成
    # \r\n 导致文件变长；POSIX 无此标志。
    flags = os.O_RDWR
    if hasattr(os, "O_BINARY"):
        flags |= os.O_BINARY
    if hasattr(os, "O_SYNC"):  # POSIX 可用；Windows 无此标志
        flags |= os.O_SYNC
    fd = os.open(str(path), flags)
    try:
        for _ in range(passes):
            os.lseek(fd, 0, os.SEEK_SET)
            remaining = size
            chunk = 1024 * 1024  # 1MB 块
            while remaining > 0:
                n = min(chunk, remaining)
                data = os.urandom(n)
                written = 0
                while written < n:
                    try:
                        count = os.write(fd, data[written:])
                    except InterruptedError:
                        continue
                    if count <= 0:
                        raise OSError("shred 写入未取得进展，覆写不完整")
                    written += count
                remaining -= n
            # fsync 失败意味着无法确认本轮覆写已提交到存储层；必须失败关闭。
            os.fsync(fd)
    finally:
        os.close(fd)


# ===========================================================================
# 删除单个文件/目录（TOCTOU 防护）
# ===========================================================================
def _unlink_file(path: Path) -> None:
    """删除单个文件；Windows 只读属性导致失败时先清属性再重试。"""
    try:
        os.unlink(str(path))
    except PermissionError:
        try:
            os.chmod(str(path), 0o700)
        except OSError:
            raise
        os.unlink(str(path))


def _iter_files_no_links(root: Path) -> list[Path]:
    """列出目录内的普通文件，**不跟随也不进入任何重解析点**。

    用于 ``--shred`` 预覆写：``Path.rglob`` 在 Windows 上可能把 junction 当作
    普通目录递归进去，导致覆写链接目标；这里显式剪枝。目录枚举/元数据检查失败
    会抛出异常，防止漏掉未覆写文件后仍递归删除整个目录。
    """
    from .scanner import is_reparse_point  # 延迟导入，避免循环依赖

    files: list[Path] = []
    # shred 是“全量覆写后才删除”的流程。枚举失败若被当作空目录，
    # 后续 rmtree 仍会删除未覆写的数据，因此这里必须向上抛出并中止删除。
    children = list(root.iterdir())
    for child in children:
        try:
            if is_reparse_point(child):
                continue
            if child.is_dir():
                files.extend(_iter_files_no_links(child))
            elif child.is_file():
                files.append(child)
        except OSError:
            raise
    return files


def _ensure_tree_safe(
    root: Path,
    is_protected,
    *,
    allow_clear_under_protected: bool = False,
) -> None:
    """在递归删除**任何内容之前**检查整棵树。

    ``_clear_dir_content`` 只检查直接子项；如果缓存目录里有一个普通项目目录，
    项目目录里再藏着 ``.git`` / 用户数据目录，旧实现会由 ``_rmtree`` 直接删掉
    整棵子树，绕过受保护检查。这里先完整预检：遇到受保护路径、系统关键文件
    或任何重解析点就整体拒绝，避免删掉一部分之后才发现禁区、留下半清空目录。
    """
    from .scanner import is_reparse_point  # 延迟导入，避免循环依赖

    stack = [root]
    while stack:
        cur = stack.pop()
        if is_reparse_point(cur):
            raise PermissionError(f"目录包含符号链接/junction，拒绝递归删除: {cur}")
        _guard_path(
            cur,
            is_protected,
            TargetAction.DELETE,
            allow_clear_under_protected=allow_clear_under_protected,
        )
        try:
            children = list(cur.iterdir())
        except OSError:
            raise
        for child in children:
            if is_reparse_point(child):
                raise PermissionError(f"目录包含符号链接/junction，拒绝递归删除: {child}")
            _guard_path(
                child,
                is_protected,
                TargetAction.DELETE,
                allow_clear_under_protected=allow_clear_under_protected,
            )
            try:
                if child.is_dir():
                    stack.append(child)
            except OSError:
                raise


def _rmtree(
    path: Path,
    is_protected=None,
    *,
    allow_clear_under_protected: bool = False,
) -> None:
    """删除整棵目录，但**绝不跟随/删除符号链接与 junction**。

    v0.9.17：不再调用 ``shutil.rmtree``。Python 3.12 在 Windows 上会把 junction
    当成普通目录递归，目标目录内只要有一个链接，就可能越界删除链接指向的数据；
    这与 SECURITY.md「符号链接 / junction 一律不删、不清空」冲突。这里手工遍历：
    遇到重解析点立即中止当前目录的删除（链接本身及其目标都保留）。

    v0.9.18：每一层都重新做 ``_guard_path`` / 受保护检查，修复“缓存目录里的
    普通项目目录嵌套 .git 等受保护子树被整体删掉”的问题。
    """
    from .scanner import is_reparse_point  # 延迟导入，避免循环依赖

    if is_reparse_point(path):
        raise PermissionError(f"拒绝删除符号链接/junction: {path}")
    if is_protected is not None:
        _guard_path(
            path,
            is_protected,
            TargetAction.DELETE,
            allow_clear_under_protected=allow_clear_under_protected,
        )
    try:
        children = list(path.iterdir())
    except OSError:
        raise

    # 先检查直接子项：只要发现链接，整个目录不删（避免删掉链接旁边的数据后
    # 又因为 rmdir 失败而留下一个半清空目录）。
    if any(is_reparse_point(child) for child in children):
        raise PermissionError(
            f"目录包含符号链接/junction，拒绝递归删除: {path}"
        )
    if is_protected is not None:
        for child in children:
            _guard_path(
                child,
                is_protected,
                TargetAction.DELETE,
                allow_clear_under_protected=allow_clear_under_protected,
            )

    for child in children:
        try:
            if child.is_dir():
                _rmtree(
                    child,
                    is_protected,
                    allow_clear_under_protected=allow_clear_under_protected,
                )
            else:
                _unlink_file(child)
        except FileNotFoundError:
            continue
    try:
        os.rmdir(str(path))
    except PermissionError:
        try:
            os.chmod(str(path), 0o700)
        except OSError:
            raise
        os.rmdir(str(path))


def _delete_path(
    path: Path,
    mode: CleanMode,
    is_dir: bool,
    recycle_fallback: bool,
    is_protected,          # 安全增强：传入保护检查函数
    shred: bool = False,
    shred_passes: int = 1,
    *,
    allow_clear_under_protected: bool = False,
) -> CleanMode:
    """删除单个文件或目录，返回**实际执行模式**。

    安全增强：
    - 在操作前重新解析真实路径，并再次调用 _guard_path 做二次检查（TOCTOU）。
    - 所有删除操作基于 real 路径进行。
    - 拒绝删除重解析点（符号链接 / junction）本身：删除链接目标会越界，
      而删除链接自身容易让上层目录结构失效，一律跳过更安全。
    - v0.9.18：返回实际模式（回收站失败回退到永久删除时不再谎报 recycled）。
    """
    # 重新解析真实路径
    try:
        real = path.resolve(strict=False)
    except (OSError, ValueError):
        raise PermissionError(f"无法解析路径: {path}") from None

    # 重解析点保护：不跟随、也不删除链接本身
    from .scanner import is_reparse_point  # 延迟导入，避免循环依赖

    if is_reparse_point(path) or is_reparse_point(real):
        raise PermissionError(f"拒绝删除符号链接/联接（junction）: {path}")

    # 重新执行保护检查（防御窗口期内的篡改）
    # 对于删除子项，一律使用 DELETE 动作（因为 _delete_path 只负责删除自身）。
    # CLEAR 的子项显式放行 ALLOWED_CLEAR_UNDER_PROTECTED；直接 DELETE 目标不放行。
    _guard_path(
        real,
        is_protected,
        TargetAction.DELETE,
        allow_clear_under_protected=allow_clear_under_protected,
    )

    # v0.9.10 安全修复：请求回收站但 send2trash 不可用时**拒绝删除**。
    # 此前该条件写作 `mode is CleanMode.RECYCLE and HAS_SEND2TRASH`，条件不成立时
    # 直接落到下面的「永久删除」，即：回收站不可用时静默永久删除用户数据，
    # 却仍按用户的理解"进回收站可恢复"。现在改为不删、抛错、由调用方计入 failed。
    if mode is CleanMode.RECYCLE and not HAS_SEND2TRASH:
        raise PermissionError(RECYCLE_UNAVAILABLE_REASON)

    # 执行删除（基于 real 路径）
    if mode is CleanMode.RECYCLE:
        try:
            send2trash.send2trash(str(real))
            return CleanMode.RECYCLE
        except Exception:
            if not recycle_fallback:
                raise
            # 显式配置 recycle_error_fallback=true：回退到永久删除
            mode = CleanMode.PERMANENT

    # 永久删除
    if is_dir:
        # v0.9.18：先整树预检，再覆写/删除；避免嵌套 .git 等受保护子树被
        # 普通项目目录“掩护”着一起删掉。
        _ensure_tree_safe(
            real,
            is_protected,
            allow_clear_under_protected=allow_clear_under_protected,
        )
        if shred:
            # 先覆写目录内所有文件（递归，显式跳过 junction / 符号链接）。
            # 任一文件枚举/覆写失败都必须中止整棵目录删除；不能跳过后 rmtree。
            for child in _iter_files_no_links(real):
                _shred_file(child, passes=shred_passes)
        _rmtree(
            real,
            is_protected,
            allow_clear_under_protected=allow_clear_under_protected,
        )
        return CleanMode.PERMANENT
    else:
        if shred:
            # 先完整覆写内容；覆写失败直接抛出，保留文件供用户处理/恢复。
            _shred_file(real, passes=shred_passes)
            os.remove(str(real))
        else:
            os.remove(str(real))
    return CleanMode.PERMANENT


def _clear_dir_content(
    path: Path,
    mode: CleanMode,
    on_progress,
    recycle_fallback: bool,
    is_protected,
    shred: bool = False,
    shred_passes: int = 1,
    stats: dict[str, int] | None = None,
) -> tuple[int, int]:
    """清空目录内容（保留目录本身），返回 (成功删除的子项数, 失败子项数)。

    ``stats``（v0.9.18）：可选字典，按实际执行模式累计成功删除的字节数
    （``{"recycle": n, "permanent": n}``），用于回收站回退时如实统计。

    逐项容错：单个子项被占用/无权限时计入失败并继续，不中断整个清空。
    重解析点（符号链接 / junction）直接跳过（既不计成功也不计失败），
    避免越界删除链接目标。
    """
    from .scanner import is_reparse_point  # 延迟导入，避免循环依赖

    # v0.9.10 安全修复：与 _delete_path 同一道闸门。清空目录若按「回收站」执行，
    # 而 send2trash 不可用，则**一个子项都不能删**（否则等于永久删除缓存内容）。
    if mode is CleanMode.RECYCLE and not HAS_SEND2TRASH:
        logger.warning("拒绝清空目录（回收站不可用，不降级为永久删除）: %s", path)
        return (0, 1)

    if is_reparse_point(path):
        # v0.9.3 安全增强：CLEAR 根自身是符号链接 / junction 时拒绝。
        # 此前只对子项判重解析点，path.iterdir() 会跟随链接，
        # 于是「清空 C:\Users\All Users」会真的清空 C:\ProgramData。
        logger.warning("拒绝清空符号链接/junction 目录（不跟随链接）: %s", path)
        return (0, 0)

    deleted = 0
    failed = 0
    try:
        children = list(path.iterdir())
    except OSError:
        # 枚举失败不是“目录为空”：必须报告失败，避免上层把未知状态记成跳过/成功。
        return (0, 1)
    for child in children:
        try:
            if is_reparse_point(child):
                continue
        except OSError:
            # 无法确认是否为重解析点时，不碰该子项，但明确报告不完整。
            failed += 1
            continue
        # 防御：清空时逐个跳过受保护子项（如缓存目录里混入的用户数据 /
        # .git / 微信数据目录 / junction）。
        #
        # v0.9.8 安全修复：此处原先的条件是
        #     `if is_protected(child) and not is_within_clear_root(child)`
        # 但本函数的每一个 child 都必然位于白名单清空根**之内**，所以
        # `is_within_clear_root(child)` 恒为 True、`not ...` 恒为 False，
        # 这个跳过分支从未生效过 —— 白名单根内混入的受保护名照删不误。
        # 现在只依据 is_protected 判定：make_protect_check() 对普通缓存
        # 内容返回 False（放行），只对真正混入的受保护名返回 True（跳过）。
        if is_protected(child):
            continue
        try:
            child_is_dir = child.is_dir()
        except OSError:
            failed += 1
            continue
        try:
            # 删除子项（无论文件还是目录，均为 DELETE 动作）
            child_size = _path_size_now(child)
            actual_mode = _delete_path(
                child,
                mode,
                is_dir=child_is_dir,
                recycle_fallback=recycle_fallback,
                is_protected=is_protected,
                shred=shred,
                shred_passes=shred_passes,
                allow_clear_under_protected=True,
            ) or mode
            if stats is not None:
                stats[actual_mode.value] = stats.get(actual_mode.value, 0) + child_size
            deleted += 1
            on_progress(child)
        except (PermissionError, OSError):
            # 被占用或无权限，跳过
            failed += 1
            continue
    return (deleted, failed)


# ===========================================================================
# 批量删除入口
# ===========================================================================
#: v0.9.29：删除阶段占用检测的新鲜度上限（秒）。proc 快照默认缓存 60s
#: 是为扫描期性能；删除可能持续数分钟，期间新起的进程不能漏检，
#: 因此删除前检查最多沿用 5s 内的快照。
IN_USE_MAX_AGE = 5.0


def _in_use_reason(path: Path) -> str:
    """返回占用原因；检测后端不可用时返回明确的“无法确认”原因。"""
    try:
        from .proc import check_process_use
    except Exception as exc:  # noqa: BLE001 安全规则启用时，导入失败必须失败关闭
        logger.debug("进程占用检测模块导入失败：%r", exc)
        return "无法确认进程占用状态（检测模块不可用）"
    try:
        users = check_process_use(path, max_age=IN_USE_MAX_AGE)
    except Exception as exc:  # noqa: BLE001
        logger.debug("进程占用检测失败：%r", exc)
        return "无法确认进程占用状态（检测异常）"
    if users is None:
        return "无法确认进程占用状态（检测后端不可用或查询失败）"
    if not users:
        return ""
    return "、".join(str(u) for u in list(users)[:3])



def delete_targets(
    targets: list[Target],
    mode: CleanMode,
    on_progress: ProgressCB | None = None,
    recycle_fallback: bool | None = None,
    shred: bool = False,
    shred_passes: int = 1,
    audit: Callable[[Path, int, str, int], None] | None = None,
) -> dict[str, int]:
    """执行删除。

    返回 ``{"deleted": n, "failed": n, "freed": bytes, "recycled": bytes,
    "skipped": n, "skipped_in_use": n, "vanished": n}``。

    - ``deleted``：**确实被删除/清空**的目标数（目标在删除前就已消失、或什么都没能
      删掉的 CLEAR 目标不计入——v0.9.10 修正，此前扫描后被外部删掉的目标也会算作
      "删除成功"，让自动化脚本误以为清理生效了）；
    - ``failed``：抛错/完全没能清理的目标数；
    - ``freed``：**实际释放**的字节数（永久删除按删除前后体积差；压缩按 VACUUM
      前后差）；
    - ``recycled``：**进回收站**的字节数（v0.9.3 新增——进回收站不释放空间，
      要清空回收站才释放，因此不再混进 ``freed`` 虚报）；
    - ``skipped``：部分成功（清空目录时有子项被占用）的目标数；
    - ``skipped_in_use``：因目标被运行中进程占用而跳过的目标数（规则声明了
      ``skip_if_in_use``，如 npm ``_npx``）；
    - ``vanished``：扫描到删除之间就已不存在、因而"无事可做"的目标数（v0.9.10）。

    ``recycle_fallback``：进回收站失败时是否回退为永久删除。
    ``None`` 时读取配置 ``recycle_error_fallback``（默认 False，即失败就保留）。

    ``shred``：永久删除前先随机覆写（隐私增强，仅对文件内容生效）。

    ``shred_passes``：覆写遍数（默认 1，上限 7），仅 ``shred=True`` 时生效。

    ``audit``：每个目标完成处理时回调 ``(path, size, mode, freed)``，
    包含成功、部分成功、失败、跳过和消失等最终状态。回调异常只记日志，
    不得改变实际删除结果或计数。

    安全（v0.9.10）：``mode=RECYCLE`` 而 send2trash 不可用时，**整批拒绝执行**
    （全部计入 ``failed``、不删任何文件），绝不静默降级为永久删除。
    """
    if recycle_fallback is None:
        recycle_fallback = bool(load_config().get("recycle_error_fallback", False))
    from .scanner import make_protect_check  # 延迟导入，避免循环依赖

    is_protected = make_protect_check()
    on_progress = on_progress or (lambda i, total, msg: None)
    audit = audit or (lambda path, size, mode_name, freed: None)

    def emit_audit(path: Path, size: int, mode_name: str, freed_here: int = 0) -> None:
        """隔离持久化/观察回调异常，避免“已经删掉却被记为 failed”。"""
        try:
            audit(path, size, mode_name, freed_here)
        except Exception:  # noqa: BLE001 审计问题不能反向污染实际执行状态
            logger.exception("删除审计回调失败: %s (%s)", path, mode_name)

    def emit_progress(i: int, msg: str) -> None:
        """进度展示失败不应改变已经完成的文件系统操作结果。"""
        try:
            on_progress(i, total, msg)
        except Exception:  # noqa: BLE001 KeyboardInterrupt 仍会正常向上传播
            logger.exception("删除进度回调失败: %s", msg)

    total = len(targets)
    deleted = 0
    failed = 0
    skipped = 0
    skipped_in_use = 0
    vanished = 0
    freed = 0
    recycled = 0
    # v0.9.3：进回收站时空间并未真正释放（要清空回收站才释放），分开统计。
    # v0.9.10：recycle_mode 只在真的可用时才为 True，且下面会提前拒绝不可用的情况。
    recycle_mode = mode is CleanMode.RECYCLE
    if recycle_mode and not HAS_SEND2TRASH:
        for i, t in enumerate(targets, start=1):
            failed += 1
            emit_audit(t.path, 0, "recycle_unavailable", 0)
            emit_progress(i, f"[跳过] {t.path}（{RECYCLE_UNAVAILABLE_REASON}）")
        logger.error("拒绝执行：%s", RECYCLE_UNAVAILABLE_REASON)
        return {
            "deleted": 0,
            "failed": failed,
            "freed": 0,
            "recycled": 0,
            "skipped": 0,
            "skipped_in_use": 0,
            "vanished": 0,
            "recycle_unavailable": True,
        }
    for i, t in enumerate(targets, start=1):
        try:
            # 首先调用 _guard_path 进行初步检查（使用原始路径，但内部会 resolve）
            _guard_path(t.path, is_protected, t.action)

            # v0.9.3：规则声明 skip_if_in_use 时，目标被运行中进程占用就跳过。
            # 典型场景：npm _npx 里正跑着 npx 安装的 CLI / AI 工具，
            # 清掉会让它们"当场不报错、下次启动才崩"。
            in_use_reason = ""
            if t.skip_if_in_use:
                in_use_reason = _in_use_reason(t.path)
                # v0.9.13：缓存/临时目录在程序运行时不再整目标跳过；
                # 只对未锁定子项逐项清理，锁定项由 _clear_dir_content 跳过。
                # npm _npx、系统更新缓存等危险目标仍保持整目标跳过。
                detection_unknown = in_use_reason.startswith("无法确认进程占用状态")
                if in_use_reason and not (
                    not detection_unknown
                    and t.action is TargetAction.CLEAR
                    and t.partial_if_in_use
                ):
                    skipped_in_use += 1
                    emit_audit(t.path, 0, "skipped_in_use", 0)
                    status_text = "占用状态无法确认" if detection_unknown else "正被进程占用"
                    emit_progress(i, f"[跳过] {t.path}（{status_text}: {in_use_reason}）")
                    continue

            if t.action is TargetAction.COMPACT:
                # 数据库压缩：VACUUM 重写文件，不删除数据
                freed_here = compact_database(t.path)
                freed += freed_here
                emit_audit(t.path, t.size, "compact", freed_here)
            elif t.kind is TargetKind.FILE:
                # v0.9.10：以**删除前后实测差**计入 freed；目标若在扫描后已消失，
                # 记 vanished 而不是"删除成功 + 释放 t.size"。
                before = _path_size_now(t.path)
                if before == 0 and not t.path.exists():
                    vanished += 1
                    emit_audit(t.path, 0, "vanished", 0)
                    emit_progress(i, f"[跳过] {t.path}（目标已不存在，无需清理）")
                    continue
                actual_mode = _delete_path(
                    t.path,
                    mode,
                    is_dir=False,
                    recycle_fallback=recycle_fallback,
                    is_protected=is_protected,
                    shred=shred,
                    shred_passes=shred_passes,
                )
                if actual_mode is CleanMode.RECYCLE:
                    recycled += before
                    emit_audit(t.path, before, actual_mode.value, 0)
                else:
                    freed_here = max(before - _path_size_now(t.path), 0)
                    freed += freed_here
                    emit_audit(t.path, before, actual_mode.value, freed_here)
            elif t.action is TargetAction.CLEAR:
                # 清空目录内容（保留目录本身）
                # v0.9.18：先确认目标还在；扫描后消失的目标不能算 deleted。
                try:
                    exists_before = t.path.exists()
                except OSError:
                    exists_before = False
                if not exists_before:
                    vanished += 1
                    emit_audit(t.path, 0, "vanished", 0)
                    emit_progress(i, f"[跳过] {t.path}（目标已不存在，无需清理）")
                    continue
                before = _dir_size_now(t.path)
                clear_stats: dict[str, int] = {}
                _cleared, clear_failed = _clear_dir_content(
                    t.path,
                    mode,
                    on_progress=lambda p: None,
                    recycle_fallback=recycle_fallback,
                    is_protected=is_protected,
                    shred=shred,
                    shred_passes=shred_passes,
                    stats=clear_stats,
                )
                try:
                    after = _dir_size_now(t.path)
                except OSError as exc:
                    # 子项操作已经执行；测量失败不能把已完成的清理改记为 failed。
                    logger.warning("目录内容已处理但无法测量剩余体积，释放量按 0 记: %s (%s)", t.path, exc)
                    after = before
                recycled_here = clear_stats.get("recycle", 0)
                freed_here = clear_stats.get("permanent", 0)
                if not clear_stats:
                    freed_here = max(before - after, 0)
                if _cleared == 0 and clear_failed == 0:
                    # 目录还在但没有任何子项被处理：空目录 / 竞态 / 全部是链接。
                    # 不能计为“删除成功”，否则自动化会误以为清理生效。
                    try:
                        still_there = t.path.exists()
                    except OSError:
                        still_there = False
                    if not still_there:
                        vanished += 1
                        emit_audit(t.path, 0, "vanished", 0)
                        emit_progress(i, f"[跳过] {t.path}（目标已不存在，无需清理）")
                    else:
                        skipped += 1
                        emit_audit(t.path, 0, "skipped", 0)
                        emit_progress(i, f"[跳过] {t.path}（没有可清理的子项）")
                    continue
                recycled += recycled_here
                freed += freed_here
                # v0.9.28 修复：判"一个都没删掉"必须看 _cleared == 0，而不是
                # freed_here == 0。回收站模式下 freed 恒为 0（recycled 字节不算
                # 释放），旧条件会把"部分成功"（N 个子项进回收站、1 个被锁）
                # 误报为整目标 failed：退出码 3、历史/审计口径互相矛盾。
                # 部分成功现在正确计入 skipped（与永久删除模式同一口径）。
                if clear_failed and _cleared == 0:
                    # 一个都没删掉：计入失败/占用，避免"假装成功"
                    if in_use_reason:
                        skipped_in_use += 1
                        emit_audit(t.path, 0, "skipped_in_use", 0)
                        emit_progress(
                            i,
                            f"[跳过] {t.path}（正被进程占用，未能清理任何子项: {in_use_reason}）",
                        )
                    else:
                        failed += 1
                        emit_audit(t.path, 0, "failed", 0)
                        emit_progress(i, f"[跳过] {t.path}（{clear_failed} 个子项处理失败）")
                    continue
                if clear_failed:
                    # 有子项成功、也有子项失败：保留部分完成状态；审计模式仍
                    # 明确包含成功子项的删除方式，历史可以继续识别可恢复目标。
                    skipped += 1
                    if recycled_here and freed_here:
                        audit_mode = "partial_mixed"
                    elif recycled_here:
                        audit_mode = "partial_recycle"
                    elif freed_here:
                        audit_mode = "partial_permanent"
                    else:
                        audit_mode = "partial"
                    emit_audit(
                        t.path, recycled_here + freed_here, audit_mode, freed_here
                    )
                elif recycled_here and not freed_here:
                    emit_audit(t.path, recycled_here, CleanMode.RECYCLE.value, 0)
                elif freed_here:
                    emit_audit(t.path, freed_here, CleanMode.PERMANENT.value, freed_here)
                else:
                    emit_audit(t.path, 0, mode.value, 0)
            else:  # DELETE directory
                before = _dir_size_now(t.path)
                actual_mode = _delete_path(
                    t.path,
                    mode,
                    is_dir=True,
                    recycle_fallback=recycle_fallback,
                    is_protected=is_protected,
                    shred=shred,
                    shred_passes=shred_passes,
                )
                if actual_mode is CleanMode.RECYCLE:
                    recycled += before
                    emit_audit(t.path, before, actual_mode.value, 0)
                else:
                    # _delete_path 已成功返回后，目录不存在是预期结果，不应再由
                    # _dir_size_now 的 FileNotFoundError 把成功删除误判为 vanished。
                    try:
                        after = 0 if not t.path.exists() else _dir_size_now(t.path)
                    except OSError as exc:
                        # 删除已成功，后置测量失败只能让释放量未知，不能回滚删除计数。
                        logger.warning("目录已处理但无法测量删除后体积，释放量按 0 记: %s (%s)", t.path, exc)
                        after = before
                    freed_here = max(before - after, 0)
                    freed += freed_here
                    emit_audit(t.path, before, actual_mode.value, freed_here)
            deleted += 1
            emit_progress(i, t.describe())
        except FileNotFoundError:
            # 目标在扫描之后、删除之前消失了：无事可做，不算删除成功
            vanished += 1
            emit_audit(t.path, 0, "vanished", 0)
            emit_progress(i, f"[跳过] {t.path}（目标已不存在，无需清理）")
        except (PermissionError, OSError) as exc:
            # 预期的权限/占用错误，明确写入失败审计。
            failed += 1
            emit_audit(t.path, 0, "failed", 0)
            emit_progress(i, f"[跳过] {t.path} ({exc})")
        except Exception as exc:  # 非预期异常，记录日志
            logger.exception("删除目标 %s 时发生非预期异常: %s", t.path, exc)
            failed += 1
            emit_audit(t.path, 0, "failed", 0)
            emit_progress(i, f"[错误] {t.path} (异常: {exc})")
    return {
        "deleted": deleted,
        "failed": failed,
        "freed": freed,
        "recycled": recycled,
        "skipped": skipped,
        "skipped_in_use": skipped_in_use,
        "vanished": vanished,
    }


def _path_size_now(path: Path) -> int:
    """单个路径当前占用的字节数（文件取 st_size，目录取递归总和，读不到返回 0）。

    v0.9.10：用于把 ``freed`` 从"扫描时的估计值"改为"删除前后实测差"，
    并识别"扫描后已被外部删掉"的目标（见 ``delete_targets``）。
    """
    try:
        if path.is_file():
            return path.stat().st_size
        if path.is_dir():
            return _dir_size_now(path)
    except OSError:
        return 0
    return 0


def _dir_size_now(path: Path) -> int:
    """快速计算目录当前大小（用于 CLEAR 模式的前后对比）。不跟随重解析点。"""
    total = 0
    for child in _iter_files_no_links(path):
        try:
            total += child.stat().st_size
        except OSError:
            continue
    return total


# ===========================================================================
# SQLite 数据库压缩（BleachBit「整理优化数据库」）
# ===========================================================================
def compact_database(path: Path) -> int:
    """对 SQLite 数据库执行 VACUUM 以释放碎片，返回释放的字节数。

    - **不删除数据**，只重写文件去掉空闲页，浏览器会在下次运行时重建索引；
    - 数据库被占用 / 非 SQLite / 只读时抛 PermissionError，安全跳过；
    - 使用 autocommit（isolation_level=None），避免 VACUUM 被隐式事务包裹而失败。
    """
    try:
        before = path.stat().st_size
    except OSError:
        raise PermissionError(f"无法访问数据库: {path}") from None
    # v0.9.3：VACUUM 需要约 1 倍库大小的临时空间，空间不足时直接拒绝，
    # 避免白耗时间/写满磁盘（SQLite 会回滚，但用户看到的是"压缩失败"）。
    try:
        free = shutil.disk_usage(str(path.parent)).free
    except OSError:
        free = None
    if free is not None and free < before:
        raise PermissionError(
            f"磁盘可用空间不足（VACUUM 约需 {format_size(before)}）: {path}"
        )
    try:
        con = sqlite3.connect(str(path), isolation_level=None)
        try:
            con.execute("VACUUM")
        finally:
            con.close()
    except sqlite3.Error as exc:
        raise PermissionError(
            f"数据库压缩失败（可能被占用或非 SQLite）: {exc}"
        ) from exc
    except OSError as exc:
        raise PermissionError(f"数据库压缩失败: {exc}") from exc
    try:
        after = path.stat().st_size
    except OSError:
        after = before
    return max(before - after, 0)


# ===========================================================================
# Windows 回收站操作
# ===========================================================================
def empty_recycle_bin() -> dict[str, int]:
    """清空 Windows 回收站。返回 ``{"deleted": n, "failed": n, "freed": bytes}``。

    v0.9.28：``freed`` 不再恒为 0 —— 清空前后各实测一次回收站体积
    （:func:`scanner.recycle_bin_size`，只读枚举 ``$Recycle.Bin``），按差值
    如实上报释放量，与"freed 按实测差计算"的引擎口径一致。测量失败按 0
    保守处理，绝不影响清空本身。
    """
    # 第一个参数：当有多个用户时是否跳过其他用户的回收站（True 表示跳过）
    # 第二个参数：要清空的驱动器（None 表示全部）
    # 第三个参数：标志（SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND）
    if sys.platform != "win32":
        return {"deleted": 0, "failed": 0, "freed": 0}
    from .scanner import recycle_bin_size  # 延迟导入，避免循环依赖

    def _bin_size_now() -> int:
        try:
            return int(recycle_bin_size())
        except Exception:  # noqa: BLE001 测量失败不阻断清空
            return 0

    try:
        before = _bin_size_now()
        SHERB_NOCONFIRMATION = 0x00000001
        SHERB_NOPROGRESSUI = 0x00000002
        SHERB_NOSOUND = 0x00000004
        flags = SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND
        shell32 = ctypes.windll.shell32
        shell32.SHEmptyRecycleBinW.restype = ctypes.c_long
        # 第三个参数正是一个字符的垃圾箱根目录路径；传 None 表示所有驱动器
        result = shell32.SHEmptyRecycleBinW(None, None, flags)
        # S_OK = 0 表示成功清空；
        # S_FALSE = 1 / E_UNEXPECTED = 0x8000FFFF 表示回收站本来就空（无操作），不算失败
        if result == 0:  # S_OK
            return {"deleted": 1, "failed": 0, "freed": max(before - _bin_size_now(), 0)}
        if result in (1, -2147418113):  # S_FALSE, E_UNEXPECTED (0x8000FFFF)
            return {"deleted": 0, "failed": 0, "freed": 0}
        return {"deleted": 0, "failed": 1, "freed": 0}
    except Exception as exc:
        logger.exception("清空回收站失败: %s", exc)
        return {"deleted": 0, "failed": 1, "freed": 0}


# ===========================================================================
# 回收站恢复（undo）
# ===========================================================================
def _parse_recycle_info(info_path: Path) -> tuple[str, int] | None:
    """解析回收站 ``$I<name>`` 元数据文件，返回 (原始路径, 文件大小)。

    格式（v0.9.11 按本机真实回收站逐字段核对）::

        offset 0  : 8 字节头（$I 版本标识，实测为 \\x02\\x00\\x00\\x00\\x00\\x00\\x00\\x00）
        offset 8  : QWORD 文件大小
        offset 16 : QWORD 删除时间（FILETIME）
        offset 24 : DWORD 路径长度 = offset 28 起 UTF-16LE 的**码元数，含结尾 NUL**
        offset 28 : UTF-16LE 原始完整路径 + 2 字节空终结符

    .. warning::
       offset 24 **不是**"目录记录长度"，也**不是**"仅目录记录非 0"。
       v0.9.2~v0.9.10 的注释把它写成「DWORD 目录记录长度（仅当该记录是目录时
       非 0）」，与真实数据不符。v0.9.11 实测 8 条由 Windows 自己写出的记录
       （send2trash 删除后直接从 ``$Recycle.Bin/<SID>`` 读取），结论一致：

       ==================  ============  ==============  =========
       $I 名称             类型          offset24 (hex)  路径码元数
       ==================  ============  ==============  =========
       $IKDGMET.bin        文件          87 (0x57)       87
       $IXF8VQ2            目录          87 (0x57)       87
       $IBIXP7U.txt        文件          79              79
       $IQSH1AK.bin        文件          94              94
       $I7MMK5K.dat        文件         112             112
       $IXVPVPG            目录          90              90
       ==================  ============  ==============  =========

       即：**文件记录同样非 0**，值恒等于 ``(len(data) - 28) // 2``，
       也就是"路径字符数 + 1（结尾 NUL）"。
       原注释之所以危险：它会让后来者相信"文件记录该字段为 0，可以从 offset 24
       读路径"，从而亲手引入本函数开头警告的那个 bug（路径前面多出一个垃圾字符，
       ``--undo-last`` 全部匹配失败）。本函数固定从 offset 28 读，对文件与目录
       记录都正确，此点已由上述真实记录验证。

    旧实现从 offset 24 读路径，对**目录**记录会把长度字段的低字节
    （如 ``b'd\x00'``）当成第一个字符，导致 ``--undo-last`` 永远匹配不上
    原路径（本机实测：恢复全部跳过）。现在固定从 offset 28 读，
    并兼容长度字段恰好落在路径起始处的畸形数据。

    解析失败返回 None（对损坏/截断/权限拒绝做容错，不抛异常）。
    """
    try:
        data = info_path.read_bytes()
    except OSError:
        return None
    if len(data) < 28:
        return None
    size = int.from_bytes(data[8:16], "little", signed=False)
    raw = data[28:]
    # 原始路径是 UTF-16LE + 2 字节空终结符；去掉终结符后必须是偶数长度
    if raw.endswith(b"\x00\x00"):
        raw = raw[:-2]
    if len(raw) % 2 != 0:
        raw = raw[:-1]
    try:
        orig = raw.decode("utf-16-le", errors="ignore").rstrip("\x00")
    except Exception:  # noqa: BLE001
        return None
    # 拒绝仅含空字节/控制字符的垃圾数据（真实路径必然包含可打印字符）
    if not orig or not any(ch.isprintable() for ch in orig):
        return None
    return orig, size


def recycle_entries(drives: list[str] | None = None) -> list[dict]:
    """枚举各驱动器回收站中的 (原始路径 -> $R 数据文件) 映射（只读）。"""
    if sys.platform != "win32":
        return []
    from .scanner import _system_drives

    drives = drives or _system_drives()
    entries: list[dict] = []
    for drive in drives:
        root = Path(drive) / "$Recycle.Bin"
        if not root.is_dir():
            continue
        try:
            for sid_dir in root.iterdir():
                if not sid_dir.is_dir():
                    continue
                for info in sid_dir.glob("$I*"):
                    if not info.is_file():
                        continue
                    parsed = _parse_recycle_info(info)
                    if parsed is None:
                        continue
                    orig, size = parsed
                    data = sid_dir / ("$R" + info.name[2:])
                    entries.append(
                        {
                            "original": orig,
                            "size": size,
                            "data": data,
                            "info": info,
                        }
                    )
        except OSError:
            continue
    return entries


def restore_paths(paths: list[str], drives: list[str] | None = None) -> dict[str, Any]:
    """把仍在回收站中的原始路径恢复回原位。

    返回 ``{"restored": [路径...], "skipped": [原因...]}``。

    匹配规则（v0.9.2 增强）：
    - 回收站里存的是**目标本身**（``$I`` 记录的路径 == 目标路径）→ 直接还原；
    - 回收站里存的是目标的**某个父目录**（send2trash 删除目录时会把该目录整体
      移入回收站，``$I`` 只记录父目录）→ 把该父目录整体还原，并报告已还原的
      父目录路径（子路径随之恢复）。
    仅当原位置不存在同名文件时才恢复，避免覆盖用户新数据。
    """
    if sys.platform != "win32":
        return {"restored": [], "skipped": ["非 Windows 平台"]}
    entries = recycle_entries(drives)

    def _canon(p) -> str:
        """把路径规范成"回收站里记录的那种"写法（小写 + 解析后的绝对路径）。

        v0.9.8 修复 ``--undo-last`` 对 ``%TEMP%`` 完全失效：

        删除时引擎用的是 ``path.resolve()``（如
        ``C:\\Users\\Administrator.DESKTOP-B166QN2\\AppData\\Local\\Temp``），
        由 shell 写进回收站的 ``$I``；而历史记录里存的是**扫描时的原始写法**。
        由于 ``%TEMP%`` 展开后是 8.3 短名
        （``C:\\Users\\ADMINI~1.DES\\AppData\\Local\\Temp``），两者字符串永远
        不相等，于是恢复查找全部落空，还会反过来告诉用户"回收站中已不存在，
        可能已被手动删除"——诱导用户去清空回收站，把本可恢复的数据真删掉。

        这里统一做 resolve（目标已不存在时，其**已存在的父级**仍会被解析，
        足以把短名折叠成长名），使两侧写法可比。
        """
        try:
            return str(Path(p).resolve(strict=False)).lower()
        except (OSError, ValueError):
            return str(p).lower()

    by_orig: dict[str, dict] = {}
    for entry in entries:
        raw = str(entry["original"]).lower()
        by_orig.setdefault(raw, entry)
        # 同时登记解析后的写法，兼容历史记录里存的是长名、回收站存的是短名
        # （或反之）的情况。
        canon = _canon(entry["original"])
        if canon != raw:
            by_orig.setdefault(canon, entry)

    def _restore_one(e: dict, target: Path, requested: Path) -> None:
        """把一条回收站记录还原到 ``target``（记录内已确认 target 不存在）。"""
        data = e["data"]
        if not data.exists():
            skipped.append(f"{target}（数据文件缺失）")
            return
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(data), str(target))
            restored.append(str(target))
            # 清理对应的 $I 元数据，避免回收站里留下指向不存在数据的孤立记录
            try:
                info = e.get("info")
                if info is not None and Path(info).exists():
                    Path(info).unlink()
            except OSError:
                pass
        except (OSError, shutil.Error) as exc:
            skipped.append(f"{target}（恢复失败: {exc}）")

    restored: list[str] = []
    skipped: list[str] = []
    for raw_path in paths:
        p = Path(raw_path)
        # v0.9.8：用规范化写法查找，兼容 8.3 短名 / 长名混用（见 _canon 说明）；
        # 恢复本身仍使用历史记录里的原始路径，保证还原到用户原本的位置。
        key = _canon(raw_path)
        e = by_orig.get(key)
        if e is not None:
            if p.exists():
                skipped.append(f"{p}（原位置已有同名文件，已保留回收站副本）")
            else:
                _restore_one(e, p, p)
            continue

        # 回退 1：目标本身不在，但它的某个**父目录**被整体回收（send2trash
        # 删除目录时 $I 记录的是父目录）→ 还原该父目录，子路径随之恢复。
        parent_hit: dict | None = None
        parent_path = p
        cur = p.parent
        while len(cur.parts) > 1:
            parent_hit = by_orig.get(_canon(cur))
            if parent_hit is not None:
                parent_path = cur
                break
            cur = cur.parent
        if parent_hit is not None:
            if parent_path.exists():
                skipped.append(f"{parent_path}（原位置已有同名文件，已保留回收站副本）")
            else:
                _restore_one(parent_hit, parent_path, p)
            continue

        # 回退 2：目标目录的**内容**被逐个回收（send2trash 逐子项删除时
        # $I 记录的是子项）→ 把所有位于该目录下的记录逐条还原。
        prefix = key.rstrip("\\/") + os.sep
        # by_orig 为兼容短名/长名会为同一条 $I 登记多个键，按 data 去重避免重复还原。
        seen_data: set[str] = set()
        children: list[dict] = []
        for k, e in by_orig.items():
            if not k.startswith(prefix):
                continue
            dk = str(e.get("data", "")).lower()
            if dk in seen_data:
                continue
            seen_data.add(dk)
            children.append(e)
        if children:
            done = 0
            for child in children:
                child_target = Path(child["original"])
                if child_target.exists():
                    skipped.append(f"{child_target}（原位置已有同名文件，已保留回收站副本）")
                    continue
                before = len(restored)
                _restore_one(child, child_target, p)
                if len(restored) > before:
                    done += 1
            if done == 0:
                skipped.append(f"{p}（回收站中的子项均无法恢复）")
            continue

        skipped.append(f"{p}（回收站中没有对应记录）")
    return {"restored": restored, "skipped": skipped}