"""v0.9.28 回归：安全承诺与统计真实性（迭代 1，P0 #1~#7）。

对应全面审查报告中实证/复核确认的问题：

1. RECYCLE 模式 CLEAR 部分子项失败被误报为整目标 failed（freed==0 判据缺陷）；
2. downloads 规则承诺"不递归"，files_by_rule 却全树遍历（新增 recursive 字段）；
3. glob_files/files_by_rule/zero_byte_files/compact_db/empty_dirs/broken_shortcuts/
   glob_dirs 的 base 是 junction 时不拒绝，会扫进链接目标；
4. 菜单 `o <分类编号>` 的 input() 未捕获 EOF/Ctrl+C；
5. 历史会话记入全部计划目标而非实际成功目标（menu 与 MCP 两处）；
6. MCP 预览后已有目标体积暴涨仍会被删（文档却宣称比对指纹）；
7. empty_recycle_bin 的 freed 恒为 0，不如实上报。

涉及删除执行的用例全部 monkeypatch，不触碰真实回收站/真实文件。
"""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import types
from pathlib import Path

import pytest
from pc_cleaner import engine, menu, scanner
from pc_cleaner.models import CategoryResult, CleanMode, Target, TargetAction, TargetKind
from pc_cleaner.rules import validate_rules

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _target(path: Path, action: TargetAction = TargetAction.CLEAR, size: int = 96) -> Target:
    return Target(
        path=path,
        kind=TargetKind.DIR if path.is_dir() else TargetKind.FILE,
        action=action,
        category="t",
        size=size,
        file_count=2,
    )


def _fake_send2trash(fail_on: set[str] | None = None, always_fail: bool = False):
    """构造 send2trash 替身：fail_on 里的文件名抛 PermissionError（模拟占用）。"""

    def _send(p):
        name = Path(p).name
        if always_fail or (fail_on and name in fail_on):
            raise PermissionError("busy")
        return None

    return types.SimpleNamespace(send2trash=_send)


# ---------------------------------------------------------------------------
# P0#1 回收站模式 CLEAR 部分成功的统计口径
# ---------------------------------------------------------------------------
def test_recycle_partial_clear_counts_skipped_not_failed(tmp_path, monkeypatch):
    """2 个子项：1 个成功进回收站、1 个被锁 → deleted=1 / skipped=1 / failed=0。

    旧实现用 `clear_failed and freed_here == 0` 判"一个都没删掉"，而回收站模式
    freed 恒为 0，部分成功被误报为整目标 failed（退出码 3、历史失真）。
    """
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "a.tmp").write_bytes(b"a" * 64)
    (cache / "b.tmp").write_bytes(b"b" * 32)
    monkeypatch.setattr(engine, "HAS_SEND2TRASH", True)
    monkeypatch.setattr(engine, "send2trash", _fake_send2trash(fail_on={"b.tmp"}))

    res = engine.delete_targets([_target(cache)], CleanMode.RECYCLE)

    assert res["deleted"] == 1
    assert res["skipped"] == 1
    assert res["failed"] == 0
    assert res["recycled"] == 64
    assert res["freed"] == 0


def test_recycle_clear_all_locked_counts_failed(tmp_path, monkeypatch):
    """一个子项都没删掉时仍须计 failed（不假装成功）。"""
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "a.tmp").write_bytes(b"a" * 64)
    monkeypatch.setattr(engine, "HAS_SEND2TRASH", True)
    monkeypatch.setattr(engine, "send2trash", _fake_send2trash(always_fail=True))

    res = engine.delete_targets([_target(cache)], CleanMode.RECYCLE)

    assert res["deleted"] == 0
    assert res["failed"] == 1
    assert res["recycled"] == 0


