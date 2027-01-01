"""v0.12.0 UI 持续打磨：磁盘/风险分布/历史汇总、动效系统与流程补全的契约测试。"""

from __future__ import annotations

from collections import namedtuple
from pathlib import Path

from pc_cleaner.web import server as webserver

PROJECT_ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = PROJECT_ROOT / "pc_cleaner" / "web" / "static"


def _read(name: str) -> str:
    return (STATIC_DIR / name).read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 系统盘只读快照（/api/state.disk）
# ---------------------------------------------------------------------------
def test_disk_snapshot_shape_and_percent(monkeypatch):
    usage = namedtuple("usage", "total used free")(1000, 400, 600)
    monkeypatch.setattr(webserver.shutil, "disk_usage", lambda path: usage)
    snap = webserver._disk_usage_snapshot()
    assert snap is not None
    assert snap["total_bytes"] == 1000
    assert snap["used_bytes"] == 400
    assert snap["free_bytes"] == 600
    assert snap["percent_used"] == 40.0
    assert snap["total"] and snap["used"] and snap["free"]
    assert set(snap) >= {
        "drive", "total_bytes", "used_bytes", "free_bytes",
        "total", "used", "free", "percent_used",
    }


def test_disk_snapshot_returns_none_on_error(monkeypatch):
    def boom(path):  # noqa: ANN001
        raise OSError("disk unavailable")

    monkeypatch.setattr(webserver.shutil, "disk_usage", boom)
    assert webserver._disk_usage_snapshot() is None


def test_disk_snapshot_uses_system_drive_env_on_windows():
    import inspect

    src = inspect.getsource(webserver._disk_usage_snapshot)
    # 系统盘 = %SystemDrive%（通常 C:），不是当前工作目录所在盘
    assert "SystemDrive" in src
    assert "shutil.disk_usage" in src


