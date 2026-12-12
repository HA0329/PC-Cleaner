"""安全扫描器。

职责：
- 能安全地把「分类规格」展开成一组候选 Target；
- 处理路径展开（环境变量）、黑名单过滤、符号链接/联接（junction）跳过；
- 计算每个目标的体积与文件数量；
- 对权限错误等异常逐项容错，不中断整体扫描。

绝不删除任何东西——扫描只负责"发现并测量"，删除交给 engine.py。

v0.8.2 改进：
- 目录大小统计（_dir_size）不再跳过 node_modules、__pycache__ 等目录，
  确保可释放空间统计准确（修复低估问题）。
- 抽取公共过滤函数 _filter_and_build_file_targets，消除 _scan_glob_files
  与 _scan_files_by_rule 之间的代码重复。

v0.8.3 修复（安全）：
- make_protect_check 改为两层匹配：绝对/环境变量模式做前缀匹配；相对模式
  （windows\\system32、weixinshuju、.git 等）按路径组件全等匹配任意层——
  修复旧实现把相对模式展开成"相对当前工作目录"导致真实系统路径失去保护。
- 白名单清空根内的路径放行；不再对不存在的路径一律保守拒绝。

v0.9.2 改进：
- **嵌套目标去重**（修复重复计数）：``%LOCALAPPDATA%/npm-cache`` 与其子目录
  ``_npx`` 同时命中时，子目标体积会被重复计入「可释放空间」。现在父目录目标
  覆盖其子目录目标（``_drop_subsumed``），分类内与跨分类都生效。
- ``_dir_size`` 对**受保护子树整棵剪枝**（此前只跳过目录节点本身），既让体积
  统计更准确（受保护内容本来就不会被删除），也明显更快。
- 新增重解析点统一判定 ``is_reparse_point``（符号链接 + Windows junction），
  遍历、体积统计、空目录扫描一律不跟随。
- 新增 target 类型：``empty_dirs``（空目录）、``zero_byte_files``（0 字节残留）；
  ``glob_files`` / ``files_by_rule`` 支持 ``ext`` 扩展名过滤。
- 新增并行扫描 ``scan_all(workers=N)``：目录遍历 I/O 密集，多线程显著提速，
  结果顺序仍与规则顺序一致。

v0.9.10 修复：
- **glob 不产出起点目录**（``base.glob()`` / ``rglob()`` 都跳过 base 自身），
  当 base 自己就符合 pattern（典型：``base="%WINDIR%/System32/winevt/Logs"`` +
  ``pattern="*"``，意图是"清空该目录里的子目录"）时整条规则静默空转；
  在 POSIX 上还叠加反斜杠/``os.sep`` 差异，同一规则在 Windows 可用、
  Linux/macOS 全失配。现在先用 :func:`_pattern_matches_dir` 判定 base 自身，
  再与 glob 结果合并（``glob_dirs`` / ``glob_files`` 均已覆盖）。
"""

from __future__ import annotations

import fnmatch
import logging
import os
import sys
import textwrap
import time
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Iterator

from .models import CategoryResult, Target, TargetAction, TargetKind, format_size  # noqa: F401
from .rules import (
    DEFAULT_SKIP_DIRNAMES,
    _expand_vars_cross_platform,  # v0.9.5：POSIX 上也展开 %VAR% 规则占位符
    category_group,
    category_label,
    get_protected_patterns,
    is_within_clear_root,
    spec_requires_admin,
)

# ===========================================================================
# 日志配置（安全增强：记录异常）
# ===========================================================================
logger = logging.getLogger("pc_cleaner.scanner")
if not logger.handlers:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s - %(levelname)s - %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.WARNING)

# 扫描进度回调类型
ScanProgressCB = Callable[[str, int, int], None]  # (category_label, current_spec, total_specs)


# ===========================================================================
# 路径与保护判断
# ===========================================================================
def _strip_trailing(s: str) -> str:
    """去掉 Windows 会忽略的结尾空格与点（``C:\\Windows\\System32.`` ≡ System32）。

    盘符根 / 目录分隔符结尾的路径保持原样。
    """
    if not s or s.endswith(("\\", "/")):
        return s
    return s.rstrip(" .") or s


def expand_path(path_str: str) -> Path:
    """扩展环境变量与 ~，返回**词法规范化**的绝对路径。

    v0.9.3 安全增强：与 :func:`normalize`、``rules._resolve_root`` 统一词法语义，
    使「保护判定 / 嵌套去重 / 体积缓存」对同一路径得到同一个字符串：

    1. 展开 ``%VAR%`` / ``~``；
    2. ``absolute()`` + ``normpath()`` 折叠 ``.`` 与 ``..``（此前 ``..`` 会原样保留，
       导致扫描阶段判不出受保护、删除阶段才被引擎拒绝，预览与行为不一致）；
    3. 去掉 Windows 扩展前缀 ``\\\\?\\``（否则绝对前缀式保护永不匹配）；
    4. 去掉结尾空格与点。

    **不跟随符号链接 / junction**（保留链接本身，供 :func:`is_reparse_point` 判定，
    避免"顺着链接删到链接目标"）；也不展开 8.3 短名（如 ``%TEMP%`` 实际是
    ``ADMINI~1.DES``）——8.3 别名仅影响"同一条目录同时以长短名出现在规则中"时的
    去重效果，不影响保护判定的安全性（引擎侧仍会 ``resolve()`` 后再判一次）。
    """
    expanded = _expand_vars_cross_platform(str(path_str))
    # v0.9.5：POSIX 上把 Windows 风格反斜杠统一成 os.sep，否则 %WINDIR%\Temp
    # 这类展开结果在 Linux/macOS 上会被当成单个目录名，保护/白名单全部失配
    if os.sep == "/":
        expanded = expanded.replace("\\", "/")
    try:
        s = os.path.normpath(str(Path(expanded).absolute()))
        if s.startswith("\\\\?\\"):
            s = s[4:]
    except (OSError, ValueError):
        s = str(expanded)
    return Path(_strip_trailing(s))


def normalize(path) -> str:
    """返回用于大小写不敏感比较的规范化字符串（词法：normpath + 去结尾空格/点）。

    与 :func:`expand_path` / ``rules._resolve_root`` 使用同一套词法语义；
    不展开 8.3 短名、不跟随链接，保证三者对同一路径得到同一字符串。
    """
    try:
        s = os.path.normpath(str(path))
    except (OSError, ValueError):
        s = str(path)
    return os.path.normcase(_strip_trailing(s))


def is_admin() -> bool:
    """当前进程是否拥有管理员权限（Windows）。非 Windows 视为 False。"""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:  # noqa: BLE001
        return False


def is_reparse_point(path: Path) -> bool:
    """路径是否为符号链接 / junction（重解析点）。

    安全增强：删除与统计都不应跟随重解析点——否则可能越界删到链接目标，
    或把链接指向的目录体积算进来（导致「可释放空间」虚高）。
    """
    try:
        if path.is_symlink():
            return True
    except OSError:
        return True  # 无法判断时保守视为链接，避免误删
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        # v0.9.29：路径不存在不是链接——交给下游 exists/vanished 语义处理。
        # 若保守返 True，引擎会把"扫描后消失的目标"误报成"拒绝删除链接"→ failed。
        return False
    except OSError:
        # v0.9.29：其它错误（权限等）无法判断时保守视为链接，与 is_symlink
        # 分支同一口径（此前返 False，两处语义不一致）。
        return True
    # FILE_ATTRIBUTE_REPARSE_POINT = 0x400（Windows）
    return bool(getattr(st, "st_file_attributes", 0) & 0x400)


def _has_reparse_component(path: Path) -> bool:
    """路径本身或任一父组件是符号链接/junction 时返回 True。

    只检查最终路径是不够的：``base/link/Cache`` 的最终 ``Cache`` 可能是
    普通目录，但中间的 ``link`` 是指向用户数据目录的 junction。Path.glob
    能枚举到它，随后对最终目录调用 is_reparse_point() 也发现不了中间链接。
    因此扫描入口和 glob 候选都逐级检查路径组件；任何组件无法确认时也拒绝。
    """
    try:
        absolute = Path(os.path.abspath(str(path)))
        current = Path(absolute.anchor)
        for part in absolute.parts[1:]:
            current = current / part
            if is_reparse_point(current):
                return True
    except (OSError, ValueError, TypeError):
        return True
    return False


def _base_scannable(base: Path, is_protected, *, allow_file: bool = False) -> bool:
    """统一扫描入口检查：存在、类型正确、所有路径组件均非重解析点且非受保护。

    此前只有 clear_dir / delete_dir / find_dirs 检查根目录的重解析点，
    glob_files / files_by_rule / zero_byte_files / compact_db / empty_dirs /
    broken_shortcuts / glob_dirs 只查 ``is_dir()``（**跟随链接**）：base 是
    junction / 符号链接时会顺着链接扫进**链接目标**，与 SECURITY.md
    「不跟随符号链接 / junction」的承诺冲突。现在全部 handler 复用本函数。

    ``allow_file=True`` 供 glob_files 使用（v0.9.10 起 base 可以是单个文件）。
    """
    try:
        if _has_reparse_component(base):
            return False
        if allow_file:
            if not (base.is_dir() or base.is_file()):
                return False
        elif not base.is_dir():
            return False
    except OSError:
        return False
    return not is_protected(base)