def test_recycle_clear_all_locked_in_use_counts_skipped_in_use(tmp_path, monkeypatch):
    """全部被锁且已知占用进程 → skipped_in_use，而不是 failed。"""
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "a.tmp").write_bytes(b"a" * 64)
    t = _target(cache)
    t.skip_if_in_use = True
    t.partial_if_in_use = True
    monkeypatch.setattr(engine, "_in_use_reason", lambda _: "chrome.exe")
    monkeypatch.setattr(engine, "HAS_SEND2TRASH", True)
    monkeypatch.setattr(engine, "send2trash", _fake_send2trash(always_fail=True))

    res = engine.delete_targets([t], CleanMode.RECYCLE)

    assert res["skipped_in_use"] == 1
    assert res["failed"] == 0
    assert res["deleted"] == 0


def test_failed_clear_audit_mode_is_not_recycle(tmp_path, monkeypatch):
    """一个都没删掉的 CLEAR，审计 mode 不得谎报 recycle/permanent。"""
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "a.tmp").write_bytes(b"a" * 64)
    monkeypatch.setattr(engine, "HAS_SEND2TRASH", True)
    monkeypatch.setattr(engine, "send2trash", _fake_send2trash(always_fail=True))
    seen: list[tuple] = []

    engine.delete_targets(
        [_target(cache)], CleanMode.RECYCLE,
        audit=lambda p, s, m, f=0: seen.append((str(p), s, m, f)),
    )

    assert len(seen) == 1
    assert seen[0][2] == "failed"
    assert seen[0][1] == 0


# ---------------------------------------------------------------------------
# P0#2 files_by_rule 非递归（downloads 承诺对齐）
# ---------------------------------------------------------------------------
def test_files_by_rule_non_recursive_only_root(tmp_path):
    base = tmp_path / "downloads"
    (base / "sub").mkdir(parents=True)
    (base / "root.bin").write_bytes(b"r" * 10)
    (base / "sub" / "deep.bin").write_bytes(b"d" * 10)
    spec = {"type": "files_by_rule", "base": str(base), "pattern": "*.bin", "recursive": False}

    targets = scanner._scan_files_by_rule(spec, "t", scanner.make_protect_check())

    assert [t.path.name for t in targets] == ["root.bin"]


def test_files_by_rule_default_still_recurses(tmp_path):
    base = tmp_path / "downloads"
    (base / "sub").mkdir(parents=True)
    (base / "root.bin").write_bytes(b"r" * 10)
    (base / "sub" / "deep.bin").write_bytes(b"d" * 10)
    spec = {"type": "files_by_rule", "base": str(base), "pattern": "*.bin"}

    targets = scanner._scan_files_by_rule(spec, "t", scanner.make_protect_check())

    assert sorted(t.path.name for t in targets) == ["deep.bin", "root.bin"]


def test_downloads_rule_promises_non_recursive():
    """rules.json 的 downloads 目标必须显式 recursive=false，与 note 承诺一致。"""
    from pc_cleaner.rules import _builtin_specs

    specs = {c["key"]: c for c in _builtin_specs(deep=True)}
    downloads = specs["downloads"]
    assert "不递归" in downloads["note"]
    for t in downloads["targets"]:
        if t.get("type") == "files_by_rule":
            assert t.get("recursive") is False, "downloads 必须显式声明非递归"


def test_validator_checks_recursive_field():
    def _cat(targets):
        return [{"key": "t", "label": "t", "risk": "safe", "targets": targets}]

    # 非布尔 → 报错
    errs = list(validate_rules(_cat([
        {"type": "files_by_rule", "base": "~/Downloads", "pattern": "*.bin", "recursive": "yes"},
    ])))
    assert any("recursive" in e for e in errs)
    # 不适用的类型 → 报错
    errs = list(validate_rules(_cat([
        {"type": "clear_dir", "path": "~/Downloads/cache", "recursive": False},
    ])))
    assert any("recursive" in e for e in errs)
    # 合法用法 → 无 recursive 相关错误
    errs = list(validate_rules(_cat([
        {"type": "files_by_rule", "base": "~/Downloads", "pattern": "*.bin", "recursive": False},
    ])))
    assert not any("recursive" in e for e in errs)


