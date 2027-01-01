"""v0.12.0 规则库补充：豆包 / DSH 桌面版缓存的清理边界回归。"""
from __future__ import annotations

import json
from pathlib import Path

from pc_cleaner.rules import (
    CATEGORY_GROUPS,
    CATEGORY_META,
    get_all_category_specs,
    validate_rule_trust,
    validate_rules,
)

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "pc_cleaner" / "rules.json"

DOUBAO_USER_DATA = "%LOCALAPPDATA%/Doubao/User Data"
DOUBAO_NPM_CACHE = f"{DOUBAO_USER_DATA}/sandbox_runtime/.cache/node/npm-cache"

EXPECTED_AI_PATHS = {
    f"{DOUBAO_USER_DATA}/Default/Cache",
    f"{DOUBAO_USER_DATA}/Default/Code Cache",
    f"{DOUBAO_USER_DATA}/Default/GPUCache",
    f"{DOUBAO_USER_DATA}/Default/DawnGraphiteCache",
    f"{DOUBAO_USER_DATA}/Default/DawnWebGPUCache",
    f"{DOUBAO_USER_DATA}/GrShaderCache",
    f"{DOUBAO_USER_DATA}/GraphiteDawnCache",
    f"{DOUBAO_USER_DATA}/ShaderCache",
    f"{DOUBAO_NPM_CACHE}/_cacache",
    f"{DOUBAO_NPM_CACHE}/_npx",
    f"{DOUBAO_NPM_CACHE}/_logs",
    f"{DOUBAO_USER_DATA}/sandbox_runtime/downloads",
    "%LOCALAPPDATA%/@deepseek-aidsh-desktop-updater",
    # v0.12.1：继续补齐本机实测到的豆包叶缓存/日志与 DSH 桌面壳 Chromium 缓存
    f"{DOUBAO_USER_DATA}/gecko_cache",
    f"{DOUBAO_USER_DATA}/Default/Service Worker/ScriptCache",
    f"{DOUBAO_USER_DATA}/sdk_storage/log",
    f"{DOUBAO_USER_DATA}/repair/cache",
    f"{DOUBAO_USER_DATA}/sandbox_runtime/.cache/python",
    "%APPDATA%/@deepseek-ai/dsh-desktop/Cache",
    "%APPDATA%/@deepseek-ai/dsh-desktop/Code Cache",
    "%APPDATA%/@deepseek-ai/dsh-desktop/GPUCache",
    "%APPDATA%/@deepseek-ai/dsh-desktop/GrShaderCache",
    "%APPDATA%/@deepseek-ai/dsh-desktop/DawnGraphiteCache",
    "%APPDATA%/@deepseek-ai/dsh-desktop/DawnWebGPUCache",
    "%APPDATA%/@deepseek-ai/dsh-desktop/ShaderCache",
    "%APPDATA%/@deepseek-ai/dsh-desktop/GPUPersistentCache",
    "%APPDATA%/@deepseek-ai/dsh-desktop/logs",
}


def _data() -> dict:
    return json.loads(RULES.read_text(encoding="utf-8"))


def _category(key: str) -> dict:
    return next(item for item in _data()["categories"] if item["key"] == key)


def _all_target_locations() -> list[str]:
    locations: list[str] = []
    for category in _data()["categories"]:
        for target in category["targets"]:
            for key in ("path", "base"):
                if target.get(key):
                    locations.append(str(target[key]))
            for key in ("paths", "bases"):
                locations.extend(str(item) for item in target.get(key, []) or [])
    return [item.replace("\\", "/").lower() for item in locations]


def test_ai_app_category_is_opt_in_and_low_confidence() -> None:
    category = _category("ai_app_caches")
    assert category["label"] == "AI 桌面应用缓存"
    assert category["risk"] == "moderate"
    assert category["all_excluded"] is True
    assert category["trust"]["confidence"] == "low"
    assert category["trust"]["sources"] == ["local-observation", "dsh-desktop-docs"]
    assert category["trust"]["reviewed_at"] == "2027-01-01"
    assert len(category["targets"]) == 27
    assert "sdk_storage" in category["note"] and "bases" in category["note"]
    assert "sandbox_envs_dir" in category["note"] and "DoubaoLinkRouter" in category["note"]


