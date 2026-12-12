"""v0.9.20 质量回归：危险删除分支的真实统计与命令层覆盖。

只针对 Windows 工具的语义，但用例本身可在 Linux 上安全运行（全部使用
``tmp_path``，不触碰真实系统目录）。重点覆盖过去最容易被“看起来成功”
掩盖的分支：

1. 回收站失败回退永久删除时，必须按实际模式计入 ``freed``，不能谎报 ``recycled``；
2. CLEAR 目标在删除前消失 / 目录为空时，不能计为 ``deleted``；
3. 缓存目录里嵌套 ``.git`` 时，只清理安全子项，受保护子树必须保留；
4. 目录内出现符号链接 / junction 时，整树拒绝，``--shred`` 不得跟随链接覆写外部文件；
5. ``_dir_size_now`` 不得把链接目标算进可释放空间；
6. 配置导入导出、规则校验、扫描导出等命令分支可用。
"""

from __future__ import annotations

import json
import shutil
import sys
import types
from pathlib import Path

import pytest
from pc_cleaner import commands, engine
from pc_cleaner.models import (
    CategoryResult,
    CleanMode,
    Target,
    TargetAction,
    TargetKind,
)
from pc_cleaner.scanner import make_protect_check


def _target(path: Path, action: TargetAction, kind: TargetKind, size: int = 0) -> Target:
    return Target(
        path=path,
        kind=kind,
        action=action,
        category="demo",
        size=size,
        file_count=1,
    )


def test_recycle_fallback_reports_permanent_not_recycled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """回收站失败回退永久删除：文件确实没了，就不能再报“回收站 100 字节”。"""
    path = tmp_path / "fallback.bin"
    path.write_bytes(b"x" * 100)

    def fail(_: str) -> None:
        raise OSError("recycle unavailable")

    monkeypatch.setattr(engine, "HAS_SEND2TRASH", True)
    monkeypatch.setattr(engine, "send2trash", types.SimpleNamespace(send2trash=fail))

    audit: list[tuple[Path, int, str, int]] = []
    result = engine.delete_targets(
        [_target(path, TargetAction.DELETE, TargetKind.FILE, 100)],
        CleanMode.RECYCLE,
        recycle_fallback=True,
        audit=lambda p, s, m, f: audit.append((p, s, m, f)),
    )

    assert result["deleted"] == 1
    assert result["recycled"] == 0, "永久删除不能计入 recycled"
    assert result["freed"] == 100, "实际释放量应按删除前后差计算"
    assert not path.exists()
    assert audit and audit[0][2] == "permanent"


def test_recycle_fallback_disabled_keeps_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """未开启回退时，回收站失败必须保留原文件并计入 failed。"""
    path = tmp_path / "keep.bin"
    path.write_bytes(b"x" * 10)

    def fail(_: str) -> None:
        raise OSError("recycle unavailable")

    monkeypatch.setattr(engine, "HAS_SEND2TRASH", True)
    monkeypatch.setattr(engine, "send2trash", types.SimpleNamespace(send2trash=fail))

    result = engine.delete_targets(
        [_target(path, TargetAction.DELETE, TargetKind.FILE, 10)],
        CleanMode.RECYCLE,
        recycle_fallback=False,
    )

    assert result["failed"] == 1
    assert result["deleted"] == 0
    assert path.exists(), "未允许回退时绝不能永久删除"


def test_clear_target_vanished_is_not_counted_as_deleted(tmp_path: Path) -> None:
    """扫描后被外部删掉的 CLEAR 目标应记 vanished，而不是 deleted。"""
    cache = tmp_path / "cache"
    cache.mkdir()
    shutil.rmtree(cache)

    result = engine.delete_targets(
        [_target(cache, TargetAction.CLEAR, TargetKind.DIR)],
        CleanMode.PERMANENT,
    )

    assert result["vanished"] == 1
    assert result["deleted"] == 0


def test_clear_empty_dir_is_skipped_not_deleted(tmp_path: Path) -> None:
    """空目录没有任何子项可清，不能报“清理成功”。"""
    cache = tmp_path / "empty-cache"
    cache.mkdir()

    result = engine.delete_targets(
        [_target(cache, TargetAction.CLEAR, TargetKind.DIR)],
        CleanMode.PERMANENT,
    )

    assert result["skipped"] == 1
    assert result["deleted"] == 0
    assert cache.exists(), "CLEAR 必须保留目录本身"