# ---------------------------------------------------------------------------
# P0#3 base 为 junction/符号链接时所有 handler 一律不扫
# ---------------------------------------------------------------------------
def _make_dir_reparse(link: Path, target: Path) -> None:
    """优先 symlink，失败回退 junction（mklink /J，普通用户可建）。"""
    try:
        os.symlink(target, link, target_is_directory=True)
        return
    except (OSError, NotImplementedError):
        pass
    if sys.platform == "win32":
        r = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)],
            capture_output=True,
        )
        if r.returncode == 0:
            return
    pytest.skip("无法创建符号链接/junction")


def _setup_case(tmp_path: Path, kind: str, monkeypatch) -> dict:
    """为每种 handler 构造一个"真实 base 必有目标"的场景，返回 spec。"""
    base = tmp_path / "real"
    base.mkdir(exist_ok=True)
    if kind == "files_by_rule":
        (base / "a.bin").write_bytes(b"x" * 10)
        return {"type": kind, "base": str(base), "pattern": "*.bin"}
    if kind == "glob_files":
        (base / "a.bin").write_bytes(b"x" * 10)
        return {"type": kind, "base": str(base), "pattern": "*.bin"}
    if kind == "zero_byte_files":
        (base / "z.tmp").write_bytes(b"")
        return {"type": kind, "base": str(base)}
    if kind == "empty_dirs":
        (base / "empty_sub").mkdir()
        return {"type": kind, "base": str(base)}
    if kind == "glob_dirs":
        d = base / "cache_a"
        d.mkdir()
        (d / "f.bin").write_bytes(b"x" * 10)
        return {"type": kind, "base": str(base), "pattern": "cache*"}
    if kind == "compact_db":
        db = base / "history.sqlite"
        con = sqlite3.connect(str(db))
        try:
            con.execute("PRAGMA page_size=4096")
            con.execute("CREATE TABLE t(x)")
            con.executemany("INSERT INTO t VALUES (?)", [(b"z" * 500,)] * 200)
            con.commit()
            con.execute("DELETE FROM t")
            con.commit()
        finally:
            con.close()
        return {"type": kind, "base": str(base), "pattern": "*.sqlite"}
    if kind == "broken_shortcuts":
        (base / "dead.lnk").write_bytes(b"not-a-real-lnk")
        from pc_cleaner import lnk

        monkeypatch.setattr(lnk, "parse_shortcut", lambda p: object())
        monkeypatch.setattr(lnk, "classify", lambda info: (lnk.V_BROKEN, "目标不存在"))
        return {"type": kind, "base": str(base), "pattern": "*.lnk"}
    raise AssertionError(kind)


@pytest.mark.parametrize(
    "kind",
    ["files_by_rule", "glob_files", "zero_byte_files", "empty_dirs",
     "glob_dirs", "compact_db", "broken_shortcuts"],
)
def test_junction_base_is_not_scanned(tmp_path, monkeypatch, kind):
    """base 是 junction/符号链接 → 0 目标；同一场景换成真实目录 → 有目标（对照）。"""
    spec = _setup_case(tmp_path, kind, monkeypatch)
    handler = scanner._TARGET_HANDLERS[kind]
    is_protected = scanner.make_protect_check()

    control = handler(spec, "t", is_protected)
    assert control, f"{kind} 对照场景应产出目标（否则用例无效）"

    link = tmp_path / "link"
    _make_dir_reparse(link, tmp_path / "real")
    linked_spec = dict(spec, base=str(link))
    assert handler(linked_spec, "t", is_protected) == [], (
        f"{kind} 不得跟随 base junction 扫进链接目标"
    )