def _candidate_within_base_without_links(base: Path, candidate: Path) -> bool:
    """候选路径必须词法位于 base 内，且 base 到候选的每級組件都不是重解析点。"""
    try:
        base_abs = os.path.abspath(str(base))
        candidate_abs = os.path.abspath(str(candidate))
        common = os.path.commonpath((base_abs, candidate_abs))
        if os.path.normcase(common) != os.path.normcase(base_abs):
            return False
        relative = os.path.relpath(candidate_abs, base_abs)
        current = Path(base_abs)
        if relative == os.curdir:
            return not _has_reparse_component(current)
        for part in Path(relative).parts:
            if part in (os.curdir, ""):
                continue
            if part == os.pardir:
                return False
            current = current / part
            if is_reparse_point(current):
                return False
    except (OSError, ValueError, TypeError):
        return False
    return True


# ===========================================================================
# 安全增强：保护路径检查
# ===========================================================================
def _path_components(s: str) -> list[str]:
    """把路径拆成小写组件列表（按 / 与 \\ 分割），用于组件级全等匹配。

    v0.9.5：先把两种分隔符统一成 ``os.sep`` 再拆分——此前只在 Windows 上
    生效（``os.sep == "\\"``），规则里的 ``\\.git`` / ``windows\\system32``
    等模式在 Linux / macOS 上会变成**带反斜杠的单个组件**，永远匹配不到真实
    目录名，导致「受保护目录不被保护、体积统计不剪枝」的跨平台安全缺陷。
    """
    parts = str(s).replace("\\", os.sep).replace("/", os.sep).split(os.sep)
    return [p.lower() for p in parts if p and p not in (".",)]


def _contains_sequence(target: list[str], pattern: list[str]) -> bool:
    """target 组件序列是否连续包含 pattern 组件序列（全等匹配）。"""
    if not pattern:
        return False
    n = len(target)
    m = len(pattern)
    for i in range(n - m + 1):
        if target[i : i + m] == pattern:
            return True
    return False


def _is_abs_style_pattern(pattern: str) -> bool:
    """模式是否为「绝对/环境变量」形态（应展开为绝对前缀），
    而不是相对的系统路径片段 / 目录名（应做组件级全等匹配）。

    注意：单个前导反斜杠（如内置的 ``\\.git`` 片段）**不是**绝对路径，
    不应被当成 UNC/根路径处理。
    """
    p = pattern.strip()
    if not p:
        return False
    if "%" in p or p.startswith("~"):
        return True
    if len(p) >= 2 and p[0].isalpha() and p[1] == ":" and p[2:3] in ("\\", "/"):
        return True
    # UNC 路径（\\server\share）才算绝对；单反斜杠开头只是路径片段
    return p.startswith("\\\\")


def _clear_root_components(target: str) -> list[str]:
    """若 target 位于某个「白名单清空根」之下，返回该根的路径组件序列。

    用于区分「白名单根自身的保护模式」（如 ``windows\\temp``，应忽略）与
    「根内混入的受保护名」（如 ``xwechat_files``，应拦截）。
    """
    try:
        from . import rules as _rules
    except Exception:  # noqa: BLE001
        return []
    roots = set(getattr(_rules, "ALLOWED_CLEAR_ROOTS", ()) or ())
    roots |= set(getattr(_rules, "ALLOWED_CLEAR_UNDER_PROTECTED", ()) or ())
    best: list[str] = []
    for root in roots:
        try:
            expanded = _expand_vars_cross_platform(str(root))
            if os.sep == "/":
                expanded = expanded.replace("\\", "/")
            r = os.path.normcase(
                _strip_trailing(
                    os.path.normpath(os.path.abspath(expanded))
                )
            )
        except (OSError, ValueError):
            continue
        if target == r or target.startswith(r + os.sep):
            comps = _path_components(r)
            if len(comps) > len(best):
                best = comps
    return best


def make_protect_check(user_patterns: list[str] | None = None):
    """返回一个 (path) -> bool 的保护判断函数。

    安全增强（v0.8.3 修复）：
    - 两层匹配语义：
        1) 含环境变量 / ``~`` / 盘符 / 绝对形式的模式 → 展开为规范化绝对路径，
           做**前缀匹配**（等于或以之为父目录）；
        2) 其余相对模式（如 ``windows\\system32``、``weixinshuju``、``.git``）
           → 按**路径组件（目录名序列）全等匹配**，命中任意一层即受保护。
           这修复了旧实现把相对模式展开成"相对当前工作目录"导致
           System32 / 微信数据目录等真实路径完全失去保护的问题；
           组件全等不会像子串那样误伤（"windows" 不会误匹配 "windows.old"）。
    - 白名单清空根（ALLOWED_CLEAR_ROOTS）内的路径放行（其内容可被清空）；
    - 不做 strict resolve：路径不存在时按字面组件参与匹配，避免
      "无法解析 → 一律保守拒绝" 造成误伤（如把普通临时路径当受保护）。
    """
    # 绝对前缀模式（env / ~ / 盘符 / 绝对路径）
    prefixes: list[str] = []
    # 相对模式 → 组件序列（内置的相对系统路径片段 + 名称级保护）
    name_patterns: list[list[str]] = []
    raw_patterns = list(get_protected_patterns())
    if user_patterns:
        raw_patterns.extend(str(p) for p in user_patterns)

    for p in raw_patterns:
        p = p.strip()
        if not p:
            continue
        try:
            if _is_abs_style_pattern(p):
                prefixes.append(normalize(str(expand_path(p))))
            else:
                comps = _path_components(p)
                if comps:
                    name_patterns.append(comps)
        except Exception:  # 路径展开失败则忽略
            continue

    # 去重并按长度降序排列（优先匹配更具体的路径）
    prefixes = sorted(set(prefixes), key=len, reverse=True)

    def _check(path: Path) -> bool:
        try:
            target = normalize(str(path))
        except Exception:  # noqa: BLE001 无法转字符串则保守拒绝
            return True

        tokens = _path_components(target)
        # 2) 相对模式：组件级全等匹配（命中任意层即受保护）
        name_hit = any(_contains_sequence(tokens, pat) for pat in name_patterns)

        # 白名单清空根：只放行「可重建的缓存内容」，**不放行其中混入的受保护名**
        # （v0.9.3：如 C:\Windows\Temp\xwechat_files，此前会被白名单整体短路）。
        # 若命中的名称模式同时也能在白名单根自身的组件序列里匹配到，说明它只是在
        # "解释"白名单根本身（如 windows\temp），忽略之；否则视为真正的保护命中。
        if is_within_clear_root(target):
            # v0.9.29：用户显式的绝对前缀保护优先于白名单放行。此前白名单根
            # 内无组件命中就提前 return False，绝对前缀匹配根本走不到——
            # 用户在 protected_paths 写 "%TEMP%/keepme" 会被扫描器与引擎双双无视。
            for pattern in prefixes:
                if target == pattern or target.startswith(pattern + os.sep):
                    return True
            if not name_hit:
                return False
            root_tokens = _clear_root_components(target)
            if root_tokens and not any(
                _contains_sequence(tokens, pat)
                and not _contains_sequence(root_tokens, pat)
                for pat in name_patterns
            ):
                return False
            return True

        # 1) 绝对前缀匹配
        for pattern in prefixes:
            if target == pattern or target.startswith(pattern + os.sep):
                return True

        return name_hit

    return _check


# ===========================================================================
# 安全遍历（支持跳过指定目录名，也可不跳过）
# ===========================================================================
def _walk_dir(
    root: Path,
    is_protected,
    skip_names: set[str] | None = DEFAULT_SKIP_DIRNAMES,
    max_depth: int | None = None,
    find_names: set[str] | None = None,
) -> Iterator[tuple[Path, bool]]:
    """安全遍历目录树，产出 (路径, is_dir)。

    - 不跟随符号链接/联接（junction）；
    - 跳过受保护目录；
    - 跳过 skip_names 中的目录名（若 skip_names 为 None 或空集合，则不跳过任何目录名，
      仅保留受保护路径的跳过）；
    - ``find_names``：这些目录名本应被 skip 跳过，但需作为目标被**发现**；
      命中的目录只产出、不再下探，避免放大遍历进巨大目录；
    - max_depth 限制深度（根为 0）。

    Args:
        root: 起始目录
        is_protected: 保护检查函数
        skip_names: 要跳过的目录名集合。传 None 或空集合表示不跳过任何目录名
                    （仅跳过受保护路径）。默认值为 DEFAULT_SKIP_DIRNAMES。
        max_depth: 最大遍历深度，None 表示无限制
        find_names: 需要特别发现的目标目录名集合（这些目录即使被 skip_names 包含也会被产出）
    """
    skip = skip_names or set()   # 关键：如果传 None 或空集，则不跳过任何目录名
    root = Path(root)
    stack: list[tuple[Path, int]] = [(root, 0)]
    while stack:
        path, depth = stack.pop()
        if max_depth is not None and depth > max_depth:
            continue
        try:
            with os.scandir(path) as it:
                for entry in it:
                    child = Path(entry.path)
                    try:
                        # 不跟随符号链接/联接（junction），避免越界误删或造成指数级扫描
                        is_link = is_reparse_point(child)
                        is_dir = entry.is_dir(follow_symlinks=False)
                    except OSError:
                        continue
                    if is_protected(child):
                        continue
                    if is_dir:
                        if is_link:
                            continue
                        low = entry.name.lower()
                        if low in skip and not (find_names and low in find_names):
                            continue
                        yield child, True
                        if find_names and low in find_names:
                            continue  # 命中的目标目录不再下探
                        stack.append((child, depth + 1))
                    else:
                        if is_link:
                            continue
                        yield child, False
        except (PermissionError, OSError):
            continue