def test_ai_app_targets_are_exact_leaf_caches_with_in_use_guard() -> None:
    category = _category("ai_app_caches")
    targets = category["targets"]
    assert {target["path"] for target in targets} == EXPECTED_AI_PATHS
    assert len(targets) == len(EXPECTED_AI_PATHS)
    for target in targets:
        assert target["type"] == "clear_dir", target
        assert target["skip_if_in_use"] is True, target
        assert target.get("why"), target
        assert target.get("action") in (None, "clear"), target
    by_path = {target["path"]: target for target in targets}
    assert by_path["%LOCALAPPDATA%/@deepseek-aidsh-desktop-updater"]["label"] == "DSH 桌面版更新安装包缓存"
    assert "installer.exe" in by_path["%LOCALAPPDATA%/@deepseek-aidsh-desktop-updater"]["why"]
    assert "app-update.yml" in by_path["%LOCALAPPDATA%/@deepseek-aidsh-desktop-updater"]["why"]
    assert "gecko_cache" in category["note"] and "Service Worker" in category["note"]
    assert "sdk_storage" in category["note"] and "仅清其 log 子目录" in category["note"]


def test_ai_rules_never_target_whole_app_data_or_runtime_state() -> None:
    paths = _all_target_locations()
    # 绝不把整个豆包数据目录 / 运行时 / 沙箱环境，或 DSH 会话与桌面壳数据当作目标。
    forbidden_exact = {
        "%localappdata%/doubao",
        "%localappdata%/doubao/user data",
        f"{DOUBAO_USER_DATA}/default".lower(),
        f"{DOUBAO_USER_DATA}/default/sdk_storage".lower(),
        f"{DOUBAO_USER_DATA}/sdk_storage".lower(),
        f"{DOUBAO_USER_DATA}/default/.doubao".lower(),
        f"{DOUBAO_USER_DATA}/default/.doubao/agent_mode".lower(),
        f"{DOUBAO_USER_DATA}/default/service worker".lower(),
        f"{DOUBAO_USER_DATA}/repair".lower(),
        f"{DOUBAO_USER_DATA}/default/sandbox_envs_dir".lower(),
        f"{DOUBAO_USER_DATA}/default/connector_runtime".lower(),
        f"{DOUBAO_USER_DATA}/sandbox_runtime".lower(),
        f"{DOUBAO_USER_DATA}/sandbox_runtime/bases".lower(),
        f"{DOUBAO_USER_DATA}/sandbox_runtime/.cache".lower(),
        "%appdata%/doubao",
        "%userprofile%/.dsh",
        "%appdata%/@deepseek-ai/dsh-desktop",
        "%localappdata%/doubaolinkrouter",
        "%localappdata%/jianyinghubmcp",
        "%localappdata%/chrome-devtools-mcp",
        "%localappdata%/dreamina_novel_cli",
    }
    assert forbidden_exact.isdisjoint(set(paths))
    # 规则文件名本身也不应出现在任何清理路径中。
    joined = "\n".join(paths)
    for fragment in (
        "sandbox_envs_dir",
        "connector_runtime",
        "sandbox_runtime/bases",
        "doubaolinkrouter",
        "jianyinghubmcp",
        "chrome-devtools-mcp",
        "dreamina_novel_cli",
        ".credentials",
    ):
        assert fragment not in joined, fragment
    # 新允许的只有明确的叶缓存/日志子目录——绝不把 sdk_storage、dsh-desktop 整目录或站点数据列入。
    for path in paths:
        if "sdk_storage" in path:
            assert path == f"{DOUBAO_USER_DATA}/sdk_storage/log".lower(), path
        if "@deepseek-ai/dsh-desktop" in path:
            leaf = path.split("@deepseek-ai/dsh-desktop/", 1)[1]
            assert leaf in {
                "cache", "code cache", "gpucache", "grshadercache", "dawngraphitecache",
                "dawnwebgpucache", "shadercache", "gpupersistentcache", "logs",
            }, leaf
        assert "/.doubao" not in path, path


def test_node_gyp_header_cache_is_opt_in_dev_cache() -> None:
    category = _category("dev_caches")
    target = next(
        item for item in category["targets"]
        if item.get("path") == "%LOCALAPPDATA%/node-gyp/Cache"
    )
    assert target["type"] == "clear_dir"
    assert target["skip_if_in_use"] is True
    assert "README" in target["why"] and "重新下载" in target["why"]
    assert category["all_excluded"] is True
    assert "node-gyp-docs" in category["trust"]["sources"]


def test_ai_category_metadata_and_rule_validation() -> None:
    meta = CATEGORY_META["ai_app_caches"]
    assert meta["label"] == "AI 桌面应用缓存"
    assert meta["risk"] == "moderate"
    assert CATEGORY_GROUPS["ai_app_caches"] == "apps"
    specs = get_all_category_specs(merge_custom=False, deep=True)
    assert validate_rules(specs) == []
    assert validate_rule_trust(specs) == []
    assert len(specs) == 41
    assert sum(len(spec["targets"]) for spec in specs) == 441