# ---------------------------------------------------------------------------
# P0#4 菜单 o <分类编号> 的 EOF/Ctrl+C
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("exc", [EOFError, KeyboardInterrupt])
def test_select_targets_for_category_handles_eof(tmp_path, monkeypatch, exc):
    res = CategoryResult(
        key="t", label="t", risk="safe",
        targets=[
            Target(path=tmp_path / "a.bin", kind=TargetKind.FILE,
                   action=TargetAction.DELETE, category="t", size=1),
        ],
    )

    def _raise(*a, **k):
        raise exc()

    monkeypatch.setattr("builtins.input", _raise)
    assert menu._select_targets_for_category(res, "size_desc") is None


def test_select_targets_for_category_all(tmp_path, monkeypatch):
    targets = [
        Target(path=tmp_path / "a.bin", kind=TargetKind.FILE,
               action=TargetAction.DELETE, category="t", size=1),
        Target(path=tmp_path / "b.bin", kind=TargetKind.FILE,
               action=TargetAction.DELETE, category="t", size=2),
    ]
    res = CategoryResult(key="t", label="t", risk="safe", targets=targets)
    monkeypatch.setattr("builtins.input", lambda *a, **k: "all")
    subset = menu._select_targets_for_category(res, "size_desc")
    assert subset is not None
    assert len(subset.targets) == 2


# ---------------------------------------------------------------------------
# P0#5 历史只记实际成功目标（menu + MCP）
# ---------------------------------------------------------------------------
@pytest.fixture()
def _isolated_home(tmp_path, monkeypatch):
    from pc_cleaner import config, history

    monkeypatch.setenv("PC_CLEANER_HOME", str(tmp_path))
    monkeypatch.setattr(config, "history_path", lambda: tmp_path / "history.json")
    monkeypatch.setattr(config, "audit_path", lambda: tmp_path / "audit.log")
    monkeypatch.setattr(history, "history_path", lambda: tmp_path / "history.json")
    monkeypatch.setattr(history, "audit_path", lambda: tmp_path / "audit.log")
    return tmp_path


def test_history_records_only_processed_targets(_isolated_home, monkeypatch):
    """2 个计划目标：1 个实际进回收站、1 个 vanished → 历史只记前者。"""
    from pc_cleaner.history import load_history

    tmp_path = _isolated_home
    t1 = Target(path=tmp_path / "a.bin", kind=TargetKind.FILE,
                action=TargetAction.DELETE, category="t", size=64)
    t2 = Target(path=tmp_path / "b.bin", kind=TargetKind.FILE,
                action=TargetAction.DELETE, category="t", size=32)
    selected = [CategoryResult(key="t", label="t", risk="safe", targets=[t1, t2])]

    def fake_delete(targets, mode, **kwargs):
        audit = kwargs.get("audit")
        audit(t1.path, 64, "recycle", 0)
        audit(t2.path, 0, "vanished", 0)
        return {"deleted": 1, "failed": 0, "skipped": 0, "skipped_in_use": 0,
                "vanished": 1, "freed": 0, "recycled": 64}

    monkeypatch.setattr(menu, "delete_targets", fake_delete)
    result = menu._run_clean_flow(
        selected, dry_run=False, mode=CleanMode.RECYCLE, auto_confirm=True,
        empty_bin=False, cfg={"enable_history": True, "preview_lines": 1},
    )

    assert result["deleted"] == 1
    sessions = load_history()
    assert len(sessions) == 1
    recorded = sessions[-1]["targets"]
    assert [r["path"] for r in recorded] == [str(t1.path)]