# ===========================================================================
# 目录大小统计（不跳过任何特定目录名，保证准确性）
# ===========================================================================
def _dir_size(
    path: Path,
    is_protected,
    memo: dict[str, tuple[int, int]] | None = None,
) -> tuple[int, int]:
    """计算目录内可清理的字节数与文件数量（不跟随链接、跳过受保护项）。

    语义要点（v0.9.2 修正）：
    - 统计目录下**所有非受保护**的文件（不跳过 node_modules / __pycache__ 等，
      以保证「可释放空间」不低估）；
    - **受保护子目录整棵子树直接排除**：受保护内容不会被删除，若计入体积会让
      「可释放」虚高（例如缓存目录里混入的 .git / 微信数据目录）。这一改动同时
      避免了把时间浪费在统计注定要跳过的巨型目录上。

    ``memo``：同一扫描内的全局大小缓存（key 为规范化绝对路径）。
    同一目录被多个规则命中时只递归遍历一次，避免重复统计（目录内容
    在扫描期间视为不变；跨扫描/删除前后对比请使用新的 memo 或 None）。
    """
    # v0.9.3 安全增强：根路径本身是符号链接 / junction 时拒绝统计。
    # 否则 os.scandir 会跟随链接，把**链接目标**（可能是 ProgramData 之类）
    # 的体积算进「可释放」，并让该链接成为 CLEAR 目标。
    if is_reparse_point(path):
        return (0, 0)
    if memo is not None:
        key = normalize(path)
        hit = memo.get(key)
        if hit is not None:
            return hit
    # v0.9.3：硬链接去重。NTFS 上 WinSxS / DriverStore / Windows\Installer 大量使用硬链接，
    # 逐个累加会把同一份数据重复计数（本机 WinSxS 遍历值 7.52 GB，DISM 实测真实 4.55 GB）。
    # 只有"子树内出现过硬链接"的目录不写入 memo（其数值依赖遍历顺序）。
    hardlinks_seen: set[tuple[int, int]] = set()

    # 递归统计：自底向上把**每个子目录**的结果也写入 memo，父目录测一次后，
    # 子目录规则（如 npm-cache 与 npm-cache/_npx 同时命中）直接命中缓存。
    def _measure(cur: Path, depth: int) -> tuple[int, int, bool]:
        """返回 ``(字节数, 文件数, 子树内是否出现过硬链接)``。"""
        if depth > 128:  # 深度保护（重解析点已跳过，正常不会触发）
            return (0, 0, False)
        if is_reparse_point(cur):
            return (0, 0, False)
        key = normalize(cur)
        if memo is not None:
            hit = memo.get(key)
            if hit is not None:
                # 只有"无硬链接"的子树才会进 memo，故命中时 has_link 必为 False
                return (hit[0], hit[1], False)
        total = 0
        count = 0
        has_link = False
        failed = False
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    try:
                        child = Path(entry.path)
                        if is_reparse_point(child):
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            if is_protected(child):
                                continue  # 整棵子树剪枝
                            st, sc, shl = _measure(child, depth + 1)
                            total += st
                            count += sc
                            has_link = has_link or shl
                        else:
                            est = entry.stat(follow_symlinks=False)
                            size = est.st_size
                            if getattr(est, "st_nlink", 1) > 1:
                                has_link = True
                                hkey = (
                                    getattr(est, "st_dev", 0),
                                    getattr(est, "st_ino", 0),
                                )
                                if hkey in hardlinks_seen:
                                    continue
                                hardlinks_seen.add(hkey)
                            total += size
                            count += 1
                    except OSError:
                        continue
        except OSError:
            # v0.9.3：读取失败的目录不再写入 memo（此前会缓存成 (0,0)，
            # 让被占用/无权限的目录从此在预览里"消失"，且不计入 skipped）。
            failed = True
        if memo is not None and not failed and not has_link:
            memo[key] = (total, count)
        return total, count, has_link

    total, count, _has_link = _measure(path, 0)
    return (total, count)


# ===========================================================================
# 公共过滤函数（消除重复）
# ===========================================================================
def _pattern_matches_dir(base: Path, candidate: Path, pattern: str) -> bool:
    """``candidate`` 自身（相对 ``base``）是否匹配 glob ``pattern``（v0.9.10）。

    ``Path.glob`` / ``Path.rglob`` **永远不包含起点目录自身**（``base.rglob("*")``
    不会产出 ``base``），因此当 base 本身就符合规则（例如规则写
    ``base="%WINDIR%/System32/winevt/Logs"``、``pattern="*"``，意图就是清空该
    目录里的所有子目录）时，这条规则会在**每一个平台**上都静默空转；
    在 POSIX 上又因为 Windows 风格反斜杠与 ``os.sep`` 归一化的差异，
    相同规则在 Windows 上"看起来还好"、到 Linux/macOS 上匹配全失
    （``--audit-rules`` 里"目录存在但匹配不到内容"大量出自这一类）。

    判定口径与 ``Path.glob`` 对齐：先把候选相对 base 的路径拆成组件，比对
    模式的最右段；模式不含分隔符时只比最后一层（``*`` 匹配任意目录名），
    含分隔符时要求**尾部连续组件**全等（``Default/*`` 可匹配
    ``Default/Cache``，但不会匹配 ``x/Default/Cache`` 之外的东西）。
    """
    if not pattern:
        return False
    if normalize(candidate) == normalize(base):
        # 起点自身：相对路径是 "."，按目录/文件名本身比对
        rel_name = candidate.name
        rel_parts: list[str] = []
    else:
        rel = PurePosixPath(*candidate.relative_to(base).parts)
        rel_name = rel.name
        rel_parts = list(rel.parts)
    pat = pattern.replace("\\", "/")
    if pat.lower() == rel_name.lower() or fnmatch.fnmatch(rel_name.lower(), pat.lower()):
        return True
    if "/" not in pat:
        return False
    pat_parts = [p for p in pat.split("/") if p not in ("", ".")]
    if len(pat_parts) > len(rel_parts):
        return False
    tail = rel_parts[len(rel_parts) - len(pat_parts):]
    return all(
        fnmatch.fnmatch(c.lower(), p.lower())
        for c, p in zip(tail, pat_parts, strict=True)
    )


def _safe_glob(base: Path, pattern: str, *, recursive: bool = False) -> Iterator[Path]:
    """惰性遍历 glob 结果，单个条目出错不影响整条规则（v0.9.3）。

    此前 ``base.glob(...)`` 的**迭代**不在任何 try 内，一个 OSError 会让整条
    规则的结果作废（用户看到"这条规则没东西可清"，而非"部分条目读不到"）。

    ``recursive=True``（v0.9.9）：用 ``rglob`` 递归匹配 —— 开始菜单 / 桌面等
    目录是**多层结构**，单层 glob 会漏掉大多数目标。
    """
    try:
        it = base.rglob(pattern) if recursive else base.glob(pattern)
    except (OSError, ValueError):
        return
    while True:
        try:
            item = next(it)
        except StopIteration:
            return
        except (OSError, ValueError):
            continue
        # glob pattern 可以含 ``..``，而且也可能穿过 base 内的 junction / symlink
        # （例如 ``*/Cache`` 命中 ``base/link/Cache``）。不能只检查最终 item：
        # 最终 Cache 是普通目录时，is_reparse_point(Cache) 看不到中间的 link。
        if _candidate_within_base_without_links(base, item):
            yield item


def _iter_files_no_reparse(base: Path, pattern: str) -> Iterator[Path]:
    """递归列出普通文件，**显式剪枝符号链接 / junction 目录**。

    v0.9.18：``_scan_broken_shortcuts`` 原来用 ``Path.rglob``；如果开始菜单/
    桌面里有一个 junction 指向外部磁盘，rglob 会进入链接目标，把外部的
    ``.lnk`` 也收进来，随后可能被当作死链删除。这里只走真实目录。
    """
    stack = [base]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    child = Path(entry.path)
                    try:
                        if is_reparse_point(child):
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(child)
                        elif entry.is_file(follow_symlinks=False) and fnmatch.fnmatch(
                            child.name.lower(), pattern.lower()
                        ):
                            yield child
                    except OSError:
                        continue
        except OSError:
            continue


def _is_file_safe(p: Path) -> bool:
    """``p.is_file()`` 的容错版本（读不到按"不是文件"处理）。"""
    try:
        return p.is_file()
    except OSError:
        return False


def _has_extracted_sibling_dir(path: Path) -> bool:
    """判断压缩包旁边是否有同名解压目录（``foo.zip`` → ``foo/``）。

    仅用于 ``require_extracted_sibling`` 规则：只有用户已经解压过、原始压缩包
    才更可能是残留。支持 ``foo.tar.gz`` 这类多级后缀，逐级去掉后缀检查。
    """
    stem = path.name
    while "." in stem:
        stem = stem.rsplit(".", 1)[0]
        if not stem:
            break
        candidate = path.with_name(stem)
        try:
            if candidate.is_dir() and not is_reparse_point(candidate):
                return True
        except OSError:
            continue
    return False