def test_clear_keeps_nested_git_subtree(tmp_path: Path) -> None:
    """缓存目录里嵌套 .git：只删安全子项，受保护子树必须保留。"""
    cache = tmp_path / "cache"
    project = cache / "SomeProject"
    git_dir = project / ".git"
    git_dir.mkdir(parents=True)
    (git_dir / "config").write_text("[core]\n", encoding="utf-8")
    (project / "data.bin").write_bytes(b"d" * 32)
    (cache / "keep.tmp").write_bytes(b"k" * 8)

    result = engine.delete_targets(
        [_target(cache, TargetAction.CLEAR, TargetKind.DIR)],
        CleanMode.PERMANENT,
    )

    assert (git_dir / "config").exists(), ".git 子树不能被缓存清理连带删除"
    assert project.exists()
    assert not (cache / "keep.tmp").exists(), "普通缓存子项仍应被清理"
    assert result["deleted"] == 1
    assert result["skipped"] == 1


def test_delete_dir_with_symlink_is_rejected_before_shred(tmp_path: Path) -> None:
    """目录内含符号链接 / junction 时整树拒绝，shred 不得进入链接目标。"""
    outside = tmp_path / "outside"
    outside.mkdir()
    secret = outside / "secret.txt"
    secret.write_bytes(b"SECRET-DATA" * 4)

    cache = tmp_path / "cache-link"
    cache.mkdir()
    (cache / "ordinary.tmp").write_bytes(b"a" * 16)
    (cache / "link").symlink_to(outside, target_is_directory=True)

    result = engine.delete_targets(
        [_target(cache, TargetAction.DELETE, TargetKind.DIR)],
        CleanMode.PERMANENT,
        shred=True,
    )

    assert result["failed"] == 1
    assert result["deleted"] == 0
    assert cache.exists(), "发现链接时应整树拒绝，避免半清空"
    assert secret.read_bytes() == b"SECRET-DATA" * 4, "链接目标绝不能被覆写"


def test_iter_files_no_links_skips_symlink(tmp_path: Path) -> None:
    """shred 的预扫描列表不得包含符号链接指向的外部文件。"""
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"OUTSIDE")
    cache = tmp_path / "cache-iter"
    cache.mkdir()
    real = cache / "real.bin"
    real.write_bytes(b"REAL")
    (cache / "link.bin").symlink_to(outside)

    files = engine._iter_files_no_links(cache)

    assert real in files
    assert outside not in files
    assert all(not p.is_symlink() for p in files)


def test_dir_size_ignores_symlink_target(tmp_path: Path) -> None:
    """目录体积不能把链接指向的外部数据算进来，否则释放量虚高。"""
    outside = tmp_path / "big.bin"
    outside.write_bytes(b"x" * 4096)
    cache = tmp_path / "cache-size"
    cache.mkdir()
    (cache / "small.bin").write_bytes(b"y" * 10)
    (cache / "link.bin").symlink_to(outside)

    assert engine._dir_size_now(cache) == 10


def test_shred_file_receives_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """--shred-passes 必须真正传到覆写函数，而不是只改提示文案。"""
    path = tmp_path / "shred.bin"
    path.write_bytes(b"z" * 32)
    calls: list[tuple[Path, int]] = []

    def fake_shred(p: Path, *, passes: int = 1) -> None:
        calls.append((p, passes))
        p.write_bytes(b"\0" * 32)

    monkeypatch.setattr(engine, "_shred_file", fake_shred)

    mode = engine._delete_path(
        path,
        CleanMode.PERMANENT,
        is_dir=False,
        recycle_fallback=False,
        is_protected=make_protect_check(),
        shred=True,
        shred_passes=3,
    )

    assert mode is CleanMode.PERMANENT
    assert calls == [(path.resolve(), 3)]
    assert not path.exists()


def test_export_and_import_config_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PC_CLEANER_HOME", str(tmp_path / "home"))
    out = tmp_path / "config-export.json"

    assert commands._cmd_export_config(str(out)) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["preview_lines"] == 12

    assert commands._cmd_import_config(str(out)) == 0


