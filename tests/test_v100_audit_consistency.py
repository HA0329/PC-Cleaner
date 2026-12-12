"""v0.9.29 audit/result/history consistency regression tests."""

from __future__ import annotations

import json
from pathlib import Path

from pc_cleaner import cli, engine, history, mcp
from pc_cleaner.models import CategoryResult, CleanMode, Target, TargetAction, TargetKind
from pc_cleaner.service import EXIT_DELETE_FAILED, exit_code_for, status_for


def _target(path: Path, *, action: TargetAction = TargetAction.DELETE) -> Target:
    return Target(
        path=path,
        kind=TargetKind.DIR if path.is_dir() else TargetKind.FILE,
        action=action,
        category="system_temp",
        size=path.stat().st_size if path.is_file() else 0,
    )


def test_permanent_directory_delete_is_not_misreported_as_vanished(tmp_path: Path) -> None:
    root = tmp_path / "victim"
    root.mkdir()
    (root / "payload.bin").write_bytes(b"12345")
    target = _target(root)
    events: list[tuple] = []

    result = engine.delete_targets(
        [target], CleanMode.PERMANENT, audit=lambda *event: events.append(event)
    )

    assert not root.exists()
    assert result["deleted"] == 1
    assert result["failed"] == 0
    assert result["vanished"] == 0
    assert result["freed"] == 5
    assert len(events) == 1 and events[0][2] == "permanent"


def test_audit_callback_failure_does_not_turn_completed_delete_into_failure(
    tmp_path: Path,
) -> None:
    victim = tmp_path / "victim.bin"
    victim.write_bytes(b"payload")
    target = _target(victim)

    def broken_audit(*_args) -> None:
        raise OSError("audit disk unavailable")

    result = engine.delete_targets([target], CleanMode.PERMANENT, audit=broken_audit)

    assert not victim.exists()
    assert result["deleted"] == 1
    assert result["failed"] == 0
    assert result["vanished"] == 0


def test_execution_failure_emits_failed_audit_event(tmp_path: Path, monkeypatch) -> None:
    victim = tmp_path / "victim.bin"
    victim.write_bytes(b"payload")
    target = _target(victim)
    events: list[tuple] = []

    def fail_delete(*_args, **_kwargs):
        raise PermissionError("access denied")

    monkeypatch.setattr(engine, "_delete_path", fail_delete)
    result = engine.delete_targets(
        [target], CleanMode.PERMANENT, audit=lambda *event: events.append(event)
    )

    assert result["failed"] == 1
    assert result["deleted"] == 0
    assert len(events) == 1 and events[0][2] == "failed"
    assert victim.exists()


def test_empty_clear_target_is_audited_as_skipped(tmp_path: Path) -> None:
    empty = tmp_path / "empty-cache"
    empty.mkdir()
    target = _target(empty, action=TargetAction.CLEAR)
    events: list[tuple] = []

    result = engine.delete_targets(
        [target], CleanMode.PERMANENT, audit=lambda *event: events.append(event)
    )

    assert result["deleted"] == 0
    assert result["skipped"] == 1
    assert result["failed"] == 0
    assert len(events) == 1 and events[0][2] == "skipped"


def test_partial_clear_is_audited_and_remains_in_undo_targets(
    tmp_path: Path, monkeypatch
) -> None:
    root = tmp_path / "cache"
    root.mkdir()
    a = root / "a.dat"
    b = root / "b.dat"
    a.write_bytes(b"a" * 10)
    b.write_bytes(b"b" * 7)
    target = _target(root, action=TargetAction.CLEAR)
    monkeypatch.setattr(engine, "HAS_SEND2TRASH", True)

    def fake_send2trash(path: str) -> None:
        p = Path(path)
        if p.name == "b.dat":
            raise PermissionError("busy")
        p.unlink()

    monkeypatch.setattr(engine, "send2trash", type("Trash", (), {"send2trash": staticmethod(fake_send2trash)})())
    audited: list[tuple] = []
    monkeypatch.setattr(history, "record_deletion_audit", lambda *event: audited.append(event))
    audit, processed = history.make_deletion_audit_callback([target], enable_history=True)

    result = engine.delete_targets([target], CleanMode.RECYCLE, audit=audit)

    assert result["deleted"] == 1
    assert result["skipped"] == 1
    assert result["failed"] == 0
    assert not a.exists() and b.exists()
    assert len(audited) == 1 and audited[0][2] == "partial_recycle"
    assert processed == [{"path": str(root), "size": 10, "action": "clear"}]


def test_history_session_preserves_execution_counters() -> None:
    session = history.make_session(
        mode="recycle",
        deleted=2,
        failed=1,
        freed=123,
        recycled=456,
        skipped=3,
        skipped_in_use=4,
        vanished=5,
        interrupted=True,
        categories=["system_temp"],
        targets=[],
    )

    assert session["deleted"] == 2
    assert session["failed"] == 1
    assert session["recycled"] == 456
    assert session["skipped"] == 3
    assert session["skipped_in_use"] == 4
    assert session["vanished"] == 5
    assert session["interrupted"] is True


def test_partial_clear_drives_consistent_cli_status_and_exit_code() -> None:
    result = {"deleted": 1, "failed": 0, "skipped": 1, "skipped_in_use": 0}
    assert status_for(result) == "partial"
    assert exit_code_for(result) == EXIT_DELETE_FAILED
    # 纯粹因占用策略跳过或目标已消失，不等同于执行失败/部分清空。
    assert status_for({"failed": 0, "skipped_in_use": 1, "vanished": 1}) == "deleted"
    assert exit_code_for({"failed": 0, "skipped_in_use": 1, "vanished": 1}) == 0