def _filter_and_build_file_targets(
    file_paths: Iterator[Path],
    category_key: str,
    is_protected,
    min_size_bytes: int = 0,
    older_than_secs: int = 0,
    label: str = "",
    ext_filter: set[str] | None = None,
    skip_if_in_use: bool = False,
    require_extracted_sibling: bool = False,
) -> list[Target]:
    """从文件路径迭代器中筛选符合条件的文件，构造 Target 列表。

    该函数抽取了 _scan_glob_files 和 _scan_files_by_rule 的公共逻辑，
    用于统一处理文件过滤、保护检查、stat 获取和 Target 构造。

    Args:
        file_paths: 文件路径迭代器（如 glob 或 walk 产出）
        category_key: 分类键名
        is_protected: 保护检查函数
        min_size_bytes: 最小体积阈值（字节），0 表示不限制
        older_than_secs: 最旧修改时间阈值（秒），0 表示不限制
        label: 目标标签
        ext_filter: 允许的扩展名集合（小写、带点），None 表示不限制
        require_extracted_sibling: 只保留旁边存在同名解压目录的压缩包

    Returns:
        list[Target]: 满足条件的文件 Target 列表
    """
    now = time.time()
    targets: list[Target] = []
    for p in file_paths:
        try:
            if not p.is_file():
                continue
        except OSError:
            continue
        if is_reparse_point(p):
            # v0.9.3：链接指向的文件不当作本地文件（体积虚高 + 删除必然失败）
            continue
        if is_protected(p):
            continue
        if require_extracted_sibling and not _has_extracted_sibling_dir(p):
            continue
        if ext_filter is not None and p.suffix.lower() not in ext_filter:
            continue
        try:
            st = p.stat()
        except OSError:
            continue
        # 应用过滤条件
        if st.st_size < min_size_bytes:
            continue
        if older_than_secs > 0 and (now - st.st_mtime) < older_than_secs:
            continue
        targets.append(
            Target(
                path=p,
                kind=TargetKind.FILE,
                action=TargetAction.DELETE,
                category=category_key,
                size=st.st_size,
                file_count=1,
                label=label,
                skip_if_in_use=skip_if_in_use,
            )
        )
    return targets


def _parse_ext_set(spec: dict[str, Any]) -> set[str] | None:
    """把规则里的 ``ext`` 字段解析为小写带点扩展名集合。

    支持 ``ext`` 为列表或逗号分隔字符串（如 ``[".log", "tmp"]`` / ``".log,.tmp"``）。
    """
    raw = spec.get("ext")
    if not raw:
        return None
    if isinstance(raw, str):
        items = raw.replace("，", ",").replace(";", ",").split(",")
    elif isinstance(raw, (list, tuple, set)):
        items = list(raw)
    else:
        return None
    out: set[str] = set()
    for item in items:
        e = str(item).strip().lower()
        if not e:
            continue
        if not e.startswith("."):
            e = "." + e
        out.add(e)
    return out or None


# ===========================================================================
# 各类 target 的扫描实现
# ===========================================================================
def _candidate_paths(spec: dict[str, Any]) -> list[Path]:
    """取出规则的所有候选路径（``path`` + 可选 ``paths``），展开并去重。

    v0.9.8：用于「同一软件不同版本目录布局」的兼容。给出多个候选路径后，
    存在哪个就清理哪个；只写 ``path`` 的老规则行为完全不变。
    """
    raw: list[str] = []
    if isinstance(spec.get("path"), str) and spec["path"]:
        raw.append(spec["path"])
    extra = spec.get("paths")
    if isinstance(extra, (list, tuple)):
        raw.extend(p for p in extra if isinstance(p, str) and p)
    out: list[Path] = []
    seen: set[str] = set()
    for r in raw:
        try:
            p = expand_path(r)
        except Exception:  # noqa: BLE001 单个候选路径展开失败不影响其它候选
            continue
        key = normalize(p)
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


def _scan_clear_dir(
    spec: dict[str, Any], category_key: str, is_protected, size_memo: dict | None = None
) -> list[Target]:
    label = spec.get("label", "")
    targets: list[Target] = []
    for base in _candidate_paths(spec):
        if not _base_scannable(base, is_protected):
            logger.warning("跳过不存在、受保护或路径组件含符号链接/junction 的清空目标: %s", base)
            continue
        size, count = _dir_size(base, is_protected, memo=size_memo)
        if size == 0 and count == 0:
            continue
        targets.append(
            Target(
                path=base,
                kind=TargetKind.DIR,
                action=TargetAction.CLEAR,
                category=category_key,
                size=size,
                file_count=count,
                label=label,
                skip_if_in_use=bool(spec.get("skip_if_in_use")),
            )
        )
    return targets


def _scan_delete_dir(
    spec: dict[str, Any], category_key: str, is_protected, size_memo: dict | None = None
) -> list[Target]:
    """扫描 delete_dir 目标；``path`` 与 ``paths`` 两种写法都支持。"""
    label = spec.get("label", "")
    targets: list[Target] = []
    for base in _candidate_paths(spec):
        if not _base_scannable(base, is_protected):
            logger.warning("跳过不存在、受保护或路径组件含符号链接/junction 的删除目标: %s", base)
            continue
        size, count = _dir_size(base, is_protected, memo=size_memo)
        targets.append(
            Target(
                path=base,
                kind=TargetKind.DIR,
                action=TargetAction.DELETE,
                category=category_key,
                size=size,
                file_count=count,
                label=label,
                skip_if_in_use=bool(spec.get("skip_if_in_use")),
            )
        )
    return targets


def _scan_glob_dirs(
    spec: dict[str, Any], category_key: str, is_protected, size_memo: dict | None = None
) -> list[Target]:
    # v0.9.8：支持 ``bases``（多基目录）以兼容同一软件的**不同版本目录布局**。
    # 例：微信 4.x 的小程序缓存早期版本在 ``radium/web``、新版在 ``radium/cache``；
    # 只写一个路径会导致在另一种布局的机器上规则静默空转。给出候选基目录后，
    # 存在哪个就扫哪个（都存在的机器上两者都会被清理），互不影响。
    # 仍保留原有单 ``base`` 写法，老规则与自定义规则完全兼容。
    raw_bases: list[str] = []
    if isinstance(spec.get("base"), str) and spec["base"]:
        raw_bases.append(spec["base"])
    extra = spec.get("bases")
    if isinstance(extra, (list, tuple)):
        raw_bases.extend(b for b in extra if isinstance(b, str) and b)
    if not raw_bases:
        return []
    # v0.9.3 安全增强：pattern 必须显式给出。此前缺省 "*" 会让一条"漏写 pattern"
    # 的规则变成"清空 base 下所有子目录"。
    pattern = spec.get("pattern")
    if not pattern:
        logger.warning("规则缺少 pattern，已跳过（避免误清空整个 base）: base=%s",
                       raw_bases[0])
        return []
    action = str(spec.get("action", "clear") or "clear").lower()
    if action not in ("clear", "delete"):
        logger.warning("规则 action 非法(%r)，按 clear 处理: base=%s", spec.get("action"), raw_bases[0])
        action = "clear"
    label = spec.get("label", "")
    skip_in_use = bool(spec.get("skip_if_in_use"))

    # 展开并按规范化路径去重（多个基目录可能指向同一处）
    bases: list[Path] = []
    seen_bases: set[str] = set()
    for rb in raw_bases:
        try:
            b = expand_path(rb)
        except Exception:  # noqa: BLE001 单个路径展开失败不影响其它候选
            continue
        key = normalize(b)
        if key not in seen_bases:
            seen_bases.add(key)
            bases.append(b)

    act = TargetAction.CLEAR if action == "clear" else TargetAction.DELETE
    targets: list[Target] = []
    seen_targets: set[str] = set()
    for base in bases:
        # v0.9.28：base 自身是 junction/受保护目录时不扫（此前只查 exists，
        # _safe_glob 会跟随根链接枚举链接目标的子项）。
        if not _base_scannable(base, is_protected):
            continue
        # v0.9.10：glob 不会产出起点目录自身，若 base 自己就匹配 pattern
        # （如 pattern="*" 且意图是清空该目录下的所有层），先补上 base 本身，
        # 否则这条规则会在所有平台上静默空转。
        candidates: list[Path] = []
        try:
            if _pattern_matches_dir(base, base, pattern):
                candidates.append(base)
        except (OSError, ValueError):
            pass
        candidates.extend(_safe_glob(base, pattern))
        for m in candidates:
            try:
                if is_reparse_point(m) or not m.is_dir():
                    continue
            except OSError:
                continue
            if is_protected(m):
                continue
            # 多基目录去重：同一物理目录只产出一个目标，避免重复统计/重复删除
            tkey = normalize(m)
            if tkey in seen_targets:
                continue
            seen_targets.add(tkey)
            size, count = _dir_size(m, is_protected, memo=size_memo)
            if size == 0 and count == 0:
                continue
            targets.append(
                Target(
                    path=m,
                    kind=TargetKind.DIR,
                    action=act,
                    category=category_key,
                    size=size,
                    file_count=count,
                    label=label,
                    skip_if_in_use=skip_in_use,
                )
            )
    return targets


def _scan_glob_files(
    spec: dict[str, Any], category_key: str, is_protected, size_memo: dict | None = None
) -> list[Target]:
    base_str = spec.get("base", "")
    if not base_str:
        return []
    base = expand_path(base_str)
    # v0.9.28：base 可以是目录或单个文件（v0.9.10），但一律不得是
    # junction/符号链接或受保护路径（此前只查 exists，会跟随根链接）。
    if not _base_scannable(base, is_protected, allow_file=True):
        return []
    # v0.9.3：pattern 必须显式给出（缺省 "*" 会误删整个 base 下的文件）
    pattern = spec.get("pattern")
    if not pattern:
        logger.warning("规则缺少 pattern，已跳过（避免误删整个 base 下的文件）: base=%s", base_str)
        return []
    label = spec.get("label", "")
    min_size_bytes = int(spec.get("min_size_mb", 0) or 0) * 1024 * 1024
    older_than_secs = int(spec.get("older_than_days", 0) or 0) * 86400

    # 复用公共过滤函数：传入生成器，惰性过滤
    # （_safe_glob 保证单个条目 OSError 不会让整条规则的结果作废）
    # v0.9.10：base 自身若匹配 pattern 也要参与（glob 不产出起点目录，
    # 例如规则 base=<某个 .db 文件> + pattern="*.db"）；
    # _filter_and_build_file_targets 里有 is_file() 正向过滤，
    # 目录不会被误当成文件清理。
    extra: list[Path] = []
    try:
        if base.is_file() and _pattern_matches_dir(base, base, pattern):
            extra.append(base)
    except OSError:
        pass
    return _filter_and_build_file_targets(
        (m for m in [*extra, *_safe_glob(base, pattern)] if _is_file_safe(m)),
        category_key,
        is_protected,
        min_size_bytes=min_size_bytes,
        older_than_secs=older_than_secs,
        label=label,
        ext_filter=_parse_ext_set(spec),
        skip_if_in_use=bool(spec.get("skip_if_in_use")),
        require_extracted_sibling=bool(spec.get("require_extracted_sibling")),
    )


