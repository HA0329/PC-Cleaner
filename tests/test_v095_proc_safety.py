"""v0.9.29 进程占用检测失败关闭回归测试。"""
from __future__ import annotations

from pathlib import Path

from pc_cleaner import engine, proc
from pc_cleaner.models import CleanMode, Target, TargetAction, TargetKind


def test_process_use_distinguishes_backend_failure_from_empty_snapshot(monkeypatch):
    proc.clear_cache()
    monkeypatch.setattr(proc.sys, "platform", "win32")
    monkeypatch.setattr(proc, "_psutil", object())

    def broken_snapshot():
        raise OSError("access denied")

    monkeypatch.setattr(proc, "_snapshot_via_psutil", broken_snapshot)
    monkeypatch.setattr(proc, "_run_powershell", lambda _encoding: "")
    assert proc.check_process_use(r"C:\\cache") is None
    # 兼容旧调用方：旧接口仍返回 []，安全引擎改用三态接口。
    assert proc.any_process_uses(r"C:\\cache") == []
    proc.clear_cache()


def test_successful_empty_snapshot_means_confirmed_not_in_use(monkeypatch):
    proc.clear_cache()
    monkeypatch.setattr(proc.sys, "platform", "win32")
    monkeypatch.setattr(proc, "_psutil", object())
    monkeypatch.setattr(proc, "_snapshot_via_psutil", lambda: [])
    monkeypatch.setattr(proc, "_open_file_owners", lambda *a, **k: [])
    assert proc.check_process_use(r"C:\\cache") == []
    proc.clear_cache()


def test_unknown_process_use_skips_even_partial_clear(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    cache.mkdir()
    child = cache / "active.tmp"
    child.write_text("keep", encoding="utf-8")
    target = Target(
        path=cache,
        kind=TargetKind.DIR,
        action=TargetAction.CLEAR,
        category="test",
        size=4,
        file_count=1,
        skip_if_in_use=True,
        partial_if_in_use=True,
    )
    monkeypatch.setattr(proc, "check_process_use", lambda *a, **k: None)

    result = engine.delete_targets([target], CleanMode.PERMANENT)

    assert child.exists(), "无法确认占用状态时，不得利用 partial_if_in_use 继续清理"
    assert result["deleted"] == 0
    assert result["skipped_in_use"] == 1


def test_in_use_reason_reports_unknown_state(monkeypatch):
    monkeypatch.setattr(proc, "check_process_use", lambda *a, **k: None)
    reason = engine._in_use_reason(Path("C:/cache"))
    assert reason.startswith("无法确认进程占用状态")