def test_mcp_history_records_only_processed(_isolated_home, monkeypatch):
    from pc_cleaner import mcp
    from pc_cleaner.history import load_history

    tmp_path = _isolated_home
    mcp._MANIFESTS.clear()
    t1 = Target(path=tmp_path / "a.bin", kind=TargetKind.FILE,
                action=TargetAction.DELETE, category="system_temp", size=64)
    t2 = Target(path=tmp_path / "b.bin", kind=TargetKind.FILE,
                action=TargetAction.DELETE, category="system_temp", size=32)
    monkeypatch.setattr(
        mcp, "_scan_categories",
        lambda cats, deep: ([CategoryResult(key="system_temp", label="t", risk="safe",
                                            targets=[t1, t2])], []),
    )

    def fake_delete(targets, mode, **kwargs):
        audit = kwargs.get("audit")
        audit(t1.path, 64, "recycle", 0)
        audit(t2.path, 0, "vanished", 0)
        return {"deleted": 1, "failed": 0, "skipped": 0, "skipped_in_use": 0,
                "vanished": 1, "freed": 0, "recycled": 64}

    monkeypatch.setattr(mcp, "delete_targets", fake_delete)

    def _call(name, args):
        resp = mcp.handle_message(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
             "params": {"name": name, "arguments": args}},
            allow_delete=True,
        )
        return resp["result"]["structuredContent"]

    token = _call("preview_delete", {"categories": ["system_temp"]})["confirm_token"]
    payload = _call("delete", {"confirm_token": token})
    assert payload["status"] == "deleted"
    sessions = load_history()
    assert len(sessions) == 1
    assert [r["path"] for r in sessions[-1]["targets"]] == [str(t1.path)]
    mcp._MANIFESTS.clear()


# ---------------------------------------------------------------------------
# P0#6 MCP 已有目标体积暴涨 → needs_repreview
# ---------------------------------------------------------------------------
def _mcp_target(tmp_path: Path, name: str, size: int) -> Target:
    p = tmp_path / name
    p.write_bytes(b"x" * size)
    return Target(path=p, kind=TargetKind.FILE, action=TargetAction.DELETE,
                  category="system_temp", size=size)


def _mcp_call(name, args, allow_delete=True):
    from pc_cleaner import mcp

    resp = mcp.handle_message(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": name, "arguments": args}},
        allow_delete=allow_delete,
    )
    return resp["result"]["structuredContent"]


def test_delete_rejects_growth_beyond_threshold(tmp_path, monkeypatch):
    """预览时 10B，执行前暴涨到 2MB → 拒绝执行（此前任何体积变化都容忍）。"""
    from pc_cleaner import mcp

    mcp._MANIFESTS.clear()
    state = {"n": 0}

    def fake_scan(cats, deep):
        state["n"] += 1
        size = 10 if state["n"] == 1 else 2 * 1024 * 1024
        return ([CategoryResult(key="system_temp", label="t", risk="safe",
                                targets=[_mcp_target(tmp_path, "a.bin", size)])], [])

    monkeypatch.setattr(mcp, "_scan_categories", fake_scan)
    monkeypatch.setattr(mcp, "delete_targets", lambda *a, **k: pytest.fail("暴涨不应执行删除"))
    token = _mcp_call("preview_delete", {"categories": ["system_temp"]})["confirm_token"]
    payload = _mcp_call("delete", {"confirm_token": token})
    assert payload["ok"] is False
    assert payload["status"] == "needs_repreview"
    assert payload["grown_targets_bytes"] == 2 * 1024 * 1024 - 10
    mcp._MANIFESTS.clear()


def test_delete_tolerates_shrink(tmp_path, monkeypatch):
    from pc_cleaner import mcp

    mcp._MANIFESTS.clear()
    state = {"n": 0}

    def fake_scan(cats, deep):
        state["n"] += 1
        size = 2 * 1024 * 1024 if state["n"] == 1 else 1024 * 1024
        return ([CategoryResult(key="system_temp", label="t", risk="safe",
                                targets=[_mcp_target(tmp_path, "a.bin", size)])], [])

    monkeypatch.setattr(mcp, "_scan_categories", fake_scan)
    monkeypatch.setattr(
        mcp, "delete_targets",
        lambda tg, mode, **kw: {"deleted": len(tg), "failed": 0, "skipped": 0,
                                "skipped_in_use": 0, "vanished": 0, "freed": 0, "recycled": 1},
    )
    token = _mcp_call("preview_delete", {"categories": ["system_temp"]})["confirm_token"]
    payload = _mcp_call("delete", {"confirm_token": token})
    assert payload["status"] == "deleted"
    mcp._MANIFESTS.clear()