def _resolve_bases(spec: dict[str, Any]) -> list[Path]:
    """find_dirs 的扫描基目录。

    - ``<CWD>`` 占位符替换为当前工作目录；
    - 追加配置文件 ``dev_artifact_bases`` 中用户指定的目录。
    """
    from .config import load_config  # 延迟导入，避免循环依赖

    bases: list[Path] = []
    for b in spec.get("bases", []):
        if b == "<CWD>":
            bases.append(Path.cwd())
        elif isinstance(b, str) and b:
            bases.append(expand_path(b))
    for extra in (load_config().get("dev_artifact_bases") or []) or []:
        if isinstance(extra, str) and extra:
            bases.append(expand_path(extra))
    # 去重
    seen: set[str] = set()
    ordered: list[Path] = []
    for p in bases:
        key = normalize(p)
        if key not in seen:
            seen.add(key)
            ordered.append(p)
    return ordered


def _scan_find_dirs(
    spec: dict[str, Any],
    category_key: str,
    is_protected,
    max_depth: int = 20,
    size_memo: dict | None = None,
) -> list[Target]:
    names = {n.lower() for n in spec.get("names", [])}
    bases = _resolve_bases(spec)
    if not bases:
        return []
    # 规则可自带 max_depth（取与全局 scan_depth 的较小值），
    # 例如 Steam 库只需下探 3 层即可找到 shadercache，避免遍历上百 GB 游戏文件。
    try:
        rule_depth = int(spec.get("max_depth") or 0)
    except (TypeError, ValueError):
        rule_depth = 0
    if rule_depth > 0:
        max_depth = min(max_depth, rule_depth)
    action = (
        TargetAction.CLEAR
        if spec.get("action", "delete") == "clear"
        else TargetAction.DELETE
    )
    label = spec.get("label", "")
    seen: set[str] = set()
    targets: list[Target] = []
    skip_in_use = bool(spec.get("skip_if_in_use"))
    for base in bases:
        if not _base_scannable(base, is_protected):
            continue
        # 只遍历一层找到候选目录名；找到后不下降（它们本身就是待删目标）
        # 这里仍然使用 DEFAULT_SKIP_DIRNAMES 以加速查找
        for child, is_dir in _walk_dir(base, is_protected, max_depth=max_depth, find_names=names):
            if not is_dir:
                continue
            if child.name.lower() in names:
                if is_reparse_point(child):
                    continue  # v0.9.3：不把链接当作删除目标
                key = normalize(child)
                if key in seen:
                    continue
                seen.add(key)
                size, count = _dir_size(child, is_protected, memo=size_memo)
                if size == 0 and count == 0:
                    continue  # 空目录无空间可释放，不占预览位置
                targets.append(
                    Target(
                        path=child,
                        kind=TargetKind.DIR,
                        action=action,
                        category=category_key,
                        size=size,
                        file_count=count,
                        label=label,
                        skip_if_in_use=skip_in_use,
                    )
                )
    return targets


def _scan_files_by_rule(
    spec: dict[str, Any], category_key: str, is_protected, size_memo: dict | None = None
) -> list[Target]:
    base_str = spec.get("base", "")
    if not base_str:
        return []
    base = expand_path(base_str)
    # v0.9.28：根目录重解析点/保护检查与其它 handler 统一（此前只查 is_dir，
    # 会跟随 junction 扫进链接目标）。
    if not _base_scannable(base, is_protected):
        return []
    label = spec.get("label", "")
    min_size_bytes = int(spec.get("min_size_mb", 0) or 0) * 1024 * 1024
    older_than_secs = int(spec.get("older_than_days", 0) or 0) * 86400
    ext_filter = _parse_ext_set(spec)
    pattern = spec.get("pattern")

    # v0.9.28：支持 recursive（默认 True，与 broken_shortcuts 同一字段语义）。
    # downloads 规则承诺"不递归、不碰子目录"，此前 _walk_dir 无深度限制会全树
    # 遍历，与规则文案矛盾；显式 recursive=false 时只取根目录层的文件。
    recursive = bool(spec.get("recursive", True))
    walk_depth = None if recursive else 0
    # 使用 _walk_dir 生成所有文件路径，传入空集合以不跳过任何子目录（确保完整覆盖）
    file_paths = (
        child
        for child, is_dir in _walk_dir(base, is_protected, skip_names=set(), max_depth=walk_depth)
        if not is_dir
    )

    # 复用公共过滤函数
    targets = _filter_and_build_file_targets(
        file_paths,
        category_key,
        is_protected,
        min_size_bytes=min_size_bytes,
        older_than_secs=older_than_secs,
        label=label,
        ext_filter=ext_filter,
        skip_if_in_use=bool(spec.get("skip_if_in_use")),
    )
    if pattern:
        # 额外按通配符过滤（如 base 下只需 *.log）：用 fnmatch 匹配文件名
        targets = [t for t in targets if fnmatch.fnmatch(t.path.name.lower(), pattern.lower())]
    return targets


def _scan_empty_dirs(
    spec: dict[str, Any], category_key: str, is_protected, size_memo: dict | None = None
) -> list[Target]:
    """扫描 base 下的空目录（自底向上，父目录因子目录被删也可能变空）。

    ``min_age_days``：只处理修改时间早于 N 天的空目录（默认 0 = 不限制），
    避免删掉刚创建、程序正要写入的临时目录。
    受保护目录、重解析点、base 自身一律不产出。
    """
    base_str = spec.get("base", "")
    if not base_str:
        return []
    base = expand_path(base_str)
    # v0.9.28：统一入口检查（此前缺根重解析点判定，junction 会被跟随）。
    if not _base_scannable(base, is_protected):
        return []
    label = spec.get("label", "")
    min_age_days = int(spec.get("min_age_days", 0) or 0)
    cutoff = time.time() - min_age_days * 86400 if min_age_days > 0 else None

    # 收集所有子目录（深度优先，自底向上判断，便于父目录连带判定）
    dirs: list[Path] = []
    for child, is_dir in _walk_dir(base, is_protected, skip_names=set()):
        if is_dir:
            dirs.append(child)
    dirs.sort(key=lambda p: len(p.parts), reverse=True)

    empty_now: set[str] = set()
    targets: list[Target] = []
    for d in dirs:
        if is_protected(d) or is_reparse_point(d):
            continue
        try:
            entries = list(os.scandir(d))
        except OSError:
            continue
        # 只把「没有条目」或「条目都是已被判定为空目录的子目录」视为空
        still_has_content = False
        for e in entries:
            try:
                if e.is_dir(follow_symlinks=False) and normalize(Path(e.path)) in empty_now:
                    continue
            except OSError:
                pass
            still_has_content = True
            break
        if still_has_content:
            continue
        if cutoff is not None:
            try:
                if d.stat().st_mtime >= cutoff:
                    continue
            except OSError:
                continue
        empty_now.add(normalize(d))
        targets.append(
            Target(
                path=d,
                kind=TargetKind.DIR,
                action=TargetAction.DELETE,
                category=category_key,
                size=0,
                file_count=0,
                label=label,
            )
        )
    return targets


def _scan_zero_byte_files(
    spec: dict[str, Any], category_key: str, is_protected, size_memo: dict | None = None
) -> list[Target]:
    """扫描 base 下的 0 字节残留文件（安装中断/日志轮转留下的空壳）。"""
    base_str = spec.get("base", "")
    if not base_str:
        return []
    base = expand_path(base_str)
    # v0.9.28：统一入口检查（此前缺根重解析点/保护判定）。
    if not _base_scannable(base, is_protected):
        return []
    label = spec.get("label", "")
    older_than_secs = int(spec.get("older_than_days", 0) or 0) * 86400
    ext_filter = _parse_ext_set(spec)
    now = time.time()
    targets: list[Target] = []
    for child, is_dir in _walk_dir(base, is_protected, skip_names=set()):
        if is_dir or is_protected(child):
            continue
        if ext_filter is not None and child.suffix.lower() not in ext_filter:
            continue
        try:
            st = child.stat()
        except OSError:
            continue
        if st.st_size != 0:
            continue
        if older_than_secs > 0 and (now - st.st_mtime) < older_than_secs:
            continue
        targets.append(
            Target(
                path=child,
                kind=TargetKind.FILE,
                action=TargetAction.DELETE,
                category=category_key,
                size=0,
                file_count=1,
                label=label,
            )
        )
    return targets


