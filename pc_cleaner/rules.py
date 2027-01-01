"""清理分类规则（针对本机定制）。

这里的分类与路径基于对实际机器的探测与实测设计（详见 README / env.py），
集中命中真正存在的缓存：GPU 着色器缓存（NVIDIA/AMD/DirectX）、微信 4.x
网络缓存、Edge/Steam 网页缓存、游戏平台更新包、pnpm store（本机在
``D:\\.pnpm-store``）、系统临时文件等。

内置规则自 v0.6 起统一维护在随包附带的 ``rules.json`` 中（单一数据源），
本模块负责加载并做安全过滤（deep_only 深度规则、自定义规则合并）。

安全原则：
- 只清理"明确的缓存/临时"目录；绝不触碰用户数据与正在使用的文件。
- 微信 4.x：聊天数据在**数据目录**（如 ``D:\\WeixinShuju``，内含
  ``xwechat_files``），本工具只清理 ``%APPDATA%\\Tencent\\xwechat`` 下的
  网络缓存，**绝不**触碰数据目录（那块请用微信自带的存储空间管理清理）。
- GPU 着色器缓存（DXCache/GLCache/D3DSCache）可安全清理，程序会自动重建。

路径字符串支持 Windows 环境变量（如 ``%LOCALAPPDATA%``）与 ``~``。
本机适配探测见 :mod:`pc_cleaner.env`。
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path, PureWindowsPath
from typing import Any

# ===========================================================================
# 安全增强：系统关键文件黑名单（即使匹配到也禁止删除）
# ===========================================================================
# 这些文件位于系统根目录或关键位置，删除会导致系统无法启动或严重问题。
# 任何扫描规则若匹配到这些文件名，引擎会直接拒绝删除。
SYSTEM_CRITICAL_FILES = {
    "pagefile.sys",    # 虚拟内存页面文件
    "swapfile.sys",    # 交换文件
    "hiberfil.sys",    # 休眠文件
    "bootmgr",         # Windows 启动管理器
    "bootnxt",         # 启动管理器（NXT）
    "ntldr",           # 旧版 NT 加载器
    "ntdetect.com",    # 硬件检测
    "$mft",            # 主文件表（NTFS）
    "$bitmap",         # 位图文件（NTFS）
    "$logfile",        # 日志文件（NTFS）
    # v0.9.18：用户注册表配置单元，删除后用户配置/登录状态会损坏。
    "ntuser.dat",
    "usrclass.dat",
}

# ===========================================================================
# 受保护路径（黑名单）——匹配即跳过，绝不删除
# ===========================================================================
# 匹配语义（见 scanner.make_protect_check）：
# - 含环境变量 / `~` / 盘符 / 绝对形式的条目 → 展开后做**绝对路径前缀匹配**；
# - 其余相对条目（如 `windows\system32`、`weixinshuju`、`.git`）→ 按**路径组件
#   （目录名序列）全等匹配**，命中任意一层即视为受保护，例如 `windows\system32`
#   可命中 C:/Windows/System32 下的任意子路径，`.git` 可命中任意位置的项目仓库。
#   组件级全等匹配不会像子串匹配那样误伤（如 "windows" 不会误匹配 "windows.old"）。
# - 白名单清空例外（ALLOWED_CLEAR_ROOTS）内的路径不在此受保护（见
#   is_within_clear_root / is_clear_root），仍由引擎对根目录的删除做拦截。
DEFAULT_PROTECTED_PATTERNS: list[str] = [
    r"$recycle.bin",
    r"system volume information",
    r"windows\system32",
    r"windows\system",
    r"windows\syswow64",
    r"windows\systemapps",
    r"windows\winsxs",
    r"windows\temp",
    r"windows\softwaredistribution",
    # SECURITY.md 明确承诺不删除系统组件：Windows\Installer 是 MSI 缓存，
    # DriverStore 是驱动库（虽然已被 windows\system32 覆盖，显式列出避免
    # 以后调整前缀时静默失效）。
    r"windows\installer",
    r"windows\system32\driverstore",
    r"program files\windows nt",
    r"programdata\microsoft\windows defender",
    # 注意（v0.9.3）：曾有一条 appdata\local\microsoft\windows\explorer\thumbcache，
    # 它按「路径组件全等」匹配，只能命中名为 thumbcache 的**目录**，
    # 而真实的缩略图/图标缓存是 Explorer 目录下的 thumbcache_*.db / iconcache_*.db
    # 文件，因此该模式永远匹配不到、属于无效保护（已删除）。
    # 对应文件改为在 rules.json 里用 skip_if_in_use 处理（被 explorer 占用时跳过）。
    # 微信等用户数据，绝不自动删除
    r"weixin",
    r"weixinshuju",
    r"xwechat_files",
    # v0.9.11：补齐被漏掉的即时通讯数据目录名。
    # ``Documents/WeChat Files`` 是微信 3.x 的**默认聊天数据目录**，
    # rules.json 的 wechat_cache 分类说明里已明确写着「微信 3.x 数据目录
    # （Documents/WeChat Files）已从规则中移除，不再列入清理范围」——
    # 但这条决定只落在"规则里不写它"，没有落进这份保护名单，
    # 于是保护网对最常见的微信数据目录名是空的：实测
    # make_protect_check()(C:\Users\X\Documents\WeChat Files\a\b) 返回 False。
    # 一旦以后有人加了一条 base 覆盖 Documents 的规则（或用户自定义规则），
    # 「微信数据绝不删除」这条承诺就会被无声推翻。
    # 注意：只按**整体目录名**匹配，绝不写成子串 "wechat"——
    # 否则 %APPDATA%\Tencent\WeChat\Logs / Temp 也会被保护，
    # 而它们正是 rules.json 里有意清理的可重建内容。
    r"wechat files",
    r"tencent files",  # QQ 聊天数据（Documents/Tencent Files），同类用户数据
    # 开发工具相关
    r"\.git",
    r"\.venv",
    r"\.idea",
    r"\.vscode",
]

# 通用遍历时绝不下降进入的目录名（避免误删/放大扫描）
DEFAULT_SKIP_DIRNAMES: set[str] = {
    "$recycle.bin",
    "system volume information",
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    ".venv",
    "venv",
    "env",
    "__pycache__",      # 单独作为目标删除，不作为遍历下降点
    ".idea",
    ".vscode",
    "xwechat_files",    # 微信数据，遍历时跳过
    "wechat files",     # 微信 3.x 数据目录，遍历时跳过（v0.9.11）
    "tencent files",    # QQ 数据目录，遍历时跳过（v0.9.11）
    "weixinshuju",
    "windows.old",      # 功能更新残留，体积巨大且需单独处理
    "winsxs",           # 组件库，只允许系统工具（DISM）处理
    "driverstore",      # 驱动库，删除会破坏设备驱动
    "installer",        # MSI 安装包缓存，删除会影响卸载/修复
    "$windows.~bt",
    "$windows.~ws",
}

# ===========================================================================
# 受保护路径下的「白名单清空」例外
# ===========================================================================
# 某些目录位于受保护前缀之下（如 %WINDIR%\SoftwareDistribution 下的
# Download 更新缓存），但它们的*内容*是明确可安全重建的缓存。
# 列入本集合的目录只允许以 CLEAR（清空内容）方式被内置规则清理；
# DELETE（删除目录本身）或任何非白名单路径仍会被二次防御拒绝。
#
# 条目使用环境变量占位符（如 ``%WINDIR%``），在 ``is_within_clear_root``
# 每次调用时动态解析为绝对路径 —— 因此与系统盘符解耦：系统盘不是 C:
# 也能正确匹配（也兼容直接写绝对路径的旧式条目 / 测试注入）。
ALLOWED_CLEAR_ROOTS: set[str] = {
    r"%WINDIR%\SoftwareDistribution\Download",
    r"%WINDIR%\Prefetch",
    # 系统 Temp（%WINDIR%\Temp）：位于受保护前缀 windows\temp 之下，
    # 但内容是可安全重建的临时文件；只允许清空，删除目录本身仍被拒绝。
    r"%WINDIR%\Temp",
}

# ---------------------------------------------------------------------------
# 受保护前缀之下的「只允许清空内容」白名单（v0.9.3 新增）
# ---------------------------------------------------------------------------
# 这些目录本身位于受保护前缀（windows\system32）之下，此前导致
# rules.json 里针对它们的所有规则**永远扫描不到任何目标**（静默空转）：
# System32\LogFiles 实测有 31.9 MB 诊断日志却从未被清理。
#
# 语义与 ALLOWED_CLEAR_ROOTS 的差别：
# - 二者都表示「内容可以清空」；
# - 本集合内的目录**永远不允许被整体删除**（即使规则写 delete_dir），
#   引擎只需放行 CLEAR（见 engine._guard_path / is_clear_root）。
ALLOWED_CLEAR_UNDER_PROTECTED: set[str] = {
    r"%WINDIR%\System32\LogFiles",
    r"%WINDIR%\System32\winevt\Logs",
}


def _clear_root_sets() -> tuple[set[str], set[str]]:
    """返回 (常规白名单, 受保护前缀下的白名单)。"""
    return ALLOWED_CLEAR_ROOTS, ALLOWED_CLEAR_UNDER_PROTECTED


def _expand_vars_cross_platform(s: str) -> str:
    """展开环境变量（``%VAR%`` / ``$VAR`` / ``~``），Windows 与 POSIX 一致。

    POSIX 上的 ``os.path.expandvars`` 不识别 Windows 风格的 ``%VAR%``，
    而内置规则大量使用 ``%WINDIR%`` / ``%APPDATA%`` 等占位符；不展开会导致
    Linux / macOS 上白名单、保护路径全部失配（v0.9.5 修复）。
    """
    out = os.path.expandvars(os.path.expanduser(s))
    if os.name == "nt":
        return out
    if "%" in out:
        out = re.sub(
            r"%([^%]+)%",
            lambda m: os.environ.get(m.group(1), m.group(0)),
            out,
        )
    return out


def _resolve_root(root: str) -> str | None:
    """把白名单根路径解析为规范化绝对路径（展开环境变量 / ~）。

    v0.9.5：POSIX 上把反斜杠统一成 ``os.sep`` 再归一化——否则 ``%WINDIR%``
    展开后得到的 ``C:\\Windows`` 在 Linux 上会被当成单个目录名，
    与真实路径（``/…/Windows/Temp``）永远匹配不上。
    """
    try:
        expanded = _expand_vars_cross_platform(root)
        if os.sep == "/":
            expanded = expanded.replace("\\", "/")
        expanded = os.path.abspath(expanded)
    except (OSError, ValueError):
        return None
    return os.path.normcase(expanded)


def is_within_clear_root(path) -> bool:
    """路径是否位于某个允许清空的白名单目录（含其自身）。

    同时识别两类白名单：``ALLOWED_CLEAR_ROOTS``（常规可清空缓存目录）与
    ``ALLOWED_CLEAR_UNDER_PROTECTED``（受保护前缀之下、只允许清空内容的
    诊断日志目录，如 System32\\LogFiles）。白名单根路径支持 Windows
    环境变量（如 ``%WINDIR%``），每次调用时动态展开，因此系统盘不是 ``C:``
    也能正确匹配；也兼容直接写入的绝对路径条目（旧式配置 / 测试注入）。
    """
    s = _resolve_root(str(path))
    if s is None:
        return False
    normal, under_protected = _clear_root_sets()
    for root in normal | under_protected:
        r = _resolve_root(root)
        if r is None:
            continue
        if s == r or s.startswith(r + os.sep):
            return True
    return False


def is_clear_under_protected(path) -> bool:
    """路径是否位于「受保护前缀之下、只允许清空」的白名单内（含其自身）。

    引擎用它区分：命中本函数 → 只允许 CLEAR（清空内容），
    DELETE（删除目录本身或其子项）应被拒绝。
    """
    s = _resolve_root(str(path))
    if s is None:
        return False
    for root in ALLOWED_CLEAR_UNDER_PROTECTED:
        r = _resolve_root(root)
        if r is None:
            continue
        if s == r or s.startswith(r + os.sep):
            return True
    return False


def is_clear_root(path) -> bool:
    """路径是否**恰好等于**某个允许清空的白名单根目录本身。

    用于引擎守卫区分「删除白名单根目录本身」（禁止）与「清空其内容 /
    删除其下的子项」（允许）。两类白名单的根目录都算，因此
    ``System32\\LogFiles`` 本身永远不会被整体删除。
    """
    s = _resolve_root(str(path))
    if s is None:
        return False
    normal, under_protected = _clear_root_sets()
    for root in normal | under_protected:
        r = _resolve_root(root)
        if r is None:
            continue
        if s == r:
            return True
    return False


# ===========================================================================
# 分类元信息（用于展示和标签）
# ===========================================================================
CATEGORY_META: dict[str, dict[str, Any]] = {
    "system_temp": {
        "label": "系统临时文件",
        "description": "用户 Temp、缩略图/图标缓存、窗口缓存、错误报告；最近文档已归 usage_traces",
        "risk": "safe",
    },
    "gpu_caches": {
        "label": "GPU 着色器缓存",
        "description": "NVIDIA / AMD / Intel / DirectX 着色器缓存，可安全清理并自动重建",
        "risk": "safe",
    },
    "nvidia_app_cache": {
        "label": "NVIDIA 应用缓存",
        "description": "NVIDIA App / Overlay 的 CEF 界面缓存与组件缓存（可重建）",
        "risk": "safe",
    },
    "web_cache": {
        "label": "浏览器/网页缓存",
        "description": "Edge、Chrome、Firefox、Brave、Vivaldi、Opera、QQ 浏览器、搜狗浏览器、Steam 网页缓存、INetCache",
        "risk": "safe",
    },
    "wechat_cache": {
        "label": "微信运行缓存",
        "description": "微信 4.x 网络缓存/日志/升级包与插件模块（数据目录中的聊天记录绝不触碰）",
        "risk": "safe",
    },
    "office_caches": {
        "label": "办公软件缓存",
        "description": "Office 文档同步缓存、智能查找缓存、WPS 缓存（可重建）",
        "risk": "safe",
    },
    "media_caches": {
        "label": "多媒体设计软件缓存",
        "description": "Adobe Premiere Pro / After Effects 媒体缓存（可重建）",
        "risk": "safe",
    },
    "comm_caches": {
        "label": "通信工具缓存",
        "description": "Zoom / Discord / Telegram / Slack / Teams / 飞书等通信应用临时缓存",
        "risk": "safe",
    },
    "virtualization_caches": {
        "label": "虚拟机/容器缓存",
        "description": "VMware / Docker Desktop / VirtualBox / WSL 的日志与构建缓存；不碰 VM 磁盘、镜像/卷、WSL vhdx",
        "risk": "moderate",
    },
    "remote_desktop_caches": {
        "label": "远程控制日志",
        "description": "ToDesk / 向日葵 / AnyDesk / TeamViewer 的日志与 trace；不碰配置、设备 ID、凭据",
        "risk": "moderate",
    },
    "app_caches_extra": {
        "label": "应用/游戏缓存补充",
        "description": "Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、游戏启动器日志、测试版浏览器缓存；仅显式选择",
        "risk": "moderate",
    },
    "collab_app_caches": {
        "label": "协作/商店应用缓存",
        "description": "Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 缓存；只清可重建缓存，不碰聊天记录、登录态、云文件",
        "risk": "moderate",
    },
    "ai_app_caches": {
        "label": "AI 桌面应用缓存",
        "description": "豆包桌面版的 Chromium/Gecko 网页缓存、SDK 日志、Service Worker 脚本缓存、修复下载缓存与任务沙箱 npm/Python/下载缓存；DSH 桌面版的 Chromium 缓存/日志与更新包缓存。只清可重建叶目录，不碰豆包 User Data 整体/任务环境、DSH 会话/凭据或 MCP 运行状态",
        "risk": "moderate",
    },
    "game_caches": {
        "label": "游戏平台缓存",
        "description": "Steam / Epic / Battle.net / GOG / Riot / 完美世界竞技平台缓存",
        "risk": "moderate",
    },
    "game_runtime_cache": {
        "label": "游戏运行时缓存",
        "description": "无畏契约、三角洲行动、Unreal Engine、CS:GO 缓存与日志",
        "risk": "moderate",
    },
    "live_stream_cache": {
        "label": "直播伴侣/电竞平台缓存",
        "description": "抖音直播伴侣、完美世界竞技平台网页分区缓存与运行日志",
        "risk": "moderate",
    },
    "dev_caches": {
        "label": "开发工具缓存",
        "description": "pnpm/npm/node-gyp/pip/uv/yarn/Go/cargo/NuGet/Gradle 缓存与散落工具缓存；不随 --all 选中",
        "risk": "moderate",
    },
    "downloads": {
        "label": "下载/旧文件",
        "description": "Downloads 中 100MB+ 且 180 天未修改的大/旧文件（高风险，需确认）",
        "risk": "risky",
    },
    "downloads_temp": {
        "label": "未完成下载/下载残片",
        "description": "Downloads 根目录的 .crdownload/.part 等 30 天未修改残片",
        "risk": "moderate",
    },
    "downloads_installers": {
        "label": "下载的安装包/镜像/压缩包",
        "description": "Downloads 根目录 90/180 天未修改的 exe/msi/iso/zip 等；不随 --all 选中",
        "risk": "moderate",
    },
    "downloads_extracted": {
        "label": "已解压的下载压缩包",
        "description": "压缩包旁存在同名解压目录时才清理；不随 --all 选中",
        "risk": "moderate",
    },
    "recycle_bin": {
        "label": "回收站",
        "description": "清空回收站（不可恢复）",
        "risk": "moderate",
    },
    "system_admin": {
        "label": "系统深度清理(需管理员)",
        "description": "Windows 更新缓存、系统 Temp、chkdsk 残留、更新日志、预读取、崩溃转储、$WinREAgent、设备元数据缓存；事件日志已移至 forensic_logs",
        "risk": "moderate",
    },
    "forensic_logs": {
        "label": "Windows 事件日志(高风险)",
        "description": "Windows 事件日志 .evtx（归档/30 天以上/超大日志）；删除会破坏审计与排障证据，单独隔离、默认不选",
        "risk": "risky",
    },
    "system_wer": {
        "label": "Windows 错误报告归档(需管理员)",
        "description": "ProgramData 下的 WER 报告归档/队列/临时文件",
        "risk": "moderate",
    },
    "system_logs": {
        "label": "系统日志与诊断残留",
        "description": "DISM/CBS/waasmedic 日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新状态",
        "risk": "moderate",
    },
    "broken_shortcuts": {
        "label": "失效快捷方式",
        "description": "开始菜单/桌面/快速启动栏中目标已被卸载或删除的死链（离线盘、移动盘、网络共享与系统命名空间不动）",
        "risk": "risky",
    },
    "usage_traces": {
        "label": "使用痕迹",
        "description": "最近打开的文档、跳转列表缓存、PowerShell 命令历史；不删用户文件，清空后系统自动重建；不随 --all 选中",
        "risk": "moderate",
    },
    "windows_old": {
        "label": "旧版 Windows 残留",
        "description": "C:\\Windows.old（功能更新残留，占用巨大，删除不可恢复）",
        "risk": "risky",
    },
    "dev_purge": {
        "label": "项目构建产物(高风险)",
        "description": "散落的 node_modules / dist / build / target 等，删除需重建",
        "risk": "risky",
    },
    "browser_privacy": {
        "label": "浏览器隐私数据(高风险)",
        "description": "Cookie 与浏览历史（会退出登录，仅显式开启时清理）",
        "risk": "risky",
    },
    "browser_data": {
        "label": "浏览器站点数据(高风险)",
        "description": "DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据（会退出登录）",
        "risk": "risky",
    },
    "database_compact": {
        "label": "浏览器数据库压缩",
        "description": "对 History/Web Data/Login Data/Cookies/places.sqlite 执行 VACUUM 释放碎片（不删除数据）",
        "risk": "moderate",
    },
    "webview2_caches": {
        "label": "WebView2 嵌入式浏览器缓存",
        "description": "UWP/系统应用内嵌 WebView2 的图形/着色器/组件缓存（可重建）",
        "risk": "moderate",
    },
    "hidden_installer_backups": {
        "label": "隐蔽的安装包/升级残留",
        "description": "$Windows.~BT/~WS、MSI Package Cache、WinSxS 临时目录（需管理员）",
        "risk": "moderate",
    },
    "recycle_and_diagnostics": {
        "label": "回收站与诊断日志(ETL)",
        "description": "各分区回收站、ETL 诊断跟踪日志、WinSAT 性能评估缓存",
        "risk": "moderate",
    },
    "cloud_app_hidden": {
        "label": "云盘与商店应用缓存",
        "description": "OneDrive 本地缓存、Windows Store 应用状态、UWP AC/Temp/INetCache；FileCoAuth 已移至 cloud_reauth",
        "risk": "safe",
    },
    "cloud_reauth": {
        "label": "OneDrive 重新授权缓存",
        "description": "OneDrive FileCoAuth 授权缓存；清空后需重新登录，不属于无感缓存",
        "risk": "moderate",
    },
    "java_rdp_legacy": {
        "label": "Java/远程桌面/字体缓存",
        "description": "Java 部署缓存、远程桌面位图缓存、系统字体缓存（可重建）",
        "risk": "safe",
    },
    "rdp_legacy_cache": {
        "label": "远程桌面旧版缓存(用户文档)",
        "description": "「文档\\Remote Desktop\\Cache」中的剪贴板/位图缓存：可重建，"
                       "但位于用户文档目录内，故与 safe 分类分开、需显式选择",
        "risk": "moderate",
    },
    "crash_telemetry": {
        "label": "崩溃上报与遥测数据",
        "description": "WER 错误报告归档/队列、微软遥测服务存储",
        "risk": "safe",
    },
    "extreme_stealth": {
        "label": "变态级隐蔽缓存(系统账户)",
        "description": "CBS 历史日志、下载残留、音视频客户端缓存；事件日志已移至 forensic_logs",
        "risk": "moderate",
    },
}


# ===========================================================================
# 内置规则加载（rules.json 单一数据源）
# ===========================================================================
def _load_builtin_rules() -> list[dict[str, Any]]:
    """从随包附带的 rules.json 加载内置清理规则（单一数据源）。

    文件缺失或损坏时抛出 RuntimeError，让问题尽早暴露（而非静默降级为
    「无可清理项」，造成"清理工具清不出东西"的假象）。
    """
    path = Path(__file__).with_name("rules.json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"无法加载内置规则文件 {path}: {exc}") from exc
    cats = data.get("categories")
    if not isinstance(cats, list):
        raise RuntimeError(f"内置规则文件 {path} 格式错误：缺少 categories 列表")
    return [c for c in cats if isinstance(c, dict) and c.get("key")]


def load_rule_sources() -> dict[str, dict[str, Any]]:
    """读取 rules.json 顶层的 ``sources`` 证据目录（v0.9.21）。"""
    path = Path(__file__).with_name("rules.json")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    raw = data.get("sources")
    return raw if isinstance(raw, dict) else {}


def _filter_targets(spec: dict[str, Any], deep: bool) -> dict[str, Any]:
    """按 deep 模式过滤目标：非 deep 模式下剔除 ``deep_only`` 规则。"""
    if deep:
        return spec
    raw_targets = spec.get("targets", [])
    # 保留非对象项/错误的 targets 容器，让 validate_rules 报错；不能在这里
    # 静默过滤，否则配置错误会像规则不存在一样消失。
    if not isinstance(raw_targets, list):
        return spec
    targets = [
        t
        for t in raw_targets
        if not isinstance(t, dict) or not t.get("deep_only")
    ]
    spec = dict(spec)
    spec["targets"] = targets
    return spec


def _builtin_specs(deep: bool = False) -> list[dict[str, Any]]:
    """返回内置分类规格（不含回收站，回收站由 CLI 特殊处理）。

    ``deep=True`` 时额外包含 ``deep_only`` 深度清理规则（更彻底、更慢）。
    """
    cats = _load_builtin_rules()
    out: list[dict[str, Any]] = []
    for cat in cats:
        filtered = _filter_targets(cat, deep)
        # 非 deep 模式下，纯 deep_only 分类（无普通目标）直接跳过
        if not deep and cat.get("deep_only") and not filtered["targets"]:
            continue
        out.append(filtered)
    return out


# ===========================================================================
# 读取自定义规则（用户通过 config.json 添加）
# ===========================================================================
def _load_custom_rules() -> list[dict[str, Any]]:
    from .config import load_config  # 延迟导入，避免循环依赖

    cfg = load_config()
    raw = cfg.get("custom_rules") or []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            raw = []
    return raw if isinstance(raw, list) else []


def get_all_category_specs(
    merge_custom: bool = True, deep: bool = False
) -> list[dict[str, Any]]:
    """返回内置分类规格，可选合并配置文件中的自定义规则。

    ``deep=True`` 时包含 deep_only 深度清理规则。
    """
    specs = _builtin_specs(deep=deep)
    if merge_custom:
        for custom in _load_custom_rules():
            if not isinstance(custom, dict) or not custom.get("key"):
                continue
            custom = _filter_targets(custom, deep)
            # v0.9.29：自定义分类缺省 risk 一律 moderate 且 opt-in（all_excluded），
            # 不再默认 safe——裸写的自定义规则此前会被 --all 和 p 推荐静默选中。
            # 显式声明 risk / all_excluded 的尊重原值。
            custom.setdefault("label", custom.get("key", "自定义分类"))
            custom.setdefault("risk", "moderate")
            custom.setdefault("all_excluded", True)
            # v0.9.29：合并前强制校验。非法规则**打标记但不剔除**：
            # - 扫描器跳过 _invalid 分类/目标（运行时安全，不会静默误删）；
            # - --validate-rules 仍能看到并报告错误（v0.9.18 契约）；
            # - stderr 告警一次，让用户知道规则没生效。
            errs = list(validate_rules([custom]))
            if errs:
                _warn_custom_rejected(str(custom.get("key")), errs)
            existing = next((s for s in specs if s.get("key") == custom["key"]), None)
            if existing:
                extra = custom.get("targets", [])
                if not isinstance(extra, list):
                    # 非列表 targets 无法安全合并；保持内置分类不受污染。
                    continue
                if errs:
                    # 不污染内置分类：非法目标逐条打标，扫描器跳过
                    for t in extra:
                        if isinstance(t, dict):
                            t["_invalid"] = True
                existing.setdefault("targets", []).extend(
                    t for t in extra if isinstance(t, dict)
                )
            else:
                if errs:
                    custom["_invalid"] = True
                specs.append(custom)
    return specs


#: 已告警过的非法自定义规则 key（避免菜单热重载每轮刷屏）
_CUSTOM_WARNED: set[str] = set()


def _warn_custom_rejected(key: str, errs: list[str]) -> None:
    """非法自定义规则被剔除时向 stderr 告警一次（尽力而为，绝不抛出）。"""
    if key in _CUSTOM_WARNED:
        return
    _CUSTOM_WARNED.add(key)
    try:
        sys.stderr.write(
            f"[pc-cleaner] 自定义规则 [{key}] 未通过校验，已忽略："
            + "；".join(errs[:3])
            + "\n"
        )
    except Exception:  # noqa: BLE001 告警失败不影响规则加载
        pass


def get_enabled_category_specs(
    cfg: dict[str, Any] | None = None, deep: bool = False
) -> list[dict[str, Any]]:
    """返回启用的分类规格（内置 + 自定义），并按配置 ``enabled_categories`` 过滤。

    ``cfg`` 为 None 时重新读取配置文件；交互菜单每轮调用本函数即可实现
    rules.json / 配置的热重载（编辑后无需重启程序，下一次扫描即生效）。
    """
    if cfg is None:
        from .config import load_config  # 延迟导入，避免循环依赖

        cfg = load_config()
    specs = get_all_category_specs(merge_custom=True, deep=deep)
    enabled = [k.lower() for k in (cfg.get("enabled_categories") or []) if k]
    if enabled:
        specs = [s for s in specs if s["key"].lower() in enabled]
    return specs


#: 面向交互界面的分组（v0.9.24，对应火绒式 5 大类 + 开发/下载/高级）
GROUP_LABELS: dict[str, str] = {
    "system": "系统",
    "apps": "软件",
    "dev": "开发",
    "downloads": "下载",
    "traces": "痕迹",
    "shortcuts": "快捷方式",
    "advanced": "高级",
}

CATEGORY_GROUPS: dict[str, str] = {
    "system_temp": "system",
    "gpu_caches": "system",
    "nvidia_app_cache": "system",
    "system_admin": "system",
    "forensic_logs": "system",
    "system_wer": "system",
    "system_logs": "system",
    "windows_old": "system",
    "recycle_and_diagnostics": "system",
    "crash_telemetry": "system",
    "hidden_installer_backups": "system",
    "web_cache": "apps",
    "wechat_cache": "apps",
    "office_caches": "apps",
    "media_caches": "apps",
    "comm_caches": "apps",
    "game_caches": "apps",
    "game_runtime_cache": "apps",
    "live_stream_cache": "apps",
    "browser_privacy": "apps",
    "browser_data": "apps",
    "database_compact": "apps",
    "webview2_caches": "apps",
    "cloud_app_hidden": "apps",
    "cloud_reauth": "apps",
    "java_rdp_legacy": "apps",
    "rdp_legacy_cache": "apps",
    "virtualization_caches": "apps",
    "remote_desktop_caches": "apps",
    "app_caches_extra": "apps",
    "collab_app_caches": "apps",
    "ai_app_caches": "apps",
    "dev_caches": "dev",
    "dev_purge": "dev",
    "downloads": "downloads",
    "downloads_temp": "downloads",
    "downloads_installers": "downloads",
    "downloads_extracted": "downloads",
    "usage_traces": "traces",
    "broken_shortcuts": "shortcuts",
    "extreme_stealth": "advanced",
}


def category_group(key: str) -> str:
    """返回分类所属的界面分组；未知分类回退到 apps。"""
    return CATEGORY_GROUPS.get(str(key), "apps")


def category_label(key: str) -> str:
    """返回分类的中文名。"""
    meta = CATEGORY_META.get(key)
    if meta:
        return meta["label"]
    return key


def spec_risk(spec: dict[str, Any]) -> str:
    """返回分类规格的风险等级（safe / moderate / risky）。"""
    return str(spec.get("risk") or "safe")


def is_risky_spec(spec: dict[str, Any]) -> bool:
    return spec_risk(spec) == "risky"


def spec_requires_admin(spec: dict[str, Any]) -> bool:
    return bool(spec.get("require_admin", False))


def get_protected_patterns(include_user: bool = True) -> list[str]:
    """返回保护路径列表（内置 + 用户配置）。"""
    patterns = list(DEFAULT_PROTECTED_PATTERNS)
    if include_user:
        from .config import load_config

        user = (load_config().get("protected_paths") or []) or []
        patterns.extend(str(p) for p in user)
    return patterns


# ===========================================================================
# 规则校验（--validate-rules）
# ===========================================================================
# 合法的风险等级
VALID_RISKS: set[str] = {"safe", "moderate", "risky"}
# 合法的 target 类型
VALID_TARGET_TYPES: set[str] = {
    "clear_dir",
    "delete_dir",
    "glob_dirs",
    "glob_files",
    "files_by_rule",
    "find_dirs",
    "compact_db",     # 对 SQLite 数据库执行 VACUUM 压缩（不删除，BleachBit「整理优化数据库」）
    "empty_dirs",     # 删除 base 下的空目录（递归，可配置 min_age_days）
    "zero_byte_files",  # 删除 base 下的 0 字节残留文件
    "broken_shortcuts",  # 清理目标已不存在的 .lnk 死链（v0.9.9，纯 Python 解析）
}
# 合法的目录/文件动作
VALID_ACTIONS: set[str] = {"clear", "delete"}


def _pattern_escapes_base(pattern: str) -> bool:
    """glob 模式是否为绝对路径或含有 ``..`` 路径组件。"""
    normalized = pattern.replace("\\", "/")
    win = PureWindowsPath(pattern)
    if normalized.startswith("/") or win.is_absolute() or bool(win.drive):
        return True
    return any(part == ".." for part in normalized.split("/"))

# 用户数据目录标记（用于警告「safe 分类却清理用户数据」）
USER_DATA_MARKERS: set[str] = {
    "documents",
    "desktop",
    "onedrive",
    "wechat files",
    "downloads",
}

# v0.9.19：不允许把整个用户目录作为清理目标。
# 自定义规则里的 ``%USERPROFILE%`` / ``~`` 会展开到文档、桌面、AppData 和
# NTUSER.DAT 所在目录；即使引擎有注册表配置单元黑名单，也不该让这种“整目录”
# 规则通过校验。
_USER_PROFILE_ROOT_PATTERNS = {"%userprofile%", "~", "$home"}


def _is_whole_user_profile(raw: str) -> bool:
    """判断路径是否恰好是整个用户目录（而不是其下的某个缓存目录）。"""
    value = raw.strip().strip("\\/").lower()
    if value in _USER_PROFILE_ROOT_PATTERNS:
        return True
    try:
        expanded = _expand_vars_cross_platform(raw)
        norm = os.path.normcase(os.path.abspath(expanded))
        home = os.path.normcase(os.path.abspath(os.path.expanduser("~")))
    except (OSError, ValueError):
        return False
    return norm == home
# 位于这些组件之下的路径视为「应用缓存」而非用户数据（避免误报）
_APP_DATA_MARKERS = {"appdata", "programdata", "application data"}


class ValidationReport(list):
    """``validate_rules()`` 的返回值：list[str]（错误）+ ``.warnings``（提示）。

    继承 ``list`` 是为了与既有调用方兼容（``if errors: ...`` / ``len(errors)``
    / ``== []`` 行为不变），同时把「只提示、不拦截」的警告放在 ``.warnings``。
    """

    def __init__(self, errors=(), warnings=()) -> None:
        super().__init__(errors)
        self.warnings: list[str] = list(warnings)

    @property
    def ok(self) -> bool:
        """没有错误时为 True（警告不影响）。"""
        return not self


def _expand_for_validation(raw: Any) -> str | None:
    """把规则里的路径字符串展开为规范化绝对路径（仅用于校验，不解析链接）。"""
    try:
        s = os.path.abspath(os.path.expandvars(os.path.expanduser(str(raw))))
    except (OSError, ValueError, TypeError):
        return None
    return os.path.normcase(s)


def _has_clear_root_under(base_norm: str) -> bool:
    """base 之下是否还存在「允许清空」的白名单根（部分覆盖也算有效规则）。"""
    normal, under_protected = _clear_root_sets()
    for root in normal | under_protected:
        r = _resolve_root(root)
        if r and r.startswith(base_norm + os.sep):
            return True
    return False


def _target_locations(t: dict[str, Any]) -> list[str]:
    """取出 target 里可以静态展开的路径（path/paths / base/bases）。"""
    out: list[str] = []
    for key in ("path", "base"):
        if isinstance(t.get(key), str):
            out.append(t[key])
    for key in ("paths", "bases"):
        vals = t.get(key)
        if isinstance(vals, (list, tuple)):
            out.extend(b for b in vals if isinstance(b, str))
    return out


def _warn_protected_targets(specs, warnings: list[str]) -> None:
    """警告「规则展开后命中保护模式」——这类规则永远扫描不到目标（静默空转）。"""
    try:
        from .scanner import make_protect_check  # 延迟导入，避免循环依赖
    except Exception:  # noqa: BLE001 校验不应因扫描器导入失败而中断
        return
    try:
        is_protected = make_protect_check()
    except Exception:  # noqa: BLE001
        return

    for cat in specs:
        if not isinstance(cat, dict):
            continue
        key = cat.get("key") or "?"
        for j, t in enumerate(cat.get("targets", []) or [], start=1):
            if not isinstance(t, dict):
                continue
            ttype = t.get("type")
            loc = f"[{key}] targets[{j}]"
            for raw in _target_locations(t):
                if raw == "<CWD>":
                    continue
                norm = _expand_for_validation(raw)
                if not norm:
                    continue
                if not is_protected(norm):
                    continue
                # base 型规则：只要 base 之下还有白名单清空根，就不算完全空转
                if ttype in ("glob_dirs", "glob_files", "files_by_rule", "compact_db",
                             "empty_dirs", "zero_byte_files", "find_dirs",
                             "broken_shortcuts"):
                    if _has_clear_root_under(norm):
                        continue
                warnings.append(
                    f"{loc} 目标落在受保护路径，规则将永远扫描不到任何内容（空转）: {raw}"
                )
                break


def _has_glob_magic(pattern: str) -> bool:
    """pattern 是否含 glob 通配符。"""
    return any(c in pattern for c in "*?[")


def _literal_prefix(pattern: str) -> str:
    """取 pattern 中第一个通配符之前的字面前缀（按路径分隔符修剪到目录级）。

    例：``*/Cache`` → ``""``；``Default/Cache`` → ``Default/Cache``；
    ``net_*`` → ``""``；``Logs/old/*.log`` → ``Logs/old``。
    """
    cut = len(pattern)
    for i, c in enumerate(pattern):
        if c in "*?[":
            cut = i
            break
    head = pattern[:cut]
    # 修剪到最后一个完整目录段
    sep = "/" if "/" in head else os.sep
    if sep in head:
        head = head.rsplit(sep, 1)[0]
    elif head and cut != len(pattern):
        head = ""
    return head.strip("/\\")


def _glob_rule_has_content(
    norm_base: str,
    pattern: str,
    *,
    want_dir: bool,
    match_dir_pred=None,
    depth_limit: int = 6,
) -> bool:
    """``glob`` 类规则在本机是否**真的能匹配到东西**（v0.9.10）。

    为什么不用 ``glob.glob(os.path.join(base, pattern))``：``glob`` 的 ``*``
    **不匹配目录**，因此"base 下有一堆子目录"的规则会被判成"无匹配内容"，
    制造大量假阳性（本机实测 ``%LOCALAPPDATA%/Microsoft/Edge/User Data`` 明明
    有 ``Default/Cache``，却被列进"目录存在但匹配不到内容"）。

    这里按扫描器同一套语义判定（``scanner._pattern_matches_dir``）：
    先看 base 自身是否匹配（glob 不产出起点目录），再逐层下探到 ``depth_limit``，
    只要出现一个匹配项就返回 True。只做浅探测，不做体积统计。
    """
    if match_dir_pred is None:
        return False
    try:
        root = Path(norm_base)
        if not root.is_dir():
            return False
        # 1) base 自身匹配（scanner 已补上这一条）
        if match_dir_pred(root, root, pattern):
            return True
        # 2) 逐层下探
        for dirpath, dirnames, filenames in os.walk(norm_base):
            rel = Path(dirpath).relative_to(root)
            for name in dirnames:
                if match_dir_pred(root, Path(dirpath) / name, pattern):
                    return True
            if not want_dir:
                for name in filenames:
                    if match_dir_pred(root, Path(dirpath) / name, pattern):
                        return True
            # 先判定完本层再决定是否继续下探：此前在循环开头就清空 dirnames，
            # 结果"刚好位于深度上限那一层"的匹配项永远不会被检查（假阳性）。
            if len(rel.parts) >= depth_limit:
                dirnames[:] = []
    except (OSError, ValueError):
        return False
    return False


def _warn_dead_targets(specs, warnings: list[str]) -> None:
    """本机存活性审计（v0.9.8）：警告「在本机永远匹配不到任何东西」的规则。

    为什么需要：原有的校验只看**格式**（有没有 path/pattern/max_depth）和
    **是否落在受保护路径**，从不检查路径在本机是否真的存在。于是「软件升级后
    改了目录名」这类规则会**静默空转**——不报错、不警告、扫描结果永远是 0 项，
    用户只会以为"这项本来就没什么可清的"。

    典型实例（本机实测）：
      * 微信 4.x 的 `radium/web` → 新版实际叫 `radium/cache`；
        100+ MB 的小程序缓存因此完全扫不到。
      * 字体缓存规则 glob `FontCache*.dat`，而实际 `FontCache` 是个**目录**。

    本函数只做**浅探测**（exists / 单层 glob），不做递归体积计算，因此开销很小；
    探测不到时只发**警告**，不影响退出码——因为规则本就是给多台机器共用的，
    "本机没装这个软件"是完全正常的情况。

    v0.9.10 修正：判定"这条规则是否死"必须看**所有候选路径**
    （``paths`` / ``bases`` 是 v0.9.8 为"同一软件不同版本目录布局"引入的），
    只要**任意一个**候选在本机有内容，规则就是有效的。此前只看
    ``raws[0]``，于是"候选 A 不存在、候选 B 存在且有内容"的规则会被误报成失效规则，
    还会连累本机存活性审计的可信度。
    """
    # v0.9.10：与 scanner 的 glob 语义保持一致（glob 不产出起点目录，
    # base 自身匹配 pattern 时同样算"有内容"）
    try:
        from .scanner import _pattern_matches_dir
    except Exception:  # noqa: BLE001 校验不应因扫描器导入失败而中断
        def _pattern_matches_dir(*_args, **_kwargs) -> bool:  # type: ignore[misc]
            return False
    dead: list[tuple[str, str, str, bool, Any | None]] = []
    for cat in specs:
        if not isinstance(cat, dict):
            continue
        key = cat.get("key") or "?"
        for j, t in enumerate(cat.get("targets", []) or [], start=1):
            if not isinstance(t, dict):
                continue
            ttype = t.get("type")
            loc = f"[{key}] targets[{j}]"
            # 取候选路径；<CWD> 依赖运行目录，跳过以免误报
            raws = [r for r in _target_locations(t) if r != "<CWD>"]
            if not raws:
                continue
            # 逐个候选独立判定；任一候选"有内容"即视为规则有效
            bases_ok = False
            alive = False
            for raw in raws:
                norm = _expand_for_validation(raw)
                if not norm:
                    # 无法展开（如含未知变量）→ 视为"无法判断"，不报死规则
                    alive = True
                    break
                p = Path(norm)
                try:
                    if ttype in ("clear_dir", "delete_dir"):
                        if p.is_dir():
                            bases_ok = True
                            alive = True
                            break
                    elif ttype in ("glob_dirs", "glob_files", "compact_db",
                                   "broken_shortcuts"):
                        # broken_shortcuts 的 pattern 可省略（默认 *.lnk）
                        pattern = t.get("pattern") or (
                            "*.lnk" if ttype == "broken_shortcuts" else ""
                        )
                        if not pattern:
                            alive = True
                            break
                        if p.is_dir():
                            bases_ok = True
                        # 关键：pattern 自身可能带通配（如 `*/Cache`、`Cache_Data`），
                        # 必须按**扫描器同一套语义**判断，否则会把
                        # 「base 存在、只是那一层是目录」误报成死规则
                        # （glob.glob 的 `*` 不匹配目录，是本机审计噪声的主要来源）。
                        try:
                            want_dir = ttype in ("glob_dirs", "compact_db",
                                                 "broken_shortcuts")
                            if _glob_rule_has_content(
                                norm, pattern,
                                want_dir=want_dir,
                                match_dir_pred=_pattern_matches_dir,
                            ):
                                alive = True
                                break
                        except Exception:  # noqa: BLE001 非法 pattern 不作为死规则依据
                            alive = True
                            break
                        # 再退一步：pattern 的通配段可能位于中间（如 `*/Cache`），
                        # 取 pattern 中第一个通配符之前的字面前缀拼到 base 上判断；
                        # 前缀目录存在即认为布局仍有效（只是当前没内容），
                        # 不算"路径过时"。
                        lit = _literal_prefix(pattern)
                        if lit:
                            cand = os.path.join(norm, lit)
                            if os.path.isdir(cand) or os.path.exists(cand):
                                alive = True
                                break
                        # 纯字面 pattern（无通配）且 base 存在但该项不存在 →
                        # 落到这里，继续看下一个候选
                    elif ttype in ("empty_dirs", "zero_byte_files", "files_by_rule",
                                   "broken_shortcuts"):
                        if p.is_dir():
                            bases_ok = True
                            alive = True
                            break
                    elif ttype == "find_dirs":
                        # find_dirs 的 bases 是"从哪里开始找"，目录存在即视为可用
                        if p.is_dir():
                            bases_ok = True
                            alive = True
                            break
                    else:
                        alive = True
                        break
                except OSError:
                    alive = True
                    break
            if not alive:
                # 按"base 是否存在"分类：base 缺失=软件没装（最不可疑）；
                # base 在但 pattern 匹配不到=目录布局变了（最可疑，优先展示）。
                # v0.9.10：展示与分组都以**第一个存在的候选**为准，避免把
                # "候选 A 不存在"误当成整条规则的判定依据。
                norm_first = ""
                for raw in raws:
                    cand_norm = _expand_for_validation(raw) or raw
                    try:
                        if Path(cand_norm).is_dir():
                            norm_first = cand_norm
                            break
                    except OSError:
                        continue
                if not norm_first:
                    norm_first = _expand_for_validation(raws[0]) or raws[0]
                base_ok = bool(bases_ok) or Path(norm_first).is_dir()
                pat = t.get("pattern")
                dead.append((loc, raws[0], norm_first, base_ok, pat))

    if not dead:
        return
    # 按 (base, pattern) 归并同名失效规则，再按 base 是否存在分组
    grouped: dict[tuple[str, str | None, bool], list[tuple[str, str]]] = {}
    for loc, raw, norm, base_ok, pat in dead:
        grouped.setdefault((norm, pat, base_ok), []).append((loc, raw))

    base_missing = sum(1 for (_n, _p, ok) in grouped if not ok)
    base_present = len(grouped) - base_missing
    warnings.append(
        f"本机存活性审计：{len(dead)} 条规则在本机匹配不到任何内容，"
        f"涉及 {len(grouped)} 个位置（其中 {base_present} 个位置的目录**存在**但"
        f"匹配不到内容 → 最可能是规则路径已随软件版本过时；"
        f"{base_missing} 个位置的目录本就不存在 → 通常是没装该软件）。"
    )
    # 优先展示"目录存在但匹配不到"的（真正可疑：多半是路径随版本过时），
    # 再按同名失效规则数降序；"目录不存在"（没装该软件）排在后面。
    # v0.9.10：分组键加入 pattern —— 同一个 base 往往被多条规则共用
    # （如 Edge User Data 下有 8 条规则），此前不区分 pattern，只有 1 条失效
    # 也会显示成"共 8 条规则"，把告警的指向性稀释掉。
    ordered = sorted(
        grouped.items(), key=lambda kv: (not kv[0][2], -len(kv[1]))
    )
    for (_norm, pat, base_ok), items in ordered[:10]:
        loc, raw = items[0]
        pat_txt = f"  pattern={pat!r}" if pat else ""
        dup = f"（另有 {len(items) - 1} 条重复规则）" if len(items) > 1 else ""
        tag = "目录存在但无匹配内容" if base_ok else "目录不存在"
        warnings.append(f"    · [{tag}] {raw}{pat_txt}  ← {loc}{dup}")
    if len(ordered) > 10:
        remaining_suspect = sum(1 for ((_n, _p, ok), _items) in ordered[10:] if ok)
        warnings.append(
            f"    · ...（其余 {len(ordered) - 10} 个位置，其中 {remaining_suspect} 个"
            f"目录存在但无匹配内容）"
        )


def _warn_redundant_targets(specs, warnings: list[str]) -> None:
    """警告「同分类内被父目录目标覆盖」的冗余规则（只统计可静态展开的目录目标）。"""
    for cat in specs:
        if not isinstance(cat, dict):
            continue
        key = cat.get("key") or "?"
        dirs: list[tuple[str, str, int]] = []
        for j, t in enumerate(cat.get("targets", []) or [], start=1):
            if not isinstance(t, dict):
                continue
            if t.get("type") not in ("clear_dir", "delete_dir"):
                continue
            raw = t.get("path")
            norm = _expand_for_validation(raw) if isinstance(raw, str) else None
            if norm:
                dirs.append((norm, str(raw), j))
        for norm, raw, j in dirs:
            for parent, praw, _pj in dirs:
                if parent != norm and norm.startswith(parent + os.sep):
                    warnings.append(
                        f"[{key}] targets[{j}] {raw} 已被同分类父目录目标 {praw} 覆盖"
                        "（体积会被去重，规则冗余）"
                    )
                    break


def _warn_user_data_risk(specs, warnings: list[str]) -> None:
    """警告「base/path 落在用户数据目录却标 safe」的风险错配。

    v0.9.10：``risk=safe`` 的分类会被 ``--all`` 静默选中，因此落在
    ``Documents`` / ``Desktop`` 这类用户可见目录里的**任何**目标都应搬出 safe
    （本机实测：``java_rdp_legacy`` 曾把 ``文档\\Remote Desktop\\Cache`` 挂在
    safe 下，已拆为独立的 ``rdp_legacy_cache``（moderate））。
    """
    for cat in specs:
        if not isinstance(cat, dict):
            continue
        if str(cat.get("risk") or "safe") != "safe":
            continue
        key = cat.get("key") or "?"
        for j, t in enumerate(cat.get("targets", []) or [], start=1):
            if not isinstance(t, dict):
                continue
            for raw in _target_locations(t):
                if raw == "<CWD>":
                    continue
                norm = _expand_for_validation(raw)
                if not norm:
                    continue
                parts = [p for p in norm.replace("/", os.sep).split(os.sep) if p]
                if any(p in _APP_DATA_MARKERS for p in parts):
                    continue
                if any(p in USER_DATA_MARKERS for p in parts):
                    warnings.append(
                        f"[{key}] targets[{j}] {raw} 指向用户数据目录，"
                        "但分类 risk=safe（建议降级为 risky 或加阈值）"
                    )
                    break


VALID_CONFIDENCE: set[str] = {"high", "medium", "low"}


def validate_rule_trust(
    specs: list[dict[str, Any]] | None = None,
    sources: dict[str, dict[str, Any]] | None = None,
) -> list[str]:
    """校验规则可信度元数据（v0.9.21）。

    这是 ``--validate-rules`` 的静态可信度层，不检查 Windows 路径是否真的存在：
    - 每个分类必须有 ``note`` 与 ``trust``；
    - ``trust`` 必须给出 confidence / sources / reviewed_at / verification /
      scope / rationale，且 sources 必须能在顶层 ``sources`` 目录中解析；
    - 每条 target 必须有 label，并能通过自身 ``why`` 或分类 ``note`` 得到说明。
    """
    if specs is None:
        specs = _builtin_specs(deep=True)
    if sources is None:
        sources = load_rule_sources()
    errors: list[str] = []
    for i, cat in enumerate(specs, start=1):
        if not isinstance(cat, dict):
            errors.append(f"分类 #{i} 不是对象")
            continue
        key = cat.get("key") or f"#{i}"
        if not cat.get("note"):
            errors.append(f"[{key}] 缺少 note（目标级说明的兜底）")
        tr = cat.get("trust")
        if not isinstance(tr, dict):
            errors.append(f"[{key}] 缺少 trust 证据对象")
            continue
        confidence = tr.get("confidence")
        if confidence not in VALID_CONFIDENCE:
            errors.append(
                f"[{key}] trust.confidence 非法: {confidence!r}"
                "（应为 high/medium/low）"
            )
        raw_sources = tr.get("sources")
        if not isinstance(raw_sources, list) or not raw_sources:
            errors.append(f"[{key}] trust.sources 必须是非空列表")
        else:
            for sid in raw_sources:
                if not isinstance(sid, str) or not sid:
                    errors.append(f"[{key}] trust.sources 含空/非字符串项")
                elif sid not in sources:
                    errors.append(f"[{key}] trust.sources 引用了未知来源: {sid}")
        for field in ("reviewed_at", "verification", "scope", "rationale"):
            if not str(tr.get(field) or "").strip():
                errors.append(f"[{key}] trust.{field} 不能为空")
        targets = cat.get("targets")
        if not isinstance(targets, list) or not targets:
            errors.append(f"[{key}] targets 为空或非列表")
            continue
        for j, target in enumerate(targets, start=1):
            if not isinstance(target, dict):
                errors.append(f"[{key}] targets[{j}] 不是对象")
                continue
            if not str(target.get("label") or "").strip():
                errors.append(f"[{key}] targets[{j}] 缺少 label")
            if not target.get("why") and not cat.get("note"):
                errors.append(f"[{key}] targets[{j}] 缺少 why，且分类无 note")
            if target.get("overlap") is not None and not str(
                target.get("overlap") or ""
            ).strip():
                errors.append(f"[{key}] targets[{j}] overlap 不能为空字符串")
    return errors


def trust_summary(specs: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """返回规则可信度摘要（供 ``--validate-rules`` 与审计脚本使用）。"""
    if specs is None:
        specs = _builtin_specs(deep=True)
    counts = {"high": 0, "medium": 0, "low": 0}
    low: list[str] = []
    source_ids: set[str] = set()
    targets = 0
    documented_targets = 0
    trusted_categories = 0
    noted_categories = 0
    for cat in specs:
        if not isinstance(cat, dict):
            continue
        if cat.get("note"):
            noted_categories += 1
        tr = cat.get("trust")
        if isinstance(tr, dict):
            trusted_categories += 1
            conf = str(tr.get("confidence") or "")
            if conf in counts:
                counts[conf] += 1
            if conf == "low":
                low.append(str(cat.get("key") or "?"))
            for sid in tr.get("sources", []) or []:
                if isinstance(sid, str):
                    source_ids.add(sid)
        for target in cat.get("targets", []) or []:
            if not isinstance(target, dict):
                continue
            targets += 1
            if target.get("why") or cat.get("note"):
                documented_targets += 1
    return {
        "categories": len([c for c in specs if isinstance(c, dict)]),
        "targets": targets,
        "noted_categories": noted_categories,
        "trusted_categories": trusted_categories,
        "documented_targets": documented_targets,
        "confidence": counts,
        "low_confidence": low,
        "sources": sorted(source_ids),
    }


def validate_rules(
    specs: list[dict[str, Any]] | None = None,
    *,
    audit_local: bool = False,
) -> ValidationReport:
    """校验规则列表，返回 :class:`ValidationReport`（空列表 = 无错误）。

    ``audit_local``：额外做本机**存活性审计**（v0.9.8，见 :func:`_warn_dead_targets`），
    列出在本机匹配不到任何路径的规则。默认关闭——因为"本机没装某软件"是常态，
    全量列出会淹没真正的问题；``--audit-rules`` 显式开启。

    **错误（errors，导致 --validate-rules 退出码非 0）**覆盖：
    分类 key 重复/缺失、非法 risk、缺 label、非法 target 类型、
    各类型必需的字段（path/base/bases/names）、非法 action；
    v0.9.3 起新增三条强制校验：
    - ``glob_dirs`` / ``glob_files`` 必须显式给出 ``pattern``
      （缺失时扫描器默认 ``*``，等于清理/删除整个 base）；
    - ``action`` 必须是 ``clear`` / ``delete``（大小写不敏感）；
    - ``find_dirs`` 必须显式给出正整数 ``max_depth``。

    **警告（warnings，只提示）**：目标落在受保护路径（规则空转）、
    被同分类父目录目标覆盖（冗余）、base 指向用户数据目录却标 ``safe``。
    """
    specs = specs if specs is not None else _builtin_specs(deep=True)
    errors: list[str] = []
    warnings: list[str] = []
    keys_seen: set[str] = set()
    valid_specs: list[dict[str, Any]] = []
    for i, cat in enumerate(specs, start=1):
        if not isinstance(cat, dict):
            errors.append(f"分类 #{i} 不是对象")
            continue
        key = cat.get("key")
        if not isinstance(key, str) or not key:
            errors.append(f"分类 #{i} 缺少字符串 key")
            continue
        valid_specs.append(cat)
        if key in keys_seen:
            errors.append(f"分类 key 重复: {key}")
        keys_seen.add(key)

        risk = cat.get("risk", "safe")
        if not isinstance(risk, str) or risk not in VALID_RISKS:
            errors.append(f"[{key}] 非法 risk: {risk!r}（应为 safe/moderate/risky）")
        if not isinstance(cat.get("label"), str) or not cat.get("label", "").strip():
            errors.append(f"[{key}] 缺少 label")
        if "all_excluded" in cat and not isinstance(cat["all_excluded"], bool):
            errors.append(f"[{key}] all_excluded 必须是布尔值")
        if "partial_if_in_use" in cat and not isinstance(cat["partial_if_in_use"], bool):
            errors.append(f"[{key}] partial_if_in_use 必须是布尔值")

        targets = cat.get("targets", [])
        if not isinstance(targets, list) or not targets:
            errors.append(f"[{key}] targets 为空或非列表")
            continue
        for j, t in enumerate(targets, start=1):
            loc = f"[{key}] targets[{j}]"
            if not isinstance(t, dict):
                errors.append(f"{loc} 不是对象")
                continue
            for flag in (
                "deep_only", "skip_if_in_use", "partial_if_in_use",
                "default_selected", "require_extracted_sibling", "recursive",
                "include_unavailable",
            ):
                if flag in t and not isinstance(t[flag], bool):
                    errors.append(f"{loc} {flag} 必须是布尔值")
            for number_field in ("min_size_mb", "older_than_days", "min_age_days"):
                if number_field in t:
                    value = t[number_field]
                    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                        errors.append(f"{loc} {number_field} 必须是非负整数")
            if "risk" in t and (
                not isinstance(t["risk"], str) or t["risk"] not in VALID_RISKS
            ):
                errors.append(f"{loc} 非法 risk: {t['risk']!r}（应为 safe/moderate/risky）")
            if "label" in t and not isinstance(t["label"], str):
                errors.append(f"{loc} label 必须是字符串")
            for path_field in ("path", "base"):
                if path_field in t and (
                    not isinstance(t[path_field], str) or not t[path_field].strip()
                ):
                    errors.append(f"{loc} {path_field} 必须是非空字符串")
            for list_field in ("paths", "bases"):
                if list_field in t and (
                    not isinstance(t[list_field], list)
                    or not t[list_field]
                    or not all(isinstance(p, str) and p.strip() for p in t[list_field])
                ):
                    errors.append(f"{loc} {list_field} 必须是非空字符串列表")
            if "ext" in t and not (
                isinstance(t["ext"], str)
                or (
                    isinstance(t["ext"], list)
                    and all(isinstance(ext, str) and ext.strip() for ext in t["ext"])
                )
            ):
                errors.append(f"{loc} ext 必须是字符串或非空字符串列表")
            if "pattern" in t and not isinstance(t["pattern"], str):
                errors.append(f"{loc} pattern 必须是字符串")
            for raw in _target_locations(t):
                if isinstance(raw, str) and _is_whole_user_profile(raw):
                    errors.append(
                        f"{loc} 不允许把整个用户目录作为清理目标: {raw}"
                    )
                    break
            ttype = t.get("type")
            if not isinstance(ttype, str) or ttype not in VALID_TARGET_TYPES:
                errors.append(f"{loc} 非法 type: {ttype!r}")
                continue
            if "require_extracted_sibling" in t:
                if ttype != "glob_files":
                    errors.append(f"{loc} require_extracted_sibling 仅适用于 glob_files")
                elif not isinstance(t["require_extracted_sibling"], bool):
                    errors.append(f"{loc} require_extracted_sibling 必须是布尔值")
            # v0.9.28：recursive 适用于 files_by_rule / broken_shortcuts
            # （files_by_rule 此前不识别该字段，downloads 的"不递归"承诺无法落实）。
            if "recursive" in t:
                if ttype not in ("files_by_rule", "broken_shortcuts"):
                    errors.append(f"{loc} recursive 仅适用于 files_by_rule/broken_shortcuts")
                elif not isinstance(t["recursive"], bool):
                    errors.append(f"{loc} recursive 必须是布尔值")
            # v0.9.8：clear_dir/delete_dir 支持 `paths`（多候选路径），
            # glob_dirs 支持 `bases`（多候选基目录），用于兼容同一软件的不同
            # 版本目录布局。二者与原有单数写法等价，至少给出其一即可。
            if ttype in ("clear_dir", "delete_dir"):
                path = t.get("path")
                paths = t.get("paths")
                if not (path or paths):
                    errors.append(f"{loc} 缺少 path（或 paths）")
                if paths is not None:
                    if not isinstance(paths, (list, tuple)):
                        errors.append(f"{loc} paths 必须是路径列表")
                    elif not paths or not all(
                        isinstance(p, str) and p.strip() for p in paths
                    ):
                        errors.append(f"{loc} paths 必须是非空字符串列表")
            # v0.9.9：broken_shortcuts 的根目录可以是 base 或 bases
            if ttype == "broken_shortcuts" and not (t.get("base") or t.get("bases")):
                errors.append(f"{loc} 缺少 base（或 bases）")
            if ttype in ("glob_dirs", "glob_files", "files_by_rule") and not (
                t.get("base") or (ttype == "glob_dirs" and t.get("bases"))
            ):
                errors.append(
                    f"{loc} 缺少 base" + ("（或 bases）" if ttype == "glob_dirs" else "")
                )
            if ttype in ("glob_dirs", "glob_files"):
                pattern = t.get("pattern")
                if not isinstance(pattern, str) or not pattern.strip():
                    errors.append(
                        f"{loc} {ttype} 必须显式给出 pattern"
                        "（缺失时扫描器默认 '*'，会清空/删除整个 base）"
                    )
                elif _pattern_escapes_base(pattern):
                    errors.append(
                        f"{loc} pattern 不得使用绝对路径、盘符或 '..' 越出 base"
                    )
            if ttype in ("empty_dirs", "zero_byte_files"):
                if not t.get("base"):
                    errors.append(f"{loc} 缺少 base")
                if ttype == "empty_dirs" and t.get("action") not in (None, "delete"):
                    errors.append(
                        f"{loc} empty_dirs 仅支持 action=delete（得到 {t.get('action')!r}）"
                    )
            if ttype == "files_by_rule" and not t.get("pattern"):
                # files_by_rule 允许只按扩展名/阈值筛选，但至少要有一个筛选条件，
                # 否则等价于「删除整个目录内容」，属于高危误用。
                if not t.get("ext") and not t.get("min_size_mb") and not t.get("older_than_days"):
                    errors.append(
                        f"{loc} files_by_rule 需要 pattern 或 ext/min_size_mb/older_than_days 之一"
                    )
            if ttype == "compact_db":
                if not t.get("base"):
                    errors.append(f"{loc} 缺少 base")
                if not t.get("pattern"):
                    errors.append(f"{loc} 缺少 pattern")
                elif isinstance(t.get("pattern"), str) and _pattern_escapes_base(t["pattern"]):
                    errors.append(f"{loc} pattern 不得使用绝对路径、盘符或 '..' 越出 base")
            if ttype == "find_dirs":
                if not t.get("bases"):
                    errors.append(f"{loc} 缺少 bases")
                if not t.get("names"):
                    errors.append(f"{loc} 缺少 names")
                max_depth = t.get("max_depth")
                if max_depth is None:
                    errors.append(
                        f"{loc} find_dirs 缺少 max_depth"
                        "（必须显式限制下探层数，否则会全树遍历）"
                    )
                else:
                    if isinstance(max_depth, bool) or not isinstance(max_depth, int) or max_depth <= 0:
                        errors.append(f"{loc} find_dirs 的 max_depth 必须为正整数: {max_depth!r}")
            action = t.get("action")
            if action is not None:
                if not isinstance(action, str) or action.lower() not in VALID_ACTIONS:
                    errors.append(f"{loc} 非法 action: {action!r}（应为 clear/delete）")
    # 只在没有结构性错误时统计警告，避免噪声淹没真正的错误
    if not errors:
        _warn_protected_targets(valid_specs, warnings)
        _warn_redundant_targets(valid_specs, warnings)
        _warn_user_data_risk(valid_specs, warnings)
        if audit_local:
            _warn_dead_targets(valid_specs, warnings)
    return ValidationReport(errors, warnings)


def validate_rules_detailed(
    specs: list[dict[str, Any]] | None = None,
    *,
    audit_local: bool = False,
) -> tuple[list[str], list[str]]:
    """返回 ``(errors, warnings)`` 二元组，便于 CLI 分别输出。"""
    report = validate_rules(specs, audit_local=audit_local)
    return list(report), list(report.warnings)


def format_rule_warnings(report: Any) -> list[str]:
    """把校验报告里的警告渲染成可直接打印的行（供 --validate-rules 使用）。"""
    return [f"⚠ {w}" for w in (getattr(report, "warnings", None) or [])]
