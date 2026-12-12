"""v0.9.30：规则扩展的路径、来源与风险闸门静态回归。"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "pc_cleaner" / "rules.json"


def _data() -> dict:
    return json.loads(RULES.read_text(encoding="utf-8"))


def _category(key: str) -> dict:
    return next(c for c in _data()["categories"] if c["key"] == key)


def test_expanded_rule_count_and_category_count() -> None:
    data = _data()
    assert len(data["categories"]) == 40
    assert sum(len(c["targets"]) for c in data["categories"]) == 413


def test_poetry_and_bun_cache_rules_are_documented_and_opt_in() -> None:
    category = _category("dev_caches")
    assert category["risk"] == "moderate"
    assert category["all_excluded"] is True
    assert category["trust"]["confidence"] == "medium"
    by_path = {t.get("path"): t for t in category["targets"]}
    assert by_path["%LOCALAPPDATA%/pypoetry/Cache"]["skip_if_in_use"] is True
    assert "poetry-docs" in category["trust"]["sources"]


def test_test_channel_browser_cache_rules_remain_low_confidence_opt_in() -> None:
    category = _category("app_caches_extra")
    assert category["risk"] == "moderate"
    assert category["all_excluded"] is True
    assert category["trust"]["confidence"] == "low"
    targets = [t for t in category["targets"] if any(x in t.get("base", "") for x in ("Edge Beta", "Edge Dev", "Edge SxS", "Chrome Beta", "Chrome Dev", "Chrome SxS")) and t.get("pattern") in ("*/Code Cache", "*/GPUCache")]
    assert len(targets) == 12
    assert all(t["type"] == "glob_dirs" and t["action"] == "clear" for t in targets)
    assert all(t.get("skip_if_in_use") is True for t in targets)
    joined = " ".join(t.get("base", "") for t in targets)
    assert "Edge Beta" in joined and "Chrome SxS" in joined


def test_delivery_optimization_uses_documented_network_service_cache_path() -> None:
    category = _category("system_admin")
    target = next(t for t in category["targets"] if "DeliveryOptimization" in t.get("path", ""))
    assert target["path"] == (
        "%WINDIR%/ServiceProfiles/NetworkService/AppData/Local/Microsoft/Windows/"
        "DeliveryOptimization/Cache"
    )
    assert category["require_admin"] is True
    assert target["deep_only"] is True
    assert target["skip_if_in_use"] is True
    assert "microsoft-delivery-optimization" in category["trust"]["sources"]


def test_new_rules_do_not_expand_into_user_content_or_secret_locations() -> None:
    forbidden = ("documents", "desktop", "downloads", "password", "credential", "cookies", "login data")
    new_labels = {
        "Poetry 包管理器缓存",
        "JetBrains IDE 日志（各产品/版本）",
        "Android Studio 日志（Stable/Preview）",
        "Unity Package Manager 全局缓存（默认位置）",
        "Windows 传递优化缓存(NetworkService)",
        "Edge Beta 缓存",
        "Edge Beta 代码缓存",
        "Edge Beta GPU 缓存",
        "Edge Dev 代码缓存",
        "Edge Dev GPU 缓存",
        "Edge Canary 代码缓存",
        "Edge Canary GPU 缓存",
        "Chrome Beta 代码缓存",
        "Chrome Beta GPU 缓存",
        "Chrome Dev 代码缓存",
        "Chrome Dev GPU 缓存",
        "Chrome Canary 代码缓存",
        "Chrome Canary GPU 缓存",
        "Brave 代码缓存",
        "Brave Service Worker 缓存",
        "Vivaldi 代码缓存",
        "Vivaldi Service Worker 缓存",
        "Opera 代码缓存",
        "Opera Service Worker 缓存",
        "Firefox 启动缓存",
        "Firefox 着色器缓存",
        "Firefox 缩略图缓存",
    }
    text = " ".join(
        str(value).lower()
        for category in _data()["categories"]
        for target in category["targets"]
        if target.get("label") in new_labels
        for value in (
            target.get("path", ""),
            target.get("base", ""),
            target.get("pattern", ""),
            target.get("label", ""),
        )
    )
    assert text, "新增规则标签未匹配到目标，测试已失效"
    for term in forbidden:
        assert term not in text, term


def test_jetbrains_logs_use_local_appdata_and_do_not_target_system_directory() -> None:
    category = _category("dev_caches")
    targets = [t for t in category["targets"] if t.get("label", "").startswith("JetBrains IDE 日志")]
    assert len(targets) == 1
    target = targets[0]
    assert target["base"] == "%LOCALAPPDATA%/JetBrains"
    assert target["pattern"] == "*/log"
    assert target["deep_only"] is True and target["skip_if_in_use"] is True
    assert not any(t.get("base") == "%APPDATA%/JetBrains" for t in category["targets"])
    assert "jetbrains-ide-docs" in category["trust"]["sources"]


def test_android_studio_logs_are_narrow_versioned_targets() -> None:
    category = _category("dev_caches")
    targets = [t for t in category["targets"] if t.get("label", "").startswith("Android Studio 日志")]
    assert len(targets) == 1
    target = targets[0]
    assert target["base"] == "%LOCALAPPDATA%/Google"
    assert target["pattern"] == "AndroidStudio*/log"
    assert target["deep_only"] is True and target["skip_if_in_use"] is True
    assert "android-developers" in category["trust"]["sources"]


def test_unity_upm_cache_is_opt_in_and_documents_custom_location_override() -> None:
    category = _category("dev_caches")
    target = next(t for t in category["targets"] if t.get("path") == "%LOCALAPPDATA%/Unity/cache")
    assert category["all_excluded"] is True
    assert target["deep_only"] is True and target["skip_if_in_use"] is True
    assert "UPM_CACHE_ROOT" in target["why"] and "cacheRoot" in target["why"]
    assert "unity-upm-docs" in category["trust"]["sources"]


def test_rule_expansion_total_is_413_without_new_categories() -> None:
    data = _data()
    assert len(data["categories"]) == 40
    assert sum(len(c["targets"]) for c in data["categories"]) == 413