def _sqlite_reclaimable(path: Path) -> int:
    """估算 SQLite 库执行 VACUUM 可回收的字节数（空闲页数 × 页大小）。

    v0.9.3 修正：此前直接把**整库大小**当作"可释放"，让 ``database_compact``
    （safe 分类）把合计数字虚高——History 库 500 MB 就虚报 500 MB，而 VACUUM
    通常只回收几个百分点的空闲页。只读打开，失败返回 0。
    """
    import sqlite3
    from urllib.parse import quote

    try:
        # v0.9.29：URI 必须转义 ?/#/% 等字符，否则文件名含这些字符时
        # connect 静默失败 → compact 目标漏报（此前直接拼 as_posix）。
        uri = "file:" + quote(path.as_posix(), safe="/:") + "?mode=ro"
        con = sqlite3.connect(uri, uri=True)
        try:
            page = con.execute("PRAGMA page_size").fetchone()
            free = con.execute("PRAGMA freelist_count").fetchone()
        finally:
            con.close()
        if not page or not free:
            return 0
        return max(int(page[0]) * int(free[0]), 0)
    except (sqlite3.Error, OSError, TypeError, ValueError, IndexError):
        return 0


def _scan_broken_shortcuts(
    spec: dict[str, Any], category_key: str, is_protected, size_memo: dict | None = None
) -> list[Target]:
    """扫描**失效快捷方式**（``.lnk`` 目标已不存在）——只产出确定失效的那些。

    对应火绒「快捷方式」清理项：清理卸载软件后残留的死链。

    安全设计（与 :mod:`pc_cleaner.lnk` 的分级判定配套）：

    - 只有 ``V_BROKEN``（**目标所在卷可访问、但目标确实不存在**）才作为可清理目标；
    - ``V_UNAVAILABLE``（离线盘 / 未插移动盘 / 断开的共享）**不计入**，否则会把
      "插上盘就能用"的快捷方式误删；
    - ``V_UNKNOWN``（URL 指向、shell 命名空间如文件资源管理器/回收站）、
      ``V_INVALID``（0 字节 UWP 占位符）同样不计入；
    - ``include_unavailable: true`` 时才把不可用项也列为目标（默认关闭）。

    ``exclude_dirs``：排除某些目录名（如 ``Startup``），避免动开机启动项。
    ``bases``：候选根目录列表（用户开始菜单 / 公共开始菜单 / 桌面 / 快速启动）。
    """
    from .lnk import V_BROKEN, V_UNAVAILABLE, classify, parse_shortcut

    raw_bases: list[str] = []
    if isinstance(spec.get("base"), str) and spec["base"]:
        raw_bases.append(spec["base"])
    extra = spec.get("bases")
    if isinstance(extra, (list, tuple)):
        raw_bases.extend(b for b in extra if isinstance(b, str) and b)
    if not raw_bases:
        return []

    pattern = spec.get("pattern") or "*.lnk"
    # 开始菜单 / 桌面 / 快速启动都是多层目录（如「开始菜单\Programs\System Tools\」），
    # 默认递归匹配；显式 "recursive": false 可退回单层。
    recursive = bool(spec.get("recursive", True))
    include_unavailable = bool(spec.get("include_unavailable"))
    exclude_dirs = {str(d).lower() for d in (spec.get("exclude_dirs") or [])}
    label = spec.get("label", "")
    skip_in_use = bool(spec.get("skip_if_in_use"))

    bases: list[Path] = []
    seen_bases: set[str] = set()
    for rb in raw_bases:
        try:
            b = expand_path(rb)
        except Exception:  # noqa: BLE001 单个候选展开失败不影响其它候选
            continue
        key = normalize(b)
        if key not in seen_bases:
            seen_bases.add(key)
            bases.append(b)

    targets: list[Target] = []
    seen_targets: set[str] = set()
    for base in bases:
        # v0.9.28：base 是 junction/受保护目录时不扫（此前只查 exists/is_dir）。
        if not _base_scannable(base, is_protected):
            continue
        candidates = (
            _iter_files_no_reparse(base, pattern)
            if recursive
            else _safe_glob(base, pattern)
        )
        for m in candidates:
            try:
                if is_reparse_point(m) or not m.is_file():
                    continue
            except OSError:
                continue
            if is_protected(m):
                continue
            # 目录名排除（如 Startup 开机启动目录）
            try:
                rel_parts = m.relative_to(base).parts
            except ValueError:
                rel_parts = (m.name,)
            if exclude_dirs and any(part.lower() in exclude_dirs for part in rel_parts[:-1]):
                continue
            tkey = normalize(m)
            if tkey in seen_targets:
                continue
            try:
                info = parse_shortcut(m)
            except Exception:  # noqa: BLE001 单个文件解析异常不影响整批扫描
                logger.debug("快捷方式解析异常: %s", m, exc_info=True)
                continue
            verdict, reason = classify(info)
            keep = verdict == V_BROKEN or (include_unavailable and verdict == V_UNAVAILABLE)
            if not keep:
                continue
            seen_targets.add(tkey)
            try:
                size = m.stat().st_size
            except OSError:
                size = 0
            targets.append(
                Target(
                    path=m,
                    kind=TargetKind.FILE,
                    action=TargetAction.DELETE,
                    category=category_key,
                    size=size,
                    file_count=1,
                    label=f"{label}（{reason}）" if reason else label,
                    skip_if_in_use=skip_in_use,
                )
            )
    return targets


def _scan_compact_db(
    spec: dict[str, Any], category_key: str, is_protected, size_memo: dict | None = None
) -> list[Target]:
    """扫描 SQLite 数据库文件，构造 COMPACT（压缩）目标。

    对应 BleachBit「整理优化数据库」：对浏览器 History / Web Data / Login Data /
    Cookies / places.sqlite 等执行 VACUUM 释放碎片，**不删除数据**。
    引擎侧通过 :func:`engine.compact_database` 执行。
    """
    base_str = spec.get("base", "")
    if not base_str:
        return []
    base = expand_path(base_str)
    # v0.9.28：统一入口检查（此前缺根重解析点/保护判定，junction 会被跟随）。
    if not _base_scannable(base, is_protected):
        return []
    pattern = spec.get("pattern")
    if not pattern:
        logger.warning("compact_db 规则缺少 pattern，已跳过: base=%s", base_str)
        return []
    label = spec.get("label", "")
    targets: list[Target] = []
    for m in _safe_glob(base, pattern):
        try:
            if is_reparse_point(m) or not m.is_file():
                continue
        except OSError:
            continue
        if is_protected(m):
            continue
        reclaimable = _sqlite_reclaimable(m)
        if reclaimable <= 0:
            continue  # 无碎片可回收，不占预览位置
        targets.append(
            Target(
                path=m,
                kind=TargetKind.FILE,
                action=TargetAction.COMPACT,
                category=category_key,
                size=reclaimable,
                file_count=1,
                label=label,
            )
        )
    return targets


# target 类型 -> 处理函数映射（find_dirs 特殊处理，支持 max_depth 参数）
_TARGET_HANDLERS = {
    "clear_dir": _scan_clear_dir,
    "delete_dir": _scan_delete_dir,
    "glob_dirs": _scan_glob_dirs,
    "glob_files": _scan_glob_files,
    "files_by_rule": _scan_files_by_rule,
    "compact_db": _scan_compact_db,
    "broken_shortcuts": _scan_broken_shortcuts,
    "empty_dirs": _scan_empty_dirs,
    "zero_byte_files": _scan_zero_byte_files,
}


# ===========================================================================
# 目标包含关系（子目标去重）——修复「嵌套目标重复计数」
# ===========================================================================
def _is_under(child: Path, parent: Path) -> bool:
    """child 是否严格位于 parent 之下（同路径不算）。"""
    c = normalize(child)
    p = normalize(parent)
    return c != p and c.startswith(p + os.sep)


def _drop_subsumed(
    targets: list[Target],
    accepted: list[Target] | None = None,
) -> tuple[list[Target], int]:
    """剔除被同批次「目录型目标」完整覆盖的子目标，返回 (保留列表, 剔除数)。

    问题背景：``dev_caches`` 里 ``%LOCALAPPDATA%/npm-cache`` 与
    ``npm-cache/_npx`` 同时命中时，``_npx`` 的字节数会被统计两次，
    「可释放空间」虚高（本机实测 413MB 被重复计入）。

    规则：
    - 只让 **DIR 目标**（clear/delete）覆盖其子路径；文件目标不覆盖任何东西；
    - COMPACT 目标（数据库压缩）不参与覆盖关系——压缩与删除是两种意图，
      且压缩目标都是单个文件，与目录目标不冲突；
    - ``accepted`` 允许传入「已经接受的上游目标」（跨分类去重用）。
    """
    pool = list(accepted or [])
    kept: list[Target] = []
    dropped_idx: set[int] = set()
    # 先让父目录/体积大的目标入池，避免「子目录先到」导致父目录被误判
    for idx, t in _sort_targets_for_subsumption(list(enumerate(targets))):
        # COMPACT（数据库压缩）与删除是两种意图：既不覆盖子项、也不被覆盖，
        # 否则「只压缩浏览器数据库」会被同一路径的删除类目标吞掉。
        if t.action is TargetAction.COMPACT:
            continue
        # 已被池中某个父目录目标覆盖 → 剔除（不重复计入体积）
        if any(
            p.kind is TargetKind.DIR
            and p.action is not TargetAction.COMPACT
            and _is_under(t.path, p.path)
            for p in pool
        ):
            dropped_idx.add(idx)
            continue
        # 目录型目标（清空/删除）本身入池，后续子项与它比较
        if t.kind is TargetKind.DIR:
            pool.append(t)
    for idx, t in enumerate(targets):
        if idx in dropped_idx:
            continue
        kept.append(t)
    return kept, len(dropped_idx)


def _sort_targets_for_subsumption(
    indexed: list[tuple[int, Target]],
) -> list[tuple[int, Target]]:
    """按「目录优先、路径层级浅优先、体积大优先」排序，便于父目标先入池。"""
    return sorted(
        indexed,
        key=lambda pair: (
            0 if pair[1].kind is TargetKind.DIR else 1,
            len(pair[1].path.parts),
            -pair[1].size,
        ),
    )


