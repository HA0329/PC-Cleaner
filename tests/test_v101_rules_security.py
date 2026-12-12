"""v0.9.29 rule/scanner path-boundary regression tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pc_cleaner import rules, scanner


def _make_dir_link(link: Path, target: Path) -> None:
    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"当前环境不允许创建目录符号链接: {exc}")


def test_glob_dirs_does_not_follow_symlink_in_intermediate_component(tmp_path: Path) -> None:
    base = tmp_path / "base"
    outside = tmp_path / "outside"
    base.mkdir()
    cache = outside / "Cache"
    cache.mkdir(parents=True)
    (cache / "payload.bin").write_bytes(b"outside-user-data")
    _make_dir_link(base / "redirect", outside)

    targets = scanner._scan_glob_dirs(
        {"base": str(base), "pattern": "*/Cache", "action": "delete"},
        "custom",
        scanner.make_protect_check(),
    )

    assert targets == []
    assert (cache / "payload.bin").read_bytes() == b"outside-user-data"


def test_glob_files_does_not_follow_symlink_in_intermediate_component(tmp_path: Path) -> None:
    base = tmp_path / "base"
    outside = tmp_path / "outside"
    base.mkdir()
    outside.mkdir()
    victim = outside / "private.tmp"
    victim.write_bytes(b"keep")
    _make_dir_link(base / "redirect", outside)

    targets = scanner._scan_glob_files(
        {"base": str(base), "pattern": "*/private.tmp"},
        "custom",
        scanner.make_protect_check(),
    )

    assert targets == []
    assert victim.read_bytes() == b"keep"


@pytest.mark.parametrize("pattern", ["../Documents/*", "../../*", r"..\\Desktop\\*"])
def test_rule_validation_rejects_glob_parent_traversal(pattern: str) -> None:
    report = rules.validate_rules([
        {
            "key": "unsafe_glob",
            "label": "unsafe",
            "risk": "risky",
            "targets": [{
                "type": "glob_files",
                "base": "%LOCALAPPDATA%/Cache",
                "pattern": pattern,
            }],
        }
    ])

    assert any("不得使用绝对路径" in error for error in report)


def test_safe_glob_runtime_boundary_blocks_parent_traversal(tmp_path: Path) -> None:
    base = tmp_path / "base"
    outside = tmp_path / "outside"
    base.mkdir()
    outside.mkdir()
    victim = outside / "victim.tmp"
    victim.write_text("keep", encoding="utf-8")

    targets = scanner._scan_glob_files(
        {"base": str(base), "pattern": "../outside/*.tmp"},
        "custom",
        scanner.make_protect_check(),
    )

    assert targets == []
    assert victim.read_text(encoding="utf-8") == "keep"


def test_validate_rules_handles_unhashable_risk_and_target_type() -> None:
    report = rules.validate_rules([
        {"key": "bad_risk", "label": "bad", "risk": [], "targets": [
            {"type": [], "path": "/tmp"},
        ]},
    ])

    assert any("非法 risk" in error for error in report)
    assert any("非法 type" in error for error in report)


def test_malformed_custom_targets_are_reported_not_silently_discarded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv("PC_CLEANER_HOME", str(home))
    config_dir = home / "pc_cleaner"
    config_dir.mkdir(parents=True)
    (config_dir / "config.json").write_text(
        json.dumps({"custom_rules": [{"key": "bad_custom", "targets": "not-a-list"}]}),
        encoding="utf-8",
    )

    rules._CUSTOM_WARNED.clear()
    specs = rules.get_all_category_specs()
    bad = next(spec for spec in specs if spec["key"] == "bad_custom")

    assert bad.get("_invalid") is True
    assert any("targets 为空或非列表" in error for error in rules.validate_rules([bad]))
    assert scanner.scan_spec(bad).targets == []


def test_non_object_custom_target_does_not_crash_scanner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv("PC_CLEANER_HOME", str(home))
    config_dir = home / "pc_cleaner"
    config_dir.mkdir(parents=True)
    (config_dir / "config.json").write_text(
        json.dumps({"custom_rules": [{
            "key": "bad_custom",
            "targets": [{"type": "clear_dir", "path": str(tmp_path)}, "oops"],
        }]}),
        encoding="utf-8",
    )

    rules._CUSTOM_WARNED.clear()
    specs = rules.get_all_category_specs()
    bad = next(spec for spec in specs if spec["key"] == "bad_custom")

    assert bad.get("_invalid") is True
    assert scanner.scan_spec(bad).targets == []