def test_cli_json_delete_writes_audit_and_history(tmp_path: Path, monkeypatch, capsys) -> None:
    victim = tmp_path / "cli-target.bin"
    victim.write_bytes(b"payload")
    target = _target(victim)
    category = CategoryResult(key="system_temp", label="System Temp", risk="safe", targets=[target])

    monkeypatch.setattr(history, "history_path", lambda: tmp_path / "history.json")
    monkeypatch.setattr(history, "audit_path", lambda: tmp_path / "audit.log")
    monkeypatch.setattr(cli, "scan_all", lambda *args, **kwargs: [category])
    monkeypatch.setattr(cli, "is_admin", lambda: False)
    monkeypatch.setattr(cli, "is_elevated", lambda: False)
    monkeypatch.setattr(cli, "recycle_available", lambda: True)

    def fake_delete(targets, mode, **kwargs):
        kwargs["audit"](target.path, 7, "recycle", 0)
        return {
            "deleted": 1,
            "failed": 0,
            "skipped": 0,
            "skipped_in_use": 0,
            "vanished": 0,
            "freed": 0,
            "recycled": 7,
        }

    monkeypatch.setattr(cli, "delete_targets", fake_delete)
    args = cli._build_parser().parse_args(["--json", "--clean", "system_temp", "--yes"])
    exit_code = cli._json_stdout_mode(
        args,
        specs=[],
        cfg={"enable_history": True},
        mode=CleanMode.RECYCLE,
        excluded=set(),
    )

    payload = json.loads(capsys.readouterr().out)
    sessions = history.load_history()
    assert exit_code == 0
    assert payload["status"] == "deleted"
    assert len(sessions) == 1
    assert sessions[0]["note"] == "cli"
    assert sessions[0]["targets"][0]["path"] == str(victim)
    assert (tmp_path / "audit.log").exists()
    assert "mode=recycle" in (tmp_path / "audit.log").read_text(encoding="utf-8")


def test_mcp_reports_partial_clear_consistently(tmp_path: Path, monkeypatch) -> None:
    root = tmp_path / "cache"
    root.mkdir()
    target = _target(root, action=TargetAction.CLEAR)
    category = CategoryResult(key="system_temp", label="System Temp", risk="safe", targets=[target])
    monkeypatch.setattr(mcp, "_scan_categories", lambda cats, deep: ([category], []))
    monkeypatch.setattr(mcp, "load_config", lambda: {"enable_history": False})

    def fake_delete(targets, mode, **kwargs):
        kwargs["audit"](target.path, 10, "partial_recycle", 0)
        return {
            "deleted": 1,
            "failed": 0,
            "skipped": 1,
            "skipped_in_use": 0,
            "vanished": 0,
            "freed": 0,
            "recycled": 10,
        }

    monkeypatch.setattr(mcp, "delete_targets", fake_delete)

    def call(name: str, arguments: dict) -> dict:
        response = mcp.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            },
            allow_delete=True,
        )
        return response["result"]["structuredContent"]

    mcp._MANIFESTS.clear()
    token = call("preview_delete", {"categories": ["system_temp"], "mode": "recycle"})["confirm_token"]
    payload = call("delete", {"confirm_token": token})
    assert payload["ok"] is False
    assert payload["status"] == "partial"
    assert payload["result"]["skipped"] == 1
    mcp._MANIFESTS.clear()


def test_clear_directory_enumeration_error_is_reported_as_failure(
    tmp_path: Path, monkeypatch
) -> None:
    root = tmp_path / "cache"
    root.mkdir()
    original_iterdir = Path.iterdir

    def failing_iterdir(path: Path):
        if path == root:
            raise PermissionError("cannot enumerate cache")
        return original_iterdir(path)

    monkeypatch.setattr(Path, "iterdir", failing_iterdir)
    outcome = engine._clear_dir_content(
        root,
        CleanMode.PERMANENT,
        on_progress=lambda _path: None,
        recycle_fallback=False,
        is_protected=lambda _path: False,
    )

    assert outcome == (0, 1)


def test_cli_recycle_bin_failure_and_freed_bytes_are_in_history(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    monkeypatch.setattr(history, "history_path", lambda: tmp_path / "history.json")
    monkeypatch.setattr(history, "audit_path", lambda: tmp_path / "audit.log")
    monkeypatch.setattr(cli, "scan_all", lambda *args, **kwargs: [])
    monkeypatch.setattr(cli, "is_admin", lambda: False)
    monkeypatch.setattr(cli, "is_elevated", lambda: False)
    monkeypatch.setattr(cli, "recycle_available", lambda: True)
    monkeypatch.setattr(
        cli,
        "empty_recycle_bin",
        lambda: {"deleted": 1, "failed": 1, "freed": 99},
    )
    args = cli._build_parser().parse_args(
        ["--json", "--clean", "recycle_bin", "--yes", "--risky"]
    )

    exit_code = cli._json_stdout_mode(
        args,
        specs=[],
        cfg={"enable_history": True},
        mode=CleanMode.PERMANENT,
        excluded=set(),
    )

    payload = json.loads(capsys.readouterr().out)
    sessions = history.load_history()
    assert exit_code == EXIT_DELETE_FAILED
    assert payload["status"] == "partial"
    assert payload["action"]["freed_bytes"] == 99
    assert payload["action"]["failed"] == 1
    assert len(sessions) == 1
    assert sessions[0]["freed"] == 99
    assert sessions[0]["failed"] == 1
    assert sessions[0]["categories"] == ["recycle_bin"]
    audit_text = (tmp_path / "audit.log").read_text(encoding="utf-8")
    assert "mode=empty_recycle_bin_failed" in audit_text
    assert "$Recycle.Bin" in audit_text