def _collect_spec_targets(
    spec: dict[str, Any],
    is_protected,
    scan_depth: int,
    size_memo: dict[str, tuple[int, int]],
    result: CategoryResult,
) -> list[Target]:
    """展开一个分类的所有 target 规则，返回去重后的 Target 列表。

    本函数只做扫描（无副作用），供 ``scan_spec`` 与并行 ``scan_all`` 复用。
    """
    key = spec["key"]
    seen: set[str] = set()
    collected: list[Target] = []
    for target_spec in spec.get("targets", []):
        if not isinstance(target_spec, dict):
            result.skipped += 1
            continue
        # v0.9.29：校验失败的自定义目标只供 --validate-rules 展示，绝不扫描
        if target_spec.get("_invalid"):
            continue
        ttype = target_spec.get("type")
        if not isinstance(ttype, str):
            # 畸形自定义规则：不猜类型，按跳过处理
            result.skipped += 1
            continue
        # find_dirs 特殊处理，传入 max_depth
        if ttype == "find_dirs":
            try:
                targets = _scan_find_dirs(
                    target_spec, key, is_protected,
                    max_depth=scan_depth, size_memo=size_memo,
                )
            except (PermissionError, OSError, ValueError):
                # 预期的遍历/权限类错误：跳过该 target，不影响整体扫描
                result.skipped += 1
                continue
            except Exception as exc:  # 安全增强：记录未知异常（控制台 + 日志）
                logger.exception("分类 %s 的 find_dirs 目标扫描异常: %s", key, exc)
                print(f"[扫描警告] 分类 {key} 的 find_dirs 目标扫描异常: {exc}", file=sys.stderr)
                result.skipped += 1
                continue
        else:
            handler = _TARGET_HANDLERS.get(ttype)
            if handler is None:
                continue
            try:
                targets = handler(target_spec, key, is_protected, size_memo=size_memo)
            except (PermissionError, OSError, ValueError):
                result.skipped += 1
                continue
            except Exception as exc:  # 安全增强：记录未知异常（控制台 + 日志）
                logger.exception("分类 %s 的 %s 目标扫描异常: %s", key, ttype, exc)
                print(f"[扫描警告] 分类 {key} 的 {ttype} 目标扫描异常: {exc}", file=sys.stderr)
                result.skipped += 1
                continue
        for t in targets:
            tpath = normalize(t.path)
            if tpath in seen:
                continue
            seen.add(tpath)
            # 目标级元数据：仅覆盖规则显式声明的部分，空值沿用分类。
            t.risk = str(target_spec.get("risk") or "")
            t.default_selected = target_spec.get("default_selected")
            collected.append(t)
    return collected


def scan_spec(
    spec: dict[str, Any],
    is_protected=None,
    scan_depth: int = 20,
    on_progress: ScanProgressCB | None = None,
    progress_idx: int = 0,
    progress_total: int = 0,
    size_memo: dict[str, tuple[int, int]] | None = None,
) -> CategoryResult:
    """扫描单个分类规格，返回 CategoryResult。

    ``size_memo``：跨 target/分类共享的目录大小缓存（见 ``_dir_size``）；
    None 时在本分类内新建一个。
    分类内部同样做「嵌套目标去重」：父目录目标覆盖其子目录目标，避免同一份
    空间被重复计入（见 ``_drop_subsumed``）。
    """
    key = spec["key"]
    label = spec.get("label") or category_label(key)
    if is_protected is None:
        is_protected = make_protect_check()
    if size_memo is None:
        size_memo = {}

    t0 = time.time()

    result = CategoryResult(
        key=key,
        label=label,
        risk=str(spec.get("risk") or "safe"),
        requires_admin=spec_requires_admin(spec),
        all_excluded=bool(spec.get("all_excluded", False)),
        note=str(spec.get("note") or ""),
        group=str(spec.get("group") or category_group(key)),
    )

    # v0.9.29：校验失败的自定义分类只供 --validate-rules 展示，绝不扫描
    if spec.get("_invalid"):
        result.scanned = True
        return result

    if on_progress:
        on_progress(label, progress_idx, progress_total)

    # 需要管理员权限但当前未提权：跳过扫描并给出提示
    if result.requires_admin and not is_admin():
        result.admin_blocked = True
        result.scanned = True
        result.scan_duration = time.time() - t0
        return result

    collected = _collect_spec_targets(spec, is_protected, scan_depth, size_memo, result)
    result.targets, _dropped = _drop_subsumed(collected)
    if spec.get("partial_if_in_use"):
        for target in result.targets:
            target.partial_if_in_use = True
    result.scanned = True
    result.scan_duration = time.time() - t0
    return result


def _scan_one_spec_parallel(
    spec: dict[str, Any],
    is_protected,
    scan_depth: int,
    size_memo: dict[str, tuple[int, int]],
) -> CategoryResult:
    """并行扫描辅助函数（不触发进度回调，进度由主线程汇总输出）。"""
    return scan_spec(spec, is_protected, scan_depth=scan_depth, size_memo=size_memo)


def scan_all(
    specs: list[dict[str, Any]],
    scan_depth: int = 20,
    on_progress: ScanProgressCB | None = None,
    workers: int = 0,
    on_category_done: Callable[[CategoryResult], None] | None = None,
    claim_keys: set[str] | None = None,
) -> list[CategoryResult]:
    """扫描所有分类（不含回收站），返回结果列表。

    ``recycle_bin`` 由 CLI 特殊处理，不在此扫描。
    跨分类做全局去重：同一路径出现在多个分类时只保留第一次出现的 Target，
    且共享同一个目录大小缓存（``_dir_size`` 对同一目录只递归遍历一次）。
    例外：**COMPACT（数据库压缩）目标不参与删除类去重** —— 压缩与删除是两种
    不同意图，用户可能只选 ``database_compact`` 而删除类分类先行占用了同一路径，
    此时应保留 COMPACT 目标（对 COMPACT 自身单独去重即可）。

    ``scan_depth``：find_dirs 遍历深度限制（默认 20 层）。
    ``on_progress``：扫描进度回调 (category_label, current_idx, total)。
    ``workers``：并行扫描线程数（>1 时启用；目录遍历是 I/O 密集，线程池即可提速）。
    结果顺序始终与 ``specs`` 顺序一致，与 ``workers`` 取值无关。
    ``on_category_done``：**每个分类扫完即回调**（v0.9.7 新增），并行模式下也
    按完成顺序实时触发，用于累加"已找到目标/字节数"等实时统计——此前并行
    模式要等全部扫完才一次性回放进度，进度条形同虚设。
    ``claim_keys``：v0.9.18 新增。只在**这些分类**之间做跨分类去重/父目录归并；
    未选中的分类即使先扫到同一路径，也不会把目标从选中分类手里“抢走”。
    为 ``None`` 时保持旧行为，但 ``all_excluded`` 分类默认不参与认领（它们
    只能被显式 `--clean` 选中，不能吞掉 `downloads` 等普通分类的目标）。
    """
    is_protected = make_protect_check()
    size_memo: dict[str, tuple[int, int]] = {}
    scan_specs = [s for s in specs if s.get("key") != "recycle_bin"]
    total = len(scan_specs)

    if workers and workers > 1 and total > 1:
        from concurrent.futures import ThreadPoolExecutor, as_completed

        slots: list[CategoryResult | None] = [None] * total
        with ThreadPoolExecutor(max_workers=min(workers, total)) as pool:
            futures = {
                pool.submit(
                    _scan_one_spec_parallel, spec, is_protected, scan_depth, size_memo
                ): i
                for i, spec in enumerate(scan_specs)
            }
            # v0.9.7：按**完成顺序**回放进度（此前是提交顺序 + 全部扫完才回调，
            # 并行扫描时进度条形同虚设）。结果仍按 slots 下标保证顺序稳定。
            done = 0
            for fut in as_completed(futures):
                idx = futures[fut]
                done += 1
                try:
                    result = fut.result()
                except Exception as exc:  # noqa: BLE001 单分类失败不影响其它分类
                    logger.exception("分类扫描线程异常: %s", exc)
                    spec = scan_specs[idx]
                    result = CategoryResult(
                        key=str(spec.get("key") or "?"),
                        label=spec.get("label") or category_label(str(spec.get("key") or "?")),
                        risk=str(spec.get("risk") or "safe"),
                        note=str(spec.get("note") or ""),
                        group=str(spec.get("group") or category_group(str(spec.get("key") or "?"))),
                        scanned=True,
                    )
                slots[idx] = result
                if on_progress:
                    on_progress(result.label, done, total)
                if on_category_done:
                    try:
                        on_category_done(result)
                    except Exception:  # noqa: BLE001 统计回调异常不影响扫描
                        logger.debug("on_category_done 回调异常", exc_info=True)
        ordered = [r for r in slots if r is not None]
    else:
        ordered = []
        for idx, spec in enumerate(scan_specs, start=1):
            try:
                result = scan_spec(
                    spec, is_protected,
                    scan_depth=scan_depth,
                    on_progress=on_progress,
                    progress_idx=idx,
                    progress_total=total,
                    size_memo=size_memo,
                )
            except Exception as exc:  # noqa: BLE001 单分类失败不影响其它分类
                logger.exception("分类扫描异常: %s", exc)
                result = CategoryResult(
                    key=str(spec.get("key") or "?"),
                    label=spec.get("label") or category_label(str(spec.get("key") or "?")),
                    risk=str(spec.get("risk") or "safe"),
                    note=str(spec.get("note") or ""),
                    group=str(spec.get("group") or category_group(str(spec.get("key") or "?"))),
                    scanned=True,
                )
            ordered.append(result)
            if on_category_done:
                try:
                    on_category_done(result)
                except Exception:  # noqa: BLE001 统计回调异常不影响扫描
                    logger.debug("on_category_done 回调异常", exc_info=True)

    # 跨分类去重 + 跨分类嵌套目标去重（父目录目标覆盖子目录目标）
    seen_paths: set[str] = set()
    seen_compact: set[str] = set()
    accepted_dirs: list[Target] = []
    for res in ordered:
        # 未选中的分类不参与全局认领：否则 downloads_installers 这类
        # all_excluded 分类会先认领文件，导致单独 `--clean downloads` 时
        # downloads 一个目标都拿不到。
        if claim_keys is not None and res.key.lower() not in claim_keys:
            continue
        if claim_keys is None and res.all_excluded:
            continue
        deduped: list[Target] = []
        for t in res.targets:
            key = normalize(t.path)
            if t.action is TargetAction.COMPACT:
                if key in seen_compact:
                    continue
                seen_compact.add(key)
                deduped.append(t)
                continue
            if key in seen_paths:
                continue
            seen_paths.add(key)
            deduped.append(t)
        deduped, _dropped = _drop_subsumed(deduped, accepted=accepted_dirs)
        accepted_dirs.extend(
            t
            for t in deduped
            if t.kind is TargetKind.DIR and t.action is not TargetAction.COMPACT
        )
        res.targets = deduped
    return ordered


