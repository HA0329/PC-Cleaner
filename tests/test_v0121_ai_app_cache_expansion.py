"""v0.12.1：复核 2027-01-01 新装应用后，继续补齐豆包 / DSH 桌面壳的叶缓存与日志边界。"""

from __future__ import annotations

import json
from pathlib import Path

from pc_cleaner.rules import (
    CATEGORY_META,
    get_all_category_specs,
    validate_rule_trust,
    validate_rules,
)

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "pc_cleaner" / "rules.json"
DD = "%LOCALAPPDATA%/Doubao/User Data"
DSH = "%APPDATA%/@deepseek-ai/dsh-desktop"

NEW_DOUBAO = {
    f"{DD}/gecko_cache",
    f"{DD}/Default/Service Worker/ScriptCache",
    f"{DD}/sdk_storage/log",
    f"{DD}/repair/cache",
    f"{DD}/sandbox_runtime/.cache/python",
}
DSH_LEAVES = {
    "Cache", "Code Cache", "GPUCache", "GrShaderCache", "DawnGraphiteCache",
    "DawnWebGPUCache", "ShaderCache", "GPUPersistentCache", "logs",
}
NEW_DSH = {f"{DSH}/{leaf}" for leaf in DSH_LEAVES}
NEW_TARGETS = NEW_DOUBAO | NEW_DSH


def _data() -> dict:
    return json.loads(RULES.read_text(encoding="utf-8"))


def _ai_targets() -> list[dict]:
    category = next(c for c in _data()["categories"] if c["key"] == "ai_app_caches")
    return category["targets"]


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


def test_ai_app_caches_has_27_targets_and_all_new_ones_are_guarded_leaf_dirs() -> None:
    targets = _ai_targets()
    assert len(targets) == 27
    by_path = {t["path"]: t for t in targets}
    for path in NEW_TARGETS:
        assert path in by_path, path
        target = by_path[path]
        assert target["type"] == "clear_dir", path
        assert target["skip_if_in_use"] is True, path
        assert target["why"], path
        assert target.get("action") in (None, "clear"), path
    assert "gecko_cache" in by_path[f"{DD}/gecko_cache"]["label"] or "Gecko" in by_path[f"{DD}/gecko_cache"]["label"]
    assert "日志" in by_path[f"{DD}/sdk_storage/log"]["label"]
    assert "日志" in by_path[f"{DSH}/logs"]["label"]


def test_dsh_desktop_only_targets_known_cache_children() -> None:
    targets = _ai_targets()
    dsh_paths = [t["path"] for t in targets if t["path"].startswith(DSH + "/")]
    assert len(dsh_paths) == len(DSH_LEAVES) == 9
    for path in dsh_paths:
        leaf = path.split(DSH + "/", 1)[1]
        assert leaf in DSH_LEAVES, leaf
    # 绝不能把整个 DSH 桌面壳数据目录（含 Local Storage / Network / Session Storage 等）列为目标。
    assert DSH not in {t["path"] for t in targets}
    for protected in (
        "Local Storage", "Session Storage", "Network", "IndexedDB", "Preferences",
        "Dictionaries", "Shared Dictionary", "blob_storage", "desktop", "plugin-operations",
    ):
        assert protected not in DSH_LEAVES
        assert f"{DSH}/{protected}" not in dsh_paths


def test_doubao_new_targets_stay_inside_cache_or_log_leaves() -> None:
    paths = {t["path"] for t in _ai_targets()}
    assert NEW_DOUBAO <= paths
    # 只允许明确的可重建叶目录；整目录 / 用户数据 / 任务环境 / agent 工作区一律不得进入规则。
    for forbidden in (
        "%LOCALAPPDATA%/Doubao",
        f"{DD}",
        f"{DD}/Default",
        f"{DD}/Default/.doubao",
        f"{DD}/Default/.doubao/agent_mode",
        f"{DD}/sdk_storage",
        f"{DD}/repair",
        f"{DD}/Default/Service Worker",
        f"{DD}/sandbox_runtime",
        f"{DD}/sandbox_runtime/.cache",
        f"{DD}/sandbox_runtime/bases",
        f"{DD}/Default/sandbox_envs_dir",
        f"{DD}/Default/connector_runtime",
    ):
        assert forbidden not in paths, forbidden
    # 只放行明确的 sdk_storage/log 叶目录
    assert f"{DD}/sdk_storage/log" in paths
    # 任何 sdk_storage 目标只能是 log 子目录。
    assert {p for p in paths if "sdk_storage" in p} == {f"{DD}/sdk_storage/log"}
    # 任何 .doubao / agent_mode 目标都不允许存在。
    assert not any("/.doubao" in p or "agent_mode" in p for p in paths)


def test_other_jan1_appdata_entries_are_not_mistaken_for_junk() -> None:
    paths = _all_target_locations()
    # MCP 运行状态、豆包连接组件、配置/遥测与 PC Cleaner 自身历史不属于可清缓存。
    for protected in (
        "%localappdata%/chrome-devtools-mcp",
        "%localappdata%/jianyinghubmcp",
        "%localappdata%/dreamina_novel_cli",
        "%localappdata%/mongodb",
        "%localappdata%/doubaolinkrouter",
        "%appdata%/mssdk",
        "%appdata%/jimeng-novel",
        "%appdata%/shareconfig",
        "%appdata%/pc_cleaner",
        "%localappdata%/aha_doctor",
        "%appdata%/doubao",
        "%userprofile%/.dsh",
    ):
        assert not any(p == protected or p.startswith(protected + "/") for p in paths), protected
    # npm-cache / node-gyp / NVIDIA DXCache / D3DSCache 已有各自规则覆盖；不应重复添加“整目录”AI 规则。
    assert not any(p == "%localappdata%/npm-cache" for p in paths)
    assert not any(p == "%localappdata%/nvidia" for p in paths)


def test_expanded_rule_counts_and_trust_validation() -> None:
    specs = get_all_category_specs(merge_custom=False, deep=True)
    assert validate_rules(specs) == []
    assert validate_rule_trust(specs) == []
    assert len(specs) == 41
    assert sum(len(spec["targets"]) for spec in specs) == 441
    meta = CATEGORY_META["ai_app_caches"]
    assert meta["risk"] == "moderate"
    assert "Gecko" in meta["description"] and "DSH 桌面版" in meta["description"] and "SDK" in meta["description"]
    assert _data()["version"] == "0.12.1"
