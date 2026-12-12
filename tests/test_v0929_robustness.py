"""v0.9.29 回归：健壮性与持久化（迭代 2，批次 A~G）。

A 持久化：坏编码回退、fsync、锁重试、audit 轮转、config 锁、requirements 对齐
B 规则信任边界：自定义规则校验 + 默认 moderate/opt-in；白名单不短路用户绝对保护
G 小边界：sqlite URI 转义；is_reparse_point 异常语义（FileNotFoundError 除外）
C 系统探测：幽灵设备差集、TPM 并入 bundle、异常项 key 契约、盘型探测、ANSI 解码
D 占用检测：新鲜度参数、预解析 token、长名折叠
E 终端/MCP/入口：宽度 TTL、Unicode 能力、scan 遵守禁用、清单上限、jsonrpc、只读 show-config
F 菜单反馈：非法 token 警告、区间回显、取消扫描文案

涉及删除/系统 API 的用例全部 monkeypatch，不触碰真实回收站。
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys
import tomllib
from pathlib import Path

import pytest
from pc_cleaner import config, history, rules, scanner
from pc_cleaner.models import CleanMode, Target, TargetAction, TargetKind

PROJECT_ROOT = Path(__file__).resolve().parents[1]

WINDOWS_ONLY = pytest.mark.skipif(
    sys.platform != "win32", reason="该用例依赖 Windows 路径/API 语义"
)


@pytest.fixture()
def _home(tmp_path, monkeypatch):
    """隔离配置/历史/审计到临时目录。"""
    monkeypatch.setenv("PC_CLEANER_HOME", str(tmp_path))
    monkeypatch.setattr(config, "history_path", lambda: tmp_path / "history.json")
    monkeypatch.setattr(config, "audit_path", lambda: tmp_path / "audit.log")
    monkeypatch.setattr(history, "history_path", lambda: tmp_path / "history.json")
    monkeypatch.setattr(history, "audit_path", lambda: tmp_path / "audit.log")
    return tmp_path


def _write_config(home: Path, data: dict) -> None:
    (home / "pc_cleaner").mkdir(parents=True, exist_ok=True)
    (home / "pc_cleaner" / "config.json").write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8"
    )


# ---------------------------------------------------------------------------
# A1 坏编码：历史与配置都必须"备份 + 回退"，而不是炸掉
# ---------------------------------------------------------------------------
def test_load_history_bad_encoding_backs_up(_home):
    p = _home / "history.json"
    p.write_bytes(b"\xff\xfe\x00not-utf8")
    assert history.load_history() == []
    assert list(_home.glob("history.json.corrupt-*")), "坏编码历史应留备份"
    assert not p.exists()


def test_load_config_bad_encoding_backs_up(_home):
    cfg_dir = _home / "pc_cleaner"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "config.json").write_bytes(b"\xff\xfe\x00not-utf8")
    cfg = config.load_config()
    assert cfg["preview_lines"] == config.DEFAULTS["preview_lines"]
    assert list(cfg_dir.glob("config.json.corrupt-*")), "坏编码配置应留备份"


def test_append_session_survives_bad_encoding_history(_home):
    (_home / "history.json").write_bytes(b"\xff\xfe\x00bad")
    history.append_session(
        history.make_session(
            mode="recycle", deleted=1, failed=0, freed=0,
            categories=["t"], targets=[],
        )
    )
    sessions = history.load_history()
    assert len(sessions) == 1


# ---------------------------------------------------------------------------
# A2 fsync 与锁重试
# ---------------------------------------------------------------------------
def test_save_history_fsyncs(_home, monkeypatch):
    calls = []
    monkeypatch.setattr(history.os, "fsync", lambda fd: calls.append(fd))
    history.save_history([{"ts": "x"}])
    assert calls, "save_history 必须在 os.replace 前 fsync"
    assert (_home / "history.json").exists()


@pytest.mark.skipif(sys.platform != "win32", reason="msvcrt 锁仅 Windows")
def test_history_lock_retries_on_contention(_home, monkeypatch):
    import msvcrt

    attempts = {"n": 0}
    real_locking = msvcrt.locking

    def flaky(fd, mode, nbytes):
        if mode == msvcrt.LK_NBLCK:
            attempts["n"] += 1
            if attempts["n"] <= 2:
                raise OSError("locked by another process")
        return real_locking(fd, mode, nbytes)

    monkeypatch.setattr(msvcrt, "locking", flaky)
    monkeypatch.setattr(history.time, "sleep", lambda s: None)
    history.append_session(
        history.make_session(mode="recycle", deleted=0, failed=0, freed=0,
                             categories=[], targets=[])
    )
    assert attempts["n"] == 3, "锁竞争应短重试而不是立即放弃"
    assert len(history.load_history()) == 1


@pytest.mark.skipif(sys.platform != "win32", reason="msvcrt 锁仅 Windows")
def test_history_lock_exhausted_warns_but_proceeds(_home, monkeypatch, capsys):
    import msvcrt

    def always_busy(fd, mode, nbytes):
        if mode == msvcrt.LK_NBLCK:
            raise OSError("locked")
        return None

    monkeypatch.setattr(msvcrt, "locking", always_busy)
    monkeypatch.setattr(history.time, "sleep", lambda s: None)
    history.append_session(
        history.make_session(mode="recycle", deleted=0, failed=0, freed=0,
                             categories=[], targets=[])
    )
    assert len(history.load_history()) == 1, "拿不到锁仍不得阻塞清理流程"
    err = capsys.readouterr().err
    assert "锁" in err, "锁竞争放弃时必须向 stderr 告警"


# ---------------------------------------------------------------------------
# A3 audit 轮转 / config 锁 / save_config 异常范围
# ---------------------------------------------------------------------------
def test_audit_log_rotates(_home, monkeypatch):
    monkeypatch.setattr(history, "AUDIT_MAX_BYTES", 200)
    for i in range(20):
        history.record_deletion_audit(Path(f"C:/tmp/very-long-name-{i}.bin"), 1, "recycle", 0)
    assert (_home / "audit.log.1").exists(), "超限应轮转出 audit.log.1"
    assert (_home / "audit.log").stat().st_size <= 200 + 200  # 当前文件从头计


def test_update_config_holds_lock(_home, monkeypatch):
    locked: list[Path] = []
    real = config.file_lock

    def spy(lock_path):
        locked.append(Path(lock_path))
        return real(lock_path)

    monkeypatch.setattr(config, "file_lock", spy)
    config.update_config({"preview_lines": 5})
    assert any(p.name == "config.lock" for p in locked), "update_config 必须持配置锁"
    assert config.load_config()["preview_lines"] == 5


def test_save_config_typeerror_cleans_tmp(_home):
    cfg = dict(config.DEFAULTS)
    cfg["custom_rules"] = [object()]  # json.dump 抛 TypeError
    with pytest.raises(TypeError):
        config.save_config(cfg)
    cfg_dir = _home / "pc_cleaner"
    assert not list(cfg_dir.glob("*.tmp")), "TypeError 也不得残留临时文件"


# ---------------------------------------------------------------------------
# A4 requirements 与 pyproject 依赖一致
# ---------------------------------------------------------------------------
def test_requirements_match_pyproject():
    data = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    expected = {d.split(">=")[0].split("==")[0].strip().lower() for d in data["project"]["dependencies"]}
    lines = (PROJECT_ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    actual = {
        ln.split(">=")[0].split("==")[0].strip().lower()
        for ln in lines
        if ln.strip() and not ln.strip().startswith("#")
    }
    assert actual == expected, f"requirements.txt 与 pyproject 依赖不一致: {actual} vs {expected}"


# ---------------------------------------------------------------------------
# B1 自定义规则：校验 + 默认 moderate/opt-in
# ---------------------------------------------------------------------------
def test_custom_rule_defaults_moderate_opt_in(_home, tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "a.tmp").write_bytes(b"x")
    _write_config(_home, {
        "custom_rules": [{"key": "my_custom", "targets": [
            {"type": "clear_dir", "path": str(cache)},
        ]}],
    })
    specs = {s["key"]: s for s in rules.get_all_category_specs()}
    assert "my_custom" in specs
    assert specs["my_custom"]["risk"] == "moderate"
    assert specs["my_custom"]["all_excluded"] is True


def test_custom_rule_explicit_risk_respected(_home, tmp_path):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "a.tmp").write_bytes(b"x")
    _write_config(_home, {
        "custom_rules": [{"key": "my_custom", "risk": "safe", "all_excluded": False,
                          "targets": [{"type": "clear_dir", "path": str(cache)}]}],
    })
    specs = {s["key"]: s for s in rules.get_all_category_specs()}
    assert specs["my_custom"]["risk"] == "safe"
    assert specs["my_custom"]["all_excluded"] is False


def test_custom_rule_invalid_marked_not_scanned(_home, capsys):
    """非法规则：打 _invalid 标记（校验器可见），但扫描器绝不产出目标。"""
    _write_config(_home, {
        "custom_rules": [{"key": "bad_custom", "targets": [{"type": "bogus_type"}]}],
    })
    rules._CUSTOM_WARNED.clear()
    specs = {s["key"]: s for s in rules.get_all_category_specs()}
    assert specs["bad_custom"].get("_invalid") is True
    assert "system_temp" in specs, "内置规则不受影响"
    assert "bad_custom" in capsys.readouterr().err
    # 校验器仍能看到错误（v0.9.18 契约）
    errs = list(rules.validate_rules(list(specs.values())))
    assert any("[bad_custom]" in e for e in errs)
    # 扫描器绝不产出目标
    res = scanner.scan_spec(specs["bad_custom"])
    assert res.targets == []


def test_custom_invalid_target_does_not_pollute_builtin(_home, tmp_path):
    """同 key 自定义的非法目标逐条打标，内置分类的正常目标不受影响。"""
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "a.tmp").write_bytes(b"x")
    _write_config(_home, {
        "custom_rules": [
            {"key": "system_temp", "targets": [{"type": "delete_dir"}]},  # 缺 path，非法
            {"key": "system_temp", "targets": [{"type": "clear_dir", "path": str(cache)}]},
        ],
    })
    rules._CUSTOM_WARNED.clear()
    specs = {s["key"]: s for s in rules.get_all_category_specs()}
    marked = [t for t in specs["system_temp"]["targets"] if t.get("_invalid")]
    assert len(marked) == 1
    res = scanner.scan_spec(specs["system_temp"])
    assert any(str(cache) == str(t.path) for t in res.targets), "合法自定义目标仍生效"


def test_builtin_risk_distribution_unchanged():
    specs = rules._builtin_specs(deep=True)
    dist = {"safe": 0, "moderate": 0, "risky": 0}
    for s in specs:
        dist[s["risk"]] += 1
    assert dist == {"safe": 11, "moderate": 22, "risky": 7}
    assert len(specs) == 40


# ---------------------------------------------------------------------------
# B2 白名单清空根不得短路用户绝对保护
# ---------------------------------------------------------------------------
def test_user_absolute_protection_wins_under_clear_root(tmp_path, monkeypatch):
    windir = tmp_path / "Windows"
    temp = windir / "Temp"
    temp.mkdir(parents=True)
    monkeypatch.setenv("WINDIR", str(windir))
    keepme = temp / "keepme"
    keepme.mkdir()
    check = scanner.make_protect_check([str(keepme)])
    assert check(keepme / "user-data.bin") is True, "用户显式保护优先于白名单放行"
    assert check(temp / "normal-cache.tmp") is False, "普通缓存内容仍放行"
    assert check(temp / ".git") is True, "组件级保护不受影响"


# ---------------------------------------------------------------------------
# G sqlite URI 转义 / is_reparse_point 异常语义
# ---------------------------------------------------------------------------
def _make_db_with_freelist(db: Path) -> None:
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


@pytest.mark.parametrize("name", ["a#b.sqlite", "a b.sqlite", "a%b.sqlite"])
def test_sqlite_reclaimable_escapes_uri(tmp_path, name):
    # 注：? 是 Windows 非法文件名字符，实际不会出现；# / 空格 / % 合法且会破坏 URI。
    db = tmp_path / name
    _make_db_with_freelist(db)
    assert scanner._sqlite_reclaimable(db) > 0, f"文件名含特殊字符时估算不得静默失败: {name}"


def test_is_reparse_point_missing_is_false(tmp_path):
    assert scanner.is_reparse_point(tmp_path / "no-such") is False


def test_is_reparse_point_permission_error_conservative(tmp_path, monkeypatch):
    p = tmp_path / "x"
    p.write_bytes(b"x")
    monkeypatch.setattr(Path, "is_symlink", lambda self: False)

    def deny(path):
        raise PermissionError("no access")

    monkeypatch.setattr(scanner.os, "lstat", deny)
    assert scanner.is_reparse_point(p) is True, "无法判断时保守视为链接"


def test_vanished_file_target_still_vanished(tmp_path):
    t = Target(path=tmp_path / "gone.bin", kind=TargetKind.FILE,
               action=TargetAction.DELETE, category="t", size=10)
    from pc_cleaner.engine import delete_targets

    res = delete_targets([t], CleanMode.PERMANENT)
    assert res["vanished"] == 1
    assert res["failed"] == 0


# ---------------------------------------------------------------------------
# C1 health：幽灵设备差集 / TPM 并入 bundle / 异常项 key 契约
# ---------------------------------------------------------------------------
def test_phantom_bundle_counts_diff(monkeypatch):
    from pc_cleaner import health

    seen = {}

    def fake_ps_json(script, timeout=None):
        seen["script"] = script
        return {"phantom": 2, "av": [], "disks": []}

    monkeypatch.setattr(health, "_ps_json", fake_ps_json)
    health._collect_ps_bundle()
    script = seen["script"]
    # 必须同时枚举"全部设备"与"在线设备"并取差集，而不是把全部设备当幽灵
    assert "-PresentOnly:$false" in script
    assert "$all - $pres" in script


def test_phantom_unknown_when_unmeasurable(monkeypatch):
    from pc_cleaner import health

    item = health._check_phantom_devices({"phantom": -1})
    assert item.key == "phantom_devices"
    assert item.status == "unknown", "测不出就如实 unknown，不得拿全部设备数冒充"


@WINDOWS_ONLY
def test_tpm_reads_bundle_without_powershell(monkeypatch):
    from pc_cleaner import health

    monkeypatch.setattr(health, "_hklm_exists", lambda subkey: True)
    monkeypatch.setattr(
        health, "_run_powershell",
        lambda *a, **k: pytest.fail("TPM 不得再单独冷启动 PowerShell"),
    )
    item = health._check_tpm({"tpm": {"present": 1, "ready": 1, "enabled": 1}})
    assert item.key == "tpm"
    assert item.status == "ok"
    # bundle 无 tpm 数据（PS 失败）时也不得调 PowerShell，如实降级
    item2 = health._check_tpm({})
    assert item2.key == "tpm"
    assert item2.status == "unknown", "bundle 无数据时必须如实降级，不能仅凭服务键报 ok"


def test_collect_exception_keeps_real_key(monkeypatch):
    from pc_cleaner import health

    def boom():
        raise RuntimeError("probe failed")

    monkeypatch.setattr(health, "_check_firewall", boom)
    report = health.collect(fast=True)
    keys = [i.key for i in report.items]
    assert "firewall" in keys, "异常项必须保留真实 key，不得变成函数名/unknown"
    assert "_check_firewall" not in keys
    fw = next(i for i in report.items if i.key == "firewall")
    assert fw.status == "unknown"
    assert len(keys) == 16
    assert len(set(keys)) == 16


def test_collect_fast_marks_tpm_skipped():
    from pc_cleaner import health

    report = health.collect(fast=True)
    tpm = next(i for i in report.items if i.key == "tpm")
    assert tpm.status == "unknown"
    keys = [i.key for i in report.items]
    assert len(keys) == 16


# ---------------------------------------------------------------------------
# C2 盘型探测：网络盘/缺失根不做 exists I/O
# ---------------------------------------------------------------------------
@WINDOWS_ONLY
def test_lnk_remote_drive_not_probed(monkeypatch):
    from pc_cleaner import env, lnk

    monkeypatch.setattr(env, "remote_or_missing_drive", lambda drive: True)
    monkeypatch.setattr(
        lnk, "_path_exists",
        lambda p: pytest.fail(f"不应对网络盘发起 exists: {p}"),
    )
    assert lnk._volume_root_available("Z:\\Tools\\x.exe") is False


def test_lnk_unc_root_not_probed(monkeypatch):
    from pc_cleaner import lnk

    monkeypatch.setattr(
        lnk, "_path_exists",
        lambda p: pytest.fail(f"不应对 UNC 发起 exists: {p}"),
    )
    assert lnk._volume_root_available("\\\\server\\share\\x.exe") is False


@WINDOWS_ONLY
def test_lnk_classify_remote_drive_unavailable(monkeypatch):
    from pc_cleaner import env, lnk

    monkeypatch.setattr(env, "remote_or_missing_drive", lambda drive: True)
    monkeypatch.setattr(
        lnk, "_path_exists",
        lambda p: pytest.fail(f"不应对网络盘目标发起 exists: {p}"),
    )
    info = lnk.ShortcutInfo(path=Path("x.lnk"), targets=["Z:\\gone.exe"])
    verdict, _reason = lnk.classify(info)
    assert verdict == lnk.V_UNAVAILABLE, "网络盘目标不得判 BROKEN"


@WINDOWS_ONLY
def test_registry_remote_drive_not_residual(monkeypatch):
    from pc_cleaner import env, registry

    monkeypatch.setattr(env, "remote_or_missing_drive", lambda drive: True)
    monkeypatch.setattr(
        registry, "_path_exists",
        lambda p: pytest.fail(f"不应对网络盘发起 exists: {p}"),
    )
    assert registry._drive_available("Z:\\app\\x.exe") is False


# ---------------------------------------------------------------------------
# C3 lnk ANSI 解码：系统代码页优先，两处同一口径
# ---------------------------------------------------------------------------
def test_read_cstr_ansi_first(monkeypatch):
    from pc_cleaner import lnk

    monkeypatch.setattr(lnk, "_ansi_codepage", lambda: "cp936")
    raw = b"C:\\\xc2\xa0.txt\x00trailing"
    out = lnk._read_cstr(raw)
    expected = "C:\\" + b"\xc2\xa0".decode("cp936") + ".txt"
    assert out == expected
    assert out != raw.split(b"\x00")[0].decode("utf-8"), "不得先按 UTF-8 解出错误路径"


def test_first_ansi_string_same_order(monkeypatch):
    from pc_cleaner import lnk

    monkeypatch.setattr(lnk, "_ansi_codepage", lambda: "cp936")
    out = lnk._first_ansi_string(b"\xc2\xa0\x00rest")
    assert out == b"\xc2\xa0".decode("cp936")


# ---------------------------------------------------------------------------
# D proc：新鲜度 / 预解析 token / 长名折叠
# ---------------------------------------------------------------------------
@WINDOWS_ONLY
def test_snapshot_max_age_refresh(monkeypatch):
    from pc_cleaner import proc

    proc.clear_cache()
    calls = {"n": 0}

    def fake_snap():
        calls["n"] += 1
        return [{"pid": 1, "name": "x.exe", "exe": "C:/cache/x.exe", "cmdline": ""}]

    monkeypatch.setattr(proc, "_psutil", object())
    monkeypatch.setattr(proc, "_snapshot_via_psutil", fake_snap)
    proc.process_snapshot()
    proc.process_snapshot()
    assert calls["n"] == 1, "TTL 内应命中缓存"
    proc.process_snapshot(max_age=0.0)
    assert calls["n"] == 2, "max_age=0 必须强制刷新"
    proc.clear_cache()


def test_engine_in_use_check_is_fresh(monkeypatch):
    from pc_cleaner import engine, proc

    seen = {}

    def fake_uses(path, max_age=None):
        seen["max_age"] = max_age
        return []

    monkeypatch.setattr(proc, "check_process_use", fake_uses)
    engine._in_use_reason(Path("C:/cache"))
    assert seen["max_age"] is not None and seen["max_age"] <= 10.0, (
        "删除期占用检测必须用短新鲜度，不得沿用 60s 扫描缓存"
    )


@WINDOWS_ONLY
def test_cmdline_pretokenized_once(monkeypatch):
    from pc_cleaner import proc

    proc.clear_cache()
    monkeypatch.setattr(proc, "_psutil", object())
    monkeypatch.setattr(
        proc, "_snapshot_via_psutil",
        lambda: [{"pid": 5, "name": "node.exe", "exe": "",
                  "cmdline": '"C:/cache/tool.exe" --x'}],
    )
    monkeypatch.setattr(proc, "_open_file_owners", lambda *a, **k: [])
    snap = proc.process_snapshot()
    assert "_tokens" in snap[0], "快照应预解析 cmdline token"
    # 匹配阶段不得再重新 split
    monkeypatch.setattr(
        proc, "_split_windows_cmdline",
        lambda s: pytest.fail("匹配阶段不得重新解析 cmdline"),
    )
    users = proc.any_process_uses("C:/cache")
    assert users and "node.exe" in users[0]
    proc.clear_cache()


@WINDOWS_ONLY
def test_match_folds_short_names(monkeypatch):
    from pc_cleaner import proc

    proc.clear_cache()
    monkeypatch.setattr(proc, "_psutil", object())
    monkeypatch.setattr(
        proc, "_snapshot_via_psutil",
        lambda: [{"pid": 7, "name": "app.exe",
                  "exe": "C:/Users/ADMINI~1/cache/app.exe", "cmdline": ""}],
    )
    monkeypatch.setattr(proc, "_open_file_owners", lambda *a, **k: [])
    monkeypatch.setattr(
        proc, "_expand_long_path",
        lambda p: p.replace("admini~1", "administrator"),
    )
    users = proc.any_process_uses("C:/Users/Administrator/cache")
    assert users, "8.3 短名与长名必须能互相匹配"
    proc.clear_cache()


# ---------------------------------------------------------------------------
# E1 终端宽度 TTL / Unicode 能力判断
# ---------------------------------------------------------------------------
class _FakeTTY:
    """最小 TTY 替身（带 encoding）。"""

    encoding = "utf-8"

    def isatty(self):
        return True

    def write(self, s):
        return len(s)

    def flush(self):
        pass


def test_terminal_width_ttl_refresh(monkeypatch):
    from pc_cleaner import console

    clock = {"t": 100.0}
    width = {"w": 80}
    monkeypatch.setattr(console.time, "monotonic", lambda: clock["t"])
    monkeypatch.setattr(
        console.os, "get_terminal_size",
        lambda: os.terminal_size((width["w"], 24)),
    )
    console.reset_terminal_width()
    assert console.get_terminal_width() == 80
    clock["t"] += 0.5
    width["w"] = 120
    assert console.get_terminal_width() == 80, "TTL 内应命中缓存"
    clock["t"] += 0.6
    assert console.get_terminal_width() == 120, "TTL 过期必须重新查询"
    width["w"] = 100
    console.reset_terminal_width()
    assert console.get_terminal_width() == 100, "reset 后立即重新查询"


@pytest.mark.skipif(sys.platform != "win32", reason="控制台能力判断仅 Windows")
def test_supports_unicode_legacy_console(monkeypatch):
    from pc_cleaner import ui

    fake = _FakeTTY()
    monkeypatch.setattr(ui.sys, "stderr", fake)
    monkeypatch.delenv("WT_SESSION", raising=False)
    monkeypatch.delenv("ConEmuANSI", raising=False)
    monkeypatch.setattr(ui, "_console_output_cp", lambda: 936)
    monkeypatch.setattr(ui.console, "_ANSI", False)
    assert ui._supports_unicode(fake) is False, "老控制台（无 VT/非 65001）应回退 ASCII"
    monkeypatch.setattr(ui.console, "_ANSI", True)
    assert ui._supports_unicode(fake) is True, "VT 启用成功则支持 Unicode"


def test_menu_resets_width_each_round():
    src = (PROJECT_ROOT / "pc_cleaner" / "menu.py").read_text(encoding="utf-8")
    assert "reset_terminal_width()" in src, "菜单每轮应刷新终端宽度缓存"


# ---------------------------------------------------------------------------
# E2 MCP：scan 遵守禁用 / 清单上限 / jsonrpc 校验
# ---------------------------------------------------------------------------
def test_mcp_scan_respects_enabled_categories(_home, monkeypatch):
    from pc_cleaner import mcp

    _write_config(_home, {"enabled_categories": ["system_temp"]})
    seen = {}

    def fake_scan(specs, **kwargs):
        seen["keys"] = [s["key"] for s in specs]
        return []

    monkeypatch.setattr(mcp, "scan_all", fake_scan)
    mcp._tool_scan({}, False)
    assert seen["keys"] == ["system_temp"], "scan 不得泄露被禁用分类"


def test_manifest_cap_evicts_oldest(tmp_path, monkeypatch):
    from pc_cleaner import mcp
    from pc_cleaner.models import CategoryResult

    mcp._MANIFESTS.clear()
    t = Target(path=tmp_path / "a.bin", kind=TargetKind.FILE,
               action=TargetAction.DELETE, category="system_temp", size=1)
    monkeypatch.setattr(
        mcp, "_scan_categories",
        lambda cats, deep: ([CategoryResult(key="system_temp", label="t",
                                            risk="safe", targets=[t])], []),
    )
    tokens = []
    for _ in range(mcp.MAX_MANIFESTS + 1):
        payload = mcp._tool_preview_delete({"categories": ["system_temp"]}, False)
        tokens.append(payload["confirm_token"])
    assert len(mcp._MANIFESTS) == mcp.MAX_MANIFESTS
    assert tokens[0] not in mcp._MANIFESTS, "超限应淘汰最旧清单"
    assert tokens[-1] in mcp._MANIFESTS
    mcp._MANIFESTS.clear()


def test_jsonrpc_version_validated():
    from pc_cleaner import mcp

    resp = mcp.handle_message({"jsonrpc": "1.0", "id": 1, "method": "ping"})
    assert resp["error"]["code"] == -32600
    # 缺失 jsonrpc 字段暂容忍（兼容旧客户端）
    resp2 = mcp.handle_message({"id": 1, "method": "ping"})
    assert resp2["result"] == {}


# ---------------------------------------------------------------------------
# E3 只读 show-config / 入口门禁
# ---------------------------------------------------------------------------
def test_show_config_is_read_only(_home, capsys):
    from pc_cleaner.cli import main

    rc = main(["--show-config"])
    assert rc == 0
    assert not (_home / "pc_cleaner" / "config.json").exists(), (
        "--show-config 不得有写副作用"
    )


@WINDOWS_ONLY
def test_console_script_entry_is_gated():
    data = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    entry = data["project"]["scripts"]["pc-junk-cleaner"]
    assert entry == "pc_cleaner.__main__:main", "console-script 必须走版本/平台门禁"
    import pc_cleaner.__main__ as entry_mod

    assert callable(entry_mod.main)


# ---------------------------------------------------------------------------
# F 菜单反馈：非法 token / 区间回显 / 取消扫描文案
# ---------------------------------------------------------------------------
def test_parse_selection_warns_invalid_tokens():
    from pc_cleaner.menu import _parse_selection

    sel = _parse_selection("1,abc", 5)
    assert sel["indexes"] == {1}
    assert any("abc" in w for w in sel["warnings"])


def test_parse_selection_range_clamp_warning():
    from pc_cleaner.menu import _parse_selection

    sel = _parse_selection("1-99", 5)
    assert sel["indexes"] == {1, 2, 3, 4, 5}
    assert sel["warnings"], "越界区间必须回显展开结果"


def test_scan_progress_abort_no_summary():
    import io

    from pc_cleaner.ui import ScanProgressDisplay

    class _TTY(io.StringIO):
        encoding = "utf-8"

        def isatty(self):
            return True

    out = _TTY()
    p = ScanProgressDisplay(stream=out)
    p("系统临时文件", 1, 3)
    p.abort()
    assert "扫描完成" not in out.getvalue(), "取消扫描不得打印完成汇总"


def test_menu_help_all_text_mentions_risky():
    src = (PROJECT_ROOT / "pc_cleaner" / "menu.py").read_text(encoding="utf-8")
    assert "x 显示高风险时含高风险" in src, "all 帮助文案必须如实描述 x 开启时的行为"
