"""v0.9.21 规则可信度回归：证据链、风险闸门、错路径与审计文档。

这些测试只读 rules.json / CATEGORY_META，不执行删除，因此可在 Linux 上运行；
Windows CI 会跑同一套静态契约。
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from pc_cleaner.rules import (
    CATEGORY_META,
    get_all_category_specs,
    load_rule_sources,
    trust_summary,
    validate_rule_trust,
    validate_rules,
)

ROOT = Path(__file__).resolve().parents[1]


def _specs():
    return get_all_category_specs(merge_custom=False, deep=True)


def _by_key():
    return {s["key"]: s for s in _specs()}


def test_counts_and_trust_are_complete() -> None:
    specs = _specs()
    assert len(specs) == 41
    assert sum(len(s["targets"]) for s in specs) == 441
    assert sum(1 for s in specs for t in s["targets"] if t.get("deep_only")) == 37
    assert validate_rules(specs) == []
    assert validate_rule_trust(specs) == []
    summary = trust_summary(specs)
    assert summary["trusted_categories"] == 41
    assert summary["documented_targets"] == 441
    assert summary["low_confidence"] == [
        "downloads",
        "forensic_logs",
        "extreme_stealth",
        "virtualization_caches",
        "remote_desktop_caches",
        "app_caches_extra",
        "ai_app_caches",
    ]


def test_sources_resolve_and_have_urls() -> None:
    sources = load_rule_sources()
    assert set(sources) == {
        "local-observation",
        "bleachbit",
        "dism-plus-plus",
        "microsoft-learn",
        "mozilla-support",
        "opera-support",
        "zoom-support",
        "vmware-support",
        "docker-docs",
        "todesk-support",
        "sunlogin-support",
        "anydesk-support",
        "teamviewer-support",
        "microsoft-iis",
        "slack-support",
        "discord-support",
        "microsoft-store-support",
        "onedrive-support",
        "microsoft-teams-support",
        "notion-support",
        "obsidian-support",
        "signal-support",
        "poetry-docs",
        "microsoft-delivery-optimization",
        "jetbrains-ide-docs",
        "android-developers",
        "unity-upm-docs",
        "feishu-support",
        "wps-support",
        "dsh-desktop-docs",
        "node-gyp-docs",
    }
    for sid, src in sources.items():
        assert src["name"]
        assert src["kind"] in {
            "local-observation",
            "upstream-rule",
            "vendor-doc",
        }
        if sid != "local-observation":
            assert str(src["url"]).startswith("https://")


def test_forensic_logs_are_isolated() -> None:
    by_key = _by_key()
    forensic = by_key["forensic_logs"]
    assert forensic["risk"] == "risky"
    assert forensic["require_admin"] is True
    assert forensic["all_excluded"] is True
    assert len(forensic["targets"]) == 3
    assert all(t.get("why") for t in forensic["targets"])
    evtx = [
        (s["key"], t)
        for s in _specs()
        for t in s["targets"]
        if t.get("pattern") in ("*.evtx", "Archive-*.evtx")
    ]
    assert evtx and all(key == "forensic_logs" for key, _ in evtx)


def test_cloud_reauth_is_not_safe() -> None:
    by_key = _by_key()
    reauth = by_key["cloud_reauth"]
    assert reauth["risk"] == "moderate"
    assert reauth["all_excluded"] is True
    assert len(reauth["targets"]) == 1
    assert "FileCoAuth" in reauth["targets"][0]["path"]
    assert all(
        "FileCoAuth" not in str(t.get("path", ""))
        for key, s in by_key.items()
        if key != "cloud_reauth"
        for t in s["targets"]
    )


def test_confirmed_browser_paths_are_fixed() -> None:
    by_key = _by_key()
    firefox = [t for t in by_key["web_cache"]["targets"] if "Firefox" in t["label"]]
    assert len(firefox) == 1
    assert firefox[0]["base"] == "%LOCALAPPDATA%/Mozilla/Firefox/Profiles"
    opera = [t for t in by_key["web_cache"]["targets"] if "Opera" in t["label"]]
    assert len(opera) == 2
    assert all(t["base"] == "%LOCALAPPDATA%/Opera Software/Opera Stable" for t in opera)
    assert all("**/" in t["pattern"] for t in opera)
    zoom = [t for t in by_key["comm_caches"]["targets"] if "Zoom" in t["label"]]
    assert len(zoom) == 1
    assert "%APPDATA%/Zoom/data" in zoom[0]["paths"]


def test_all_excluded_and_recent_docs_are_moved() -> None:
    by_key = _by_key()
    for key in (
        "dev_caches",
        "usage_traces",
        "forensic_logs",
        "cloud_reauth",
        "downloads_installers",
        "downloads_extracted",
        "rdp_legacy_cache",
    ):
        assert by_key[key].get("all_excluded") is True, key
    recent_in_system_temp = [
        t for t in by_key["system_temp"]["targets"] if "Recent" in str(t)
    ]
    assert not recent_in_system_temp
    assert any(
        "Recent" in str(t) for t in by_key["usage_traces"]["targets"]
    )


def test_category_meta_matches_json() -> None:
    data = json.loads((ROOT / "pc_cleaner" / "rules.json").read_text(encoding="utf-8"))
    for cat in data["categories"]:
        meta = CATEGORY_META.get(cat["key"])
        assert meta is not None, cat["key"]
        assert meta["risk"] == cat["risk"], cat["key"]


def test_duplicate_targets_are_declared() -> None:
    def norm(value) -> str:
        return str(value or "").replace("\\", "/").strip().lower()

    def signature(target: dict):
        return (
            target.get("type"),
            norm(target.get("path")),
            tuple(norm(x) for x in target.get("paths", []) or []),
            norm(target.get("base")),
            tuple(norm(x) for x in target.get("bases", []) or []),
            norm(target.get("pattern")),
            norm(target.get("action")),
            target.get("older_than_days"),
            target.get("min_size_mb"),
            bool(target.get("require_extracted_sibling")),
            tuple(target.get("names", []) or []),
        )

    groups = defaultdict(list)
    for cat in _specs():
        for target in cat["targets"]:
            groups[signature(target)].append((cat["key"], target))
    for items in groups.values():
        if len(items) < 2:
            continue
        # 重复可以存在（跨分类兼容），但至少有一个条目必须显式登记 overlap。
        assert any(target.get("overlap") for _key, target in items), items


def test_rules_audit_doc_is_current() -> None:
    doc = ROOT / "docs" / "rules-audit.md"
    assert doc.exists()
    text = doc.read_text(encoding="utf-8")
    assert "分类 | 41" in text
    assert "目标 | 441" in text
    assert "forensic_logs" in text
    proc = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "audit_rules.py"), "--check"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