def test_delete_tolerates_small_growth(tmp_path, monkeypatch):
    from pc_cleaner import mcp

    mcp._MANIFESTS.clear()
    state = {"n": 0}

    def fake_scan(cats, deep):
        state["n"] += 1
        size = 10 if state["n"] == 1 else 10 + 1024
        return ([CategoryResult(key="system_temp", label="t", risk="safe",
                                targets=[_mcp_target(tmp_path, "a.bin", size)])], [])

    monkeypatch.setattr(mcp, "_scan_categories", fake_scan)
    monkeypatch.setattr(
        mcp, "delete_targets",
        lambda tg, mode, **kw: {"deleted": len(tg), "failed": 0, "skipped": 0,
                                "skipped_in_use": 0, "vanished": 0, "freed": 0, "recycled": 1},
    )
    token = _mcp_call("preview_delete", {"categories": ["system_temp"]})["confirm_token"]
    payload = _mcp_call("delete", {"confirm_token": token})
    assert payload["status"] == "deleted"
    mcp._MANIFESTS.clear()


# ---------------------------------------------------------------------------
# P0#7 清空回收站如实报 freed
# ---------------------------------------------------------------------------
@pytest.mark.skipif(sys.platform != "win32", reason="SHEmptyRecycleBinW 仅 Windows")
def test_empty_recycle_bin_reports_freed(monkeypatch):
    sizes = iter([1000, 200])
    monkeypatch.setattr(scanner, "recycle_bin_size", lambda: next(sizes))

    def fake_empty(hwnd, drive, flags):
        return 0  # S_OK

    monkeypatch.setattr(engine.ctypes.windll.shell32, "SHEmptyRecycleBinW", fake_empty)
    res = engine.empty_recycle_bin()
    assert res == {"deleted": 1, "failed": 0, "freed": 800}


@pytest.mark.skipif(sys.platform != "win32", reason="SHEmptyRecycleBinW 仅 Windows")
def test_empty_recycle_bin_already_empty_no_freed(monkeypatch):
    monkeypatch.setattr(scanner, "recycle_bin_size", lambda: 0)

    def fake_empty(hwnd, drive, flags):
        return 1  # S_FALSE：本来就空

    monkeypatch.setattr(engine.ctypes.windll.shell32, "SHEmptyRecycleBinW", fake_empty)
    res = engine.empty_recycle_bin()
    assert res == {"deleted": 0, "failed": 0, "freed": 0}


@pytest.mark.skipif(sys.platform != "win32", reason="SHEmptyRecycleBinW 仅 Windows")
def test_empty_recycle_bin_failure(monkeypatch):
    monkeypatch.setattr(scanner, "recycle_bin_size", lambda: 1000)

    def fake_empty(hwnd, drive, flags):
        return -2147418112  # E_FAIL

    monkeypatch.setattr(engine.ctypes.windll.shell32, "SHEmptyRecycleBinW", fake_empty)
    res = engine.empty_recycle_bin()
    assert res == {"deleted": 0, "failed": 1, "freed": 0}


def test_menu_uses_engine_bin_freed(_isolated_home, monkeypatch):
    """菜单清空回收站的 freed 直接采用引擎实测值，不再重复枚举/漏计。"""
    monkeypatch.setattr(menu, "recycle_bin_size", lambda: 0)
    monkeypatch.setattr(
        menu, "empty_recycle_bin",
        lambda: {"deleted": 1, "failed": 0, "freed": 500},
    )
    monkeypatch.setattr("builtins.input", lambda *a, **k: "yes")
    result = menu._run_clean_flow(
        [], dry_run=False, mode=CleanMode.RECYCLE, auto_confirm=True,
        empty_bin=True, cfg={"enable_history": True, "preview_lines": 1},
        allow_dangerous=True,
    )
    assert result["freed"] == 500
    assert result["empty_bin_result"]["freed"] == 500
