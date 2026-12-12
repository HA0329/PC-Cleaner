"""国产应用/影音客户端清理边界文档与规则安全回归。"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "pc_cleaner" / "rules.json"
GUIDE = ROOT / "docs" / "manual-app-cleanup.md"


def _data() -> dict:
    return json.loads(RULES.read_text(encoding="utf-8"))


def _category(key: str) -> dict:
    return next(item for item in _data()["categories"] if item["key"] == key)


def test_manual_guide_covers_tencent_aliyun_and_media_apps() -> None:
    guide = GUIDE.read_text(encoding="utf-8")
    for app in (
        "微信 Windows 版",
        "QQ Windows 版",
        "企业微信 Windows 版",
        "钉钉 Windows 版",
        "腾讯会议 Windows 版",
        "百度网盘 Windows 版",
        "夸克 / 夸克网盘 Windows 版",
        "阿里云盘 Windows 版",
        "迅雷 Windows 版",
        "哔哩哔哩 Windows PC 客户端",
        "爱奇艺 Windows 客户端",
        "腾讯视频、网易云音乐、QQ 音乐",
    ):
        assert app in guide, app
    for url in (
        "developer.cloud.tencent.com/article/2758638",
        "yun.baidu.com/disk/help",
        "www.quark.cn/documents/help/file-storage",
        "help.iqiyi.com/q4LchN1g/questionInfo/1862.html",
        "www.bilibili.com/opus/779093349574377575",
    ):
        assert url in guide, url


def test_existing_chinese_app_cache_rules_stay_narrow_and_opt_in() -> None:
    category = _category("app_caches_extra")
    assert category["risk"] == "moderate"
    assert category["all_excluded"] is True
    assert category["trust"]["confidence"] == "low"

    targets = {item["label"]: item for item in category["targets"]}
    expected = {
        "钉钉本地缓存": "%LOCALAPPDATA%/DingTalk/cache",
        "钉钉 Roaming 缓存": "%APPDATA%/DingTalk/cache",
        "QQ 本地缓存": "%LOCALAPPDATA%/Tencent/QQ/Cache",
        "QQ Roaming 缓存": "%APPDATA%/Tencent/QQ/Cache",
        "网易云音乐缓存": "%LOCALAPPDATA%/NetEase/CloudMusic/Cache",
        "网易云音乐日志": "%LOCALAPPDATA%/NetEase/CloudMusic/Logs",
        "企业微信缓存": "%APPDATA%/Tencent/WXWork/Cache",
        "企业微信本地缓存": "%LOCALAPPDATA%/Tencent/WXWork/Cache",
    }
    for label, path in expected.items():
        target = targets[label]
        assert target["path"] == path
        assert target["skip_if_in_use"] is True
        assert target.get("why"), f"missing explicit caution for {label}"


def test_no_guesswork_new_autorules_for_cloud_drive_or_download_content() -> None:
    data = _data()
    forbidden_path_fragments = (
        "AliyunDrive",
        "BaiduNetdisk",
        "Quark",
        "Thunder Network/Thunder/Downloads",
        "IQIYI Video",
        "Tencent Video",
        "Bilibili",
    )
    all_paths = []
    for category in data["categories"]:
        for target in category["targets"]:
            all_paths.extend((target.get("path", ""), target.get("base", "")))
            all_paths.extend(target.get("paths", []) or [])
            all_paths.extend(target.get("bases", []) or [])
    normalized = "\n".join(str(path).replace("\\", "/").lower() for path in all_paths)
    for fragment in forbidden_path_fragments:
        assert fragment.lower() not in normalized, fragment


def test_manual_cleanup_guide_is_discoverable_from_readme() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/manual-app-cleanup.md" in readme
    assert "微信、QQ、企业微信、钉钉" in readme