def test_import_config_rejects_non_object(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PC_CLEANER_HOME", str(tmp_path / "home"))
    path = tmp_path / "bad.json"
    path.write_text("[]", encoding="utf-8")

    assert commands._cmd_import_config(str(path)) == 1


def test_validate_rules_and_show_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("PC_CLEANER_HOME", str(tmp_path / "home"))

    assert commands._cmd_validate_rules() == 0
    assert "规则校验通过" in capsys.readouterr().out

    assert commands._cmd_show_rules() == 0
    assert "内置清理规则" in capsys.readouterr().out


def test_export_scan_writes_json(tmp_path: Path) -> None:
    path = tmp_path / "scan.json"
    target = _target(tmp_path / "x.tmp", TargetAction.DELETE, TargetKind.FILE, 5)
    result = CategoryResult(
        key="demo",
        label="演示",
        targets=[target],
        risk="safe",
    )

    assert commands._cmd_export_scan([result], str(path)) == 0
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["total_targets"] == 1
    assert data["categories"][0]["key"] == "demo"
    assert data["categories"][0]["targets"][0]["action"] == "delete"


def test_history_empty_branch(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(commands, "load_history", lambda: [])
    assert commands._cmd_history() == 0
    assert "暂无清理历史" in capsys.readouterr().out


def test_recycle_unavailable_rejects_whole_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """回收站不可用时整批拒绝，不能静默降级为永久删除。"""
    path = tmp_path / "keep-me.bin"
    path.write_bytes(b"x" * 12)
    monkeypatch.setattr(engine, "HAS_SEND2TRASH", False)

    result = engine.delete_targets(
        [_target(path, TargetAction.DELETE, TargetKind.FILE, 12)],
        CleanMode.RECYCLE,
    )

    assert result["recycle_unavailable"] is True
    assert result["failed"] == 1
    assert result["deleted"] == 0
    assert path.exists()


def test_skip_if_in_use_skips_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """规则声明 skip_if_in_use 且进程占用时，整个目标跳过。"""
    path = tmp_path / "locked.bin"
    path.write_bytes(b"x" * 8)
    target = _target(path, TargetAction.DELETE, TargetKind.FILE, 8)
    target.skip_if_in_use = True
    monkeypatch.setattr(engine, "_in_use_reason", lambda _: "chrome.exe")

    result = engine.delete_targets([target], CleanMode.PERMANENT)

    assert result["skipped_in_use"] == 1
    assert result["deleted"] == 0
    assert path.exists()


def test_partial_if_in_use_clears_unlocked_children(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """缓存目录被占用时只清理未锁定子项，不整目标跳过。"""
    cache = tmp_path / "cache-in-use"
    cache.mkdir()
    (cache / "a.tmp").write_bytes(b"a" * 10)
    target = _target(cache, TargetAction.CLEAR, TargetKind.DIR)
    target.skip_if_in_use = True
    target.partial_if_in_use = True
    monkeypatch.setattr(engine, "_in_use_reason", lambda _: "chrome.exe")

    result = engine.delete_targets([target], CleanMode.PERMANENT)

    assert result["deleted"] == 1
    assert result["skipped_in_use"] == 0
    assert not (cache / "a.tmp").exists()
    assert cache.exists()


def test_compact_action_reports_freed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """COMPACT 只压缩不删除，释放量按 VACUUM 返回值统计。"""
    db = tmp_path / "cookies.sqlite"
    db.write_bytes(b"SQLite format 3\0")
    monkeypatch.setattr(engine, "compact_database", lambda _: 42)

    result = engine.delete_targets(
        [_target(db, TargetAction.COMPACT, TargetKind.FILE, 100)],
        CleanMode.PERMANENT,
    )

    assert result["deleted"] == 1
    assert result["freed"] == 42
    assert db.exists(), "COMPACT 不得删除数据库文件"


def test_clear_children_recycled_are_counted_as_recycled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CLEAR 子项成功进回收站时，计入 recycled 而不是 freed。"""
    cache = tmp_path / "cache-recycle"
    cache.mkdir()
    (cache / "a.tmp").write_bytes(b"a" * 64)
    monkeypatch.setattr(engine, "HAS_SEND2TRASH", True)
    # 不依赖真实回收站：只要 send2trash 成功返回，就应按 recycle 统计。
    monkeypatch.setattr(engine, "send2trash", types.SimpleNamespace(send2trash=lambda _: None))

    result = engine.delete_targets(
        [_target(cache, TargetAction.CLEAR, TargetKind.DIR)],
        CleanMode.RECYCLE,
    )

    assert result["deleted"] == 1
    assert result["recycled"] == 64
    assert result["freed"] == 0
    assert (cache / "a.tmp").exists(), "测试环境里 send2trash 是真实调用，文件仍在"


def test_clear_all_children_are_symlinks_is_skipped(tmp_path: Path) -> None:
    """目录里只有链接时，没有任何可清理子项，不能报成功。"""
    outside = tmp_path / "outside-dir"
    outside.mkdir()
    (outside / "data.bin").write_bytes(b"d" * 16)
    cache = tmp_path / "cache-links-only"
    cache.mkdir()
    (cache / "link").symlink_to(outside, target_is_directory=True)

    result = engine.delete_targets(
        [_target(cache, TargetAction.CLEAR, TargetKind.DIR)],
        CleanMode.PERMANENT,
    )

    assert result["skipped"] == 1
    assert result["deleted"] == 0
    assert (outside / "data.bin").exists()


def test_path_size_now_handles_file_dir_and_missing(tmp_path: Path) -> None:
    file = tmp_path / "f.bin"
    file.write_bytes(b"x" * 7)
    folder = tmp_path / "folder"
    folder.mkdir()
    (folder / "a.bin").write_bytes(b"y" * 3)

    assert engine._path_size_now(file) == 7
    assert engine._path_size_now(folder) == 3
    assert engine._path_size_now(tmp_path / "missing") == 0


def test_non_windows_recycle_and_restore_are_noops() -> None:
    """非 Windows 上清空回收站/恢复只返回空结果，不做任何事。"""
    if sys.platform == "win32":  # pragma: no cover - Windows CI 不会走这里
        pytest.skip("仅在非 Windows 上验证 no-op 分支")
    assert engine.empty_recycle_bin() == {"deleted": 0, "failed": 0, "freed": 0}
    assert engine.restore_paths([r"C:\x"])["restored"] == []
    assert engine.restore_paths([r"C:\x"])["skipped"]


def test_compact_database_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(PermissionError):
        engine.compact_database(tmp_path / "missing.sqlite")


def test_shred_failure_keeps_single_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """单文件覆写失败时必须保留文件，不能退化成普通永久删除。"""
    path = tmp_path / "secret.bin"
    original = b"sensitive-data" * 8
    path.write_bytes(original)

    def fail_shred(_: Path, *, passes: int = 1) -> None:
        raise OSError("simulated overwrite failure")

    monkeypatch.setattr(engine, "_shred_file", fail_shred)
    result = engine.delete_targets(
        [_target(path, TargetAction.DELETE, TargetKind.FILE, len(original))],
        CleanMode.PERMANENT,
        shred=True,
    )

    assert result["failed"] == 1
    assert result["deleted"] == 0
    assert path.read_bytes() == original


def test_shred_failure_keeps_entire_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """目录中任一文件覆写失败，整棵目录都不得进入 rmtree。"""
    root = tmp_path / "cache"
    root.mkdir()
    first = root / "a.bin"
    second = root / "b.bin"
    first.write_bytes(b"A" * 32)
    second.write_bytes(b"B" * 32)
    calls: list[Path] = []

    def fail_on_second(path: Path, *, passes: int = 1) -> None:
        calls.append(path)
        if len(calls) == 2:
            raise OSError("simulated overwrite failure")
        path.write_bytes(b"\0" * path.stat().st_size)

    monkeypatch.setattr(engine, "_shred_file", fail_on_second)
    result = engine.delete_targets(
        [_target(root, TargetAction.DELETE, TargetKind.DIR)],
        CleanMode.PERMANENT,
        shred=True,
    )

    assert result["failed"] == 1
    assert result["deleted"] == 0
    assert root.is_dir()
    assert first.exists() and second.exists()
    assert len(calls) == 2


def test_shred_fsync_failure_is_not_suppressed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """fsync 失败必须向调用方报告，不能假报覆写完成。"""
    path = tmp_path / "fsync.bin"
    path.write_bytes(b"X" * 64)

    def fail_fsync(_: int) -> None:
        raise OSError("simulated fsync failure")

    monkeypatch.setattr(engine.os, "fsync", fail_fsync)
    with pytest.raises(OSError, match="fsync failure"):
        engine._shred_file(path)
    assert path.exists()


def test_shred_retries_partial_os_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """os.write 发生短写时必须补齐当前块，不能误判整块已覆写。"""
    path = tmp_path / "partial-write.bin"
    path.write_bytes(b"X" * 128)
    real_write = engine.os.write
    write_sizes: list[int] = []

    def short_write(fd: int, data: bytes) -> int:
        piece = data[: max(1, len(data) // 2)]
        write_sizes.append(len(piece))
        return real_write(fd, piece)

    monkeypatch.setattr(engine.os, "write", short_write)
    engine._shred_file(path)

    assert len(write_sizes) >= 2
    assert path.stat().st_size == 128
    assert path.read_bytes() != b"X" * 128