def test_build_state_wires_disk_snapshot(monkeypatch, tmp_path):
    monkeypatch.setenv("PC_CLEANER_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(webserver, "_recycle_bin_size_cached", lambda st: 0)
    monkeypatch.setattr(webserver, "_disk_usage_snapshot", lambda: None)
    st = webserver._build_state(webserver.WebState())
    assert "disk" in st and st["disk"] is None

    fake = {
        "drive": "C:", "total_bytes": 1000, "used_bytes": 400, "free_bytes": 600,
        "total": "1000 B", "used": "400 B", "free": "600 B", "percent_used": 40.0,
    }
    monkeypatch.setattr(webserver, "_disk_usage_snapshot", lambda: fake)
    st2 = webserver._build_state(webserver.WebState())
    assert st2["disk"] == fake


# ---------------------------------------------------------------------------
# 新信息块的 HTML / JS / CSS
# ---------------------------------------------------------------------------
def test_disk_row_markup_and_js_binding():
    html = _read("index.html")
    for id_ in ("disk-row", "disk-drive", "disk-free", "disk-total", "disk-used"):
        assert f'id="{id_}"' in html, id_
    assert '<div class="disk-row" id="disk-row" hidden>' in html
    js = _read("app.js")
    assert "S.boot.disk" in js
    assert "diskRow.hidden = false" in js
    assert "diskRow.hidden = true" in js
    assert "usedBar.classList.toggle('is-high', pct >= 90)" in js
    css = _read("app.css")
    assert ".disk-row {" in css and ".disk-track span.is-high" in css


def test_risk_distribution_bar_markup_and_js():
    html = _read("index.html")
    for risk in ("safe", "moderate", "risky"):
        assert f'id="risk-seg-{risk}"' in html
    assert 'id="risk-bar"' in html
    js = _read("app.js")
    assert "risk-seg-${risk}" in js
    assert "riskBar.hidden = !(t.size_bytes > 0)" in js
    css = _read("app.css")
    assert ".risk-bar {" in css
    assert ".risk-seg.safe" in css and ".risk-seg.moderate" in css and ".risk-seg.risky" in css


def test_history_summary_aggregates_and_renders():
    js = _read("app.js")
    assert "class: 'history-summary'" in js
    assert "sum.deleted += Number(s.deleted) || 0" in js
    assert "sum.freed += Number(s.freed_bytes) || 0" in js
    assert "sum.recycled += Number(s.recycled_bytes) || 0" in js
    for label in ("清理次数", "处理目标", "已释放", "进回收站"):
        assert f"text: '{label}'" in js, label
    css = _read("app.css")
    assert ".history-summary {" in css and ".hs-item strong" in css
    assert "grid-template-columns: repeat(2, minmax(0, 1fr)); row-gap: 10px;" in css  # ≤360


def test_targets_head_shows_file_count():
    js = _read("app.js")
    assert "个文件" in js
    assert "Number(cat.file_count) > 0" in js


def test_category_level_icons_and_fallback():
    js = _read("app.js")
    assert "cat: {" in js
    assert "function categoryIcon(cat)" in js
    assert "ICON.cat && ICON.cat[cat.key]" in js
    for key in (
        "system_temp", "system_logs", "gpu_caches", "wechat_cache", "web_cache",
        "browser_privacy", "dev_caches", "database_compact", "usage_traces",
    ):
        assert f"{key}: '<svg" in js, key
    assert "html: categoryIcon(cat)" in js
    # 导航和分组标题仍使用分组图标
    assert "html: groupIcon(group)" in js
    assert "html: groupIcon(g)" in js


def test_scan_zero_result_empty_state_offers_actions():
    js = _read("app.js")
    assert "开启深度扫描并重新扫描" in js
    assert "$('#toggle-deep').checked = true; startScan();" in js
    assert "清空搜索" in js
    assert "回到「全部」" in js
    assert "else if (S.scan && S.scan.totals.target_count === 0)" in js


# ---------------------------------------------------------------------------
# 动效系统
# ---------------------------------------------------------------------------
def test_theme_switch_uses_view_transitions_with_fallback():
    js = _read("app.js")
    assert "document.startViewTransition" in js
    assert "function applyTheme(next)" in js
    assert "prefersReducedMotion()" in js
    assert "::view-transition-new(root)" in js
    assert "circle(0px at ${x}px ${y}px)" in js
    css = _read("app.css")
    assert "::view-transition-old(root), ::view-transition-new(root)" in css
    assert "::view-transition-new(root) { z-index: 2; }" in css


def test_hero_number_tween_and_reduced_motion_fallback():
    js = _read("app.js")
    assert "const heroNumber = { last: null, raf: 0 };" in js
    assert "function setHeroNumber(bytes)" in js
    assert "function cancelHeroNumberAnim()" in js
    assert "requestAnimationFrame(tick)" in js
    assert "setHeroNumber(sel.bytes)" in js
    assert "setHeroNumber(total)" in js
    assert "|| prefersReducedMotion())" in js
    assert "cancelHeroNumberAnim();" in js


def test_staggered_card_entry_is_consumed_once():
    js = _read("app.js")
    assert "const fresh = S.freshList;" in js
    assert "S.freshList = false;" in js
    assert "S.freshList = true;" in js
    assert "card.classList.add('is-enter')" in js
    assert "card.style.setProperty('--i'" in js
    css = _read("app.css")
    assert ".cat-card.is-enter { animation: card-in" in css
    assert "@keyframes card-in" in css
    assert "@keyframes targets-in" in css
    assert "animation: targets-in 0.26s var(--ease) backwards" in css


def test_micro_animations_and_toast_exit():
    css = _read("app.css")
    assert "@keyframes tick-pop" in css
    assert "@keyframes result-pop" in css
    assert "animation: result-pop" in css
    assert "@keyframes scan-flow" in css
    assert "@keyframes ring-breathe" in css
    assert ".toast.is-leaving" in css
    js = _read("app.js")
    assert "node.classList.add('is-leaving');" in js
    # 减弱动效下同时清掉延迟，避免错峰入场仍有等待
    assert "animation-delay: 0.001ms !important;" in css


def test_close_modal_removes_moved_footer():
    js = _read("app.js")
    # 上一次渲染移动到 #modal 下的 footer 在关闭弹窗时也应立刻清理
    assert "for (const old of $$('#modal > .modal-foot')) old.remove();" in js
    close = js.split("function closeModal()", 1)[1].split("function renderModal()", 1)[0]
    assert "$$('#modal > .modal-foot')" in close
    assert "$$('#modal > .modal-foot')" in js.split("function renderModal()", 1)[1]