def recycle_bin_size() -> int:
    """估算回收站占用字节数（只读扫描各驱动器的 ``$Recycle.Bin``，不删除）。"""
    if sys.platform != "win32":
        return 0
    total = 0
    for drive in _system_drives():
        root = Path(drive) / "$Recycle.Bin"
        if not root.is_dir():
            continue
        total += _tree_size_no_links(root)
    return total


def _tree_size_no_links(root: Path) -> int:
    """统计目录树字节数（不跟随重解析点，逐项容错）。"""
    total = 0
    stack = [root]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    try:
                        child = Path(entry.path)
                        if is_reparse_point(child):
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(child)
                        else:
                            total += entry.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return total


def _system_drives() -> list[str]:
    """返回本机存在的盘符根路径列表，如 ``["C:\\", "D:\\"]``。

    v0.9.3：改用 ``GetLogicalDrives`` + ``GetDriveTypeW``，避免逐个
    ``os.path.exists("X:\\")`` 探测 26 个盘符时被离线的映射网络盘 /
    空读卡器阻塞（回收站统计会调用它）。
    v0.9.5：进一步**只保留本地固定盘**（``DRIVE_FIXED``）。可移动盘 / 光驱 /
    网络盘上没有可清理的回收站，但对它们做 ``$Recycle.Bin`` 的 ``is_dir`` /
    遍历 I/O 仍可能阻塞（离线网络盘 SMB 超时、空读卡器驱动超时），
    同样会让菜单启动 / 回收站统计卡顿。
    """
    if sys.platform != "win32":
        return []
    import string

    try:
        import ctypes

        mask = ctypes.windll.kernel32.GetLogicalDrives()
    except Exception:  # noqa: BLE001
        return []
    out: list[str] = []
    for i, letter in enumerate(string.ascii_uppercase):
        if not (mask >> i) & 1:
            continue
        drive = f"{letter}:\\"
        try:
            import ctypes

            dtype = ctypes.windll.kernel32.GetDriveTypeW(drive)
        except Exception:  # noqa: BLE001
            continue
        # DRIVE_FIXED = 3（本地固定盘）。离线映射网络盘返回 DRIVE_REMOTE(4)，
        # 读卡器/光驱返回 DRIVE_REMOVABLE(2) / DRIVE_CDROM(5)，全部跳过。
        if dtype == 3:
            out.append(drive)
    return out


# ===========================================================================
# 输出报告（供 CLI 使用）
# ===========================================================================
def print_report(results: list[CategoryResult]) -> None:
    """人类可读的扫描结果摘要输出（简略模式）。"""
    from .console import green, pad_cjk

    total_ref = 0
    print("已扫描候选清理目标：")
    print("-" * 56)
    for res in results:
        if not res.scanned or not res.targets:
            print(f"  {pad_cjk(res.label, 14)} (0 项)")
            continue
        total_ref += res.liberatable
        print(
            f"  {green(pad_cjk(res.label, 14))} {res.total_count} 项, "
            f"可释放 {green(format_size(res.liberatable))}"
        )
    print("-" * 56)
    print(f"  合计可释放: {green(format_size(total_ref))}")


def print_detail_report(
    results: list[CategoryResult],
    sort_by: str = "size_desc",
    max_items: int = 0,
) -> None:
    """详细扫描结果输出，展示每个分类下的具体目标目录/文件。

    sort_by: 'size_desc' | 'size_asc' | 'name_asc' | 'count_desc'
    max_items: 每个分类最多展示条数，0 表示不限制
    """
    from .console import bold, cyan, dim, green, red, separator, yellow

    print("")
    print(bold("╔══════════════════════════════════════════════════════════╗"))
    print(bold("║              详细扫描结果（完整目录列表）                ║"))
    print(bold("╚══════════════════════════════════════════════════════════╝"))
    print("")

    total_size = 0
    total_count = 0
    total_targets = 0

    for res in results:
        if not res.scanned:
            continue

        # 风险徽标
        if res.risk == "safe":
            badge = green("●")
        elif res.risk == "moderate":
            badge = yellow("●")
        else:
            badge = red("●")

        admin_tag = yellow(" [需管理员]") if res.requires_admin else ""

        if res.admin_blocked:
            print(f"  {badge} {bold(res.label)}{admin_tag}")
            print(f"    {yellow('⚠ 需管理员权限，已跳过扫描')}")
            print("")
            continue

        if not res.targets:
            print(f"  {badge} {bold(res.label)}{admin_tag}  (0 项)")
            print("")
            continue

        targets = res.sorted_targets(sort_by)
        if max_items > 0:
            shown = targets[:max_items]
            hidden_count = len(targets) - max_items
        else:
            shown = targets
            hidden_count = 0

        cat_size = res.liberatable
        cat_count = res.total_count
        total_size += cat_size
        total_count += cat_count
        total_targets += len(targets)

        print(f"  {badge} {bold(res.label)}{admin_tag}")
        print(f"    {dim(f'{len(targets)} 个目标, {cat_count} 个文件, 可释放 {green(format_size(cat_size))}')}")
        if res.note:
            from .console import get_terminal_width
            note = " ".join(res.note.split())
            width = max(20, (get_terminal_width() - 8) // 2)
            print(dim("    说明:"))
            for line in textwrap.wrap(
                note, width=width, break_long_words=False, break_on_hyphens=False
            ):
                print(dim("      " + line))
        print(f"    {dim('─' * 60)}")

        for i, t in enumerate(shown, 1):
            # 紧凑格式：序号 + 图标 + 路径 + 大小
            icon = t.kind_icon
            label_tag = f" {dim(f'({t.label})')}" if t.label else ""
            action_tag = dim(f"[{t.action_label}]")

            path_str = str(t.path)
            size_str = t.display_size
            count_str = f"{t.file_count} 文件" if t.kind is TargetKind.DIR else ""

            if t.kind is TargetKind.DIR:
                print(f"    {cyan(str(i).rjust(3))}. {icon} {path_str}{label_tag}")
                print(f"         {action_tag} {count_str}, {green(size_str)}")
            else:
                print(f"    {cyan(str(i).rjust(3))}. {icon} {path_str}{label_tag}")
                print(f"         {green(size_str)}")

        if hidden_count > 0:
            print(f"    {dim(f'... 以及另外 {hidden_count} 项（使用 --detail 查看更多或设置 preview_lines 调整）')}")

        print("")

    # 汇总
    # v0.9.9：去掉 `separator("═") if hasattr(separator, '__call__') else "=" * 60`
    # 这种写法 —— hasattr 恒为 True，三元表达式的 else 分支是永远走不到的死代码。
    print(separator("═"))
    print(f"  {bold('合计')}：{total_targets} 个目标, {total_count} 个文件, 可释放 {green(format_size(total_size))}")
    print(separator("═"))


def print_tree_report(results: list[CategoryResult]) -> None:
    """以树形结构展示扫描结果。"""
    from .console import bold, dim, green, red, yellow

    print("")
    print(bold("📁 扫描结果（树形视图）"))
    print("")

    total_size = 0

    for res in results:
        if not res.scanned or not res.targets:
            continue

        if res.risk == "safe":
            badge = green("●")
        elif res.risk == "moderate":
            badge = yellow("●")
        else:
            badge = red("●")

        cat_size = res.liberatable
        total_size += cat_size

        print(f"  {badge} {bold(res.label)} {dim(f'[{res.key}]')}")
        print(f"  │  {dim(f'{len(res.targets)} 个目标, 可释放 {green(format_size(cat_size))}')}")

        targets = res.sorted_targets("size_desc")
        for i, t in enumerate(targets):
            connector = "├──" if i < len(targets) - 1 else "└──"
            label_tag = f" {dim(f'← {t.label}')}" if t.label else ""
            print(f"  │  {connector} {t.kind_icon} {t.path.name}{label_tag}  {green(t.display_size)}")
            if t.kind is TargetKind.DIR:
                print(f"  │  {'│' if i < len(targets) - 1 else ' '}     {dim(f'{t.file_count} 文件, {t.action_label}')}")

        print("  │")
        print("")

    print(f"  {bold(f'合计可释放: {green(format_size(total_size))}')}")
