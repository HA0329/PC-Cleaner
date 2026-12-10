"""v0.9.22：虚拟化/远控/系统日志扩展的静态守门测试。"""

from __future__ import annotations

import json
from pathlib import Path

from pc_cleaner.rules import CATEGORY_GROUPS, GROUP_LABELS

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "pc_cleaner" / "rules.json"


def _data() -> dict:
    return json.loads(RULES.read_text(encoding="utf-8"))


def _category(key: str) -> dict:
    return next(c for c in _data()["categories"] if c["key"] == key)


def test_expansion_counts() -> None:
    data = _data()
    assert len(data["categories"]) == 40
    assert sum(len(c["targets"]) for c in data["categories"]) == 390


def test_new_categories_are_opt_in_and_low_confidence() -> None:
    for key in ("virtualization_caches", "remote_desktop_caches"):
        category = _category(key)
        assert category["risk"] == "moderate"
        assert category["require_admin"] is True
        assert category["all_excluded"] is True
        assert category["trust"]["confidence"] == "low"
        assert category["note"]
        assert category["trust"]["rationale"]


def test_new_paths_do_not_target_vm_disks_or_credentials() -> None:
    paths = []
    for key in ("virtualization_caches", "remote_desktop_caches"):
        for target in _category(key)["targets"]:
            paths.append(str(target.get("path", "")))
            paths.append(str(target.get("base", "")))
    joined = " ".join(paths).lower()
    for forbidden in (".vmdk", ".vmx", "snapshot", "volumes", "images", "config.ini", "password", "credential"):
        assert forbidden not in joined, forbidden


def test_system_logs_include_iis_and_dotnet_targets() -> None:
    labels = {t["label"] for t in _category("system_logs")["targets"]}
    assert "IIS 站点日志" in labels
    assert "IIS Express 日志" in labels
    assert "ASP.NET 临时编译文件(64位)" in labels
    assert "ASP.NET 临时编译文件(32位)" in labels
    assert "Windows 备份日志" in labels
    assert "安全启动度量日志" in labels


def test_context_notes_are_present_on_new_categories() -> None:
    for key in ("virtualization_caches", "remote_desktop_caches"):
        category = _category(key)
        assert len(category["note"]) >= 20
        assert "不" in category["note"] or "只清" in category["note"]

def test_extra_app_cache_batch_is_opt_in() -> None:
    category = _category("app_caches_extra")
    assert len(category["targets"]) == 40
    assert category["risk"] == "moderate"
    assert category["all_excluded"] is True
    assert category["trust"]["confidence"] == "low"
    labels = {t["label"] for t in category["targets"]}
    assert "钉钉本地缓存" in labels
    assert "Ubisoft Connect 缓存" in labels
    assert "Chrome Canary 缓存" in labels

def test_every_category_has_a_ui_group() -> None:
    data = _data()
    keys = {c["key"] for c in data["categories"]}
    assert keys <= set(CATEGORY_GROUPS)
    assert set(CATEGORY_GROUPS.values()) <= set(GROUP_LABELS)

def test_collab_app_caches_are_opt_in() -> None:
    category = _category("collab_app_caches")
    assert len(category["targets"]) == 20
    assert category["risk"] == "moderate"
    assert category["all_excluded"] is True
    assert category["trust"]["confidence"] == "medium"
    labels = {t["label"] for t in category["targets"]}
    assert "Microsoft Store 临时缓存" in labels
    assert "Slack 日志" in labels
    assert "Discord GPU 缓存" in labels
    assert "Teams 经典版日志" in labels
    assert "VS Code Service Worker 缓存" in labels
    assert "Notion 缓存" in labels
    assert "Obsidian GPU 缓存" in labels
    assert "Signal 缓存" in labels
    for target in category["targets"]:
        path = str(target.get("path", "")).lower()
        assert "cache" in path or "logs" in path or "tempstate" in path
