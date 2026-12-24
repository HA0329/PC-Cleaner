"""v0.11.0 网页版视觉重设计（Aurora Glass）静态契约测试。

只锁定不变量：首帧主题、双主题令牌、环形仪表、分组图标、快捷键、单条轻提示、
响应式断点、离线资源与可访问性。具体像素审美由截图人工验收。
"""

from __future__ import annotations

import re
from pathlib import Path

from pc_cleaner.rules import GROUP_LABELS

PROJECT_ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = PROJECT_ROOT / "pc_cleaner" / "web" / "static"


def _read(name: str) -> str:
    return (STATIC_DIR / name).read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 主题系统
# ---------------------------------------------------------------------------
def test_theme_bootstrap_runs_before_stylesheet():
    """theme.js 必须在 CSS 之前同步执行：先写 data-theme 再绘制，避免深浅色闪烁。"""
    html = _read("index.html")
    assert html.index("/static/theme.js") < html.index("/static/app.css")
    theme = _read("theme.js")
    for needle in ("data-theme", "pc_cleaner_theme", "localStorage", "prefers-color-scheme"):
        assert needle in theme, needle
    assert "innerHTML" not in theme


def test_theme_toggle_is_wired_and_persisted():
    html = _read("index.html")
    assert 'id="btn-theme"' in html
    assert "icon-sun" in html and "icon-moon" in html
    js = _read("app.js")
    assert "function toggleTheme()" in js
    assert "$('#btn-theme').addEventListener('click', toggleTheme)" in js
    assert "localStorage.setItem(THEME_KEY" in js
    # 按钮的无障碍名称随主题切换（浅色时提示切到深色）
    assert "切换到浅色主题" in js and "切换到深色主题" in js
    assert "meta[name=\"theme-color\"]" in js


def test_dark_theme_redefines_full_token_set():
    css = _read("app.css")
    assert ':root[data-theme="dark"]' in css
    assert "color-scheme: light" in css and "color-scheme: dark" in css
    dark = css.split(':root[data-theme="dark"]', 1)[1].split("\n}", 1)[0]
    for token in (
        "--bg:", "--ink:", "--ink-2:", "--muted:", "--faint:",
        "--surface:", "--surface-solid:", "--line:", "--accent:", "--accent-ink:",
        "--btn-from:", "--btn-to:", "--on-accent:", "--danger:", "--amber:", "--info:",
        "--aurora-1:", "--aurora-2:", "--aurora-3:", "--ring-track:",
    ):
        assert token in dark, f"深色主题缺少令牌 {token}"


def test_visual_language_tokens_exist_in_both_themes():
    css = _read("app.css")
    root = css.split(':root[data-theme="dark"]', 1)[0]
    for token in ("--aurora-1:", "--surface:", "--glass:", "--accent-glow:", "--shadow-md:", "--check-mark:"):
        assert token in root, token
    # 极光背景 + 点阵、悬浮玻璃层、减少动效
    for needle in ("radial-gradient", "backdrop-filter", "prefers-reduced-motion: reduce", ":focus-visible"):
        assert needle in css, needle


# ---------------------------------------------------------------------------
# 环形仪表与 Hero 数据
# ---------------------------------------------------------------------------
def test_hero_gauge_markup_is_complete():
    html = _read("index.html")
    assert 'id="hero-ring"' in html
    assert 'pathLength="100"' in html
    for id_ in (
        "hero-gauge-label", "hero-recommended", "hero-duration", "hero-mode",
        "hero-selected", "hero-card-tag", "hero-size", "hero-cats", "hero-targets",
    ):
        assert f'id="{id_}"' in html, id_
    assert "hero-meter" not in html  # 旧线性进度条已被环形仪表取代


def test_hero_gauge_is_driven_by_js():
    js = _read("app.js")
    assert "function setGauge(pct)" in js
    assert "strokeDashoffset" in js
    assert "function selectionPct(sel)" in js
    assert "function updateHeroSelection()" in js
    assert "function recommendedCats()" in js
    # 未勾选时环显示推荐占比；勾选后弧长与中心数字都对应“已选”
    assert "推荐方案 ${pct}%" in js
    assert "已选 ${pct}% · 共 ${formatBytes(total)}" in js
    assert "labelEl.textContent = '已选空间'" in js
    assert "labelEl.textContent = '可清理空间'" in js
    assert "recommended_size_bytes" in js
    assert "hero-meter" not in js
    # 扫描中环显示扫描进度
    assert "gaugeLabel.textContent = '扫描进度'" in js
    assert "duration" in js and "deep" in js


def test_hero_buttons_keep_icons_when_labels_update():
    """按钮文案改用独立 span，扫描时设置 textContent 不会把静态图标擦掉。"""
    html = _read("index.html")
    assert 'id="btn-scan-label"' in html and 'id="btn-recommend-label"' in html
    js = _read("app.js")
    assert "$('#btn-scan-label').textContent" in js
    assert "scanBtn.textContent" not in js
    assert "$('#btn-recommend-label')" in js
    assert "function syncRecommendButton()" in js
    assert "label.textContent = text" in js


# ---------------------------------------------------------------------------
# 图标 / 列表 / 交互
# ---------------------------------------------------------------------------
def test_group_icons_cover_every_ui_group_and_have_fallback():
    js = _read("app.js")
    for group in GROUP_LABELS:
        assert f"{group}: '<svg" in js, f"缺少分组图标：{group}"
    assert "all: '<svg" in js and "default: '<svg" in js
    assert "function groupIcon(group)" in js
    assert "ICON.group.default" in js


def test_group_icons_render_in_nav_card_and_group_header():
    js = _read("app.js")
    for cls in ("'n-icon'", "'cat-icon'", "'group-icon'"):
        assert cls in js, cls
    assert "nav-item g-${group}" in js
    assert "`cat-card g-${groupKey}`" in js
    assert "group-head g-${g}" in js


def test_search_keyboard_shortcut_and_escape_blur():
    html = _read("index.html")
    assert 'class="search-kbd"' in html and "Ctrl K" in html
    js = _read("app.js")
    assert "ev.ctrlKey || ev.metaKey" in js
    assert "(ev.key === 'k' || ev.key === 'K')" in js
    assert "document.activeElement === $('#search')" in js
    assert "search.select()" in js


def test_toast_is_single_and_modal_clears_toasts():
    js = _read("app.js")
    assert "for (const old of $$('.toast', host)) old.remove();" in js
    assert "for (const node of $$('#toast-host .toast')) node.remove();" in js


def test_mode_options_have_icons_and_danger_state():
    js = _read("app.js")
    assert "class: 'mode-icon'" in js and "ICON.recycle" in js and "ICON.trash" in js
    assert "mode-option is-danger" in js
    css = _read("app.css")
    assert ".mode-option.is-danger.is-checked" in css
    assert ".summary-tiles.is-single" in css
    assert "minmax(150px, 1fr)" in css  # 结果 tiles 数量自适应，不再固定留空第三格


def test_modern_checkbox_and_select_styling():
    css = _read("app.css")
    assert "appearance: none" in css
    assert "input[type=\"checkbox\"]:checked" in css
    assert "var(--check-mark)" in css
    assert "search-cancel-button" in css  # 隐藏 WebKit 原生蓝色清除按钮


# ---------------------------------------------------------------------------
# 响应式 / 离线 / 可访问性
# ---------------------------------------------------------------------------
def test_responsive_breakpoints_present():
    css = _read("app.css")
    for bp in ("max-width: 1120px", "max-width: 760px", "max-width: 560px", "max-width: 440px", "max-width: 360px"):
        assert bp in css, bp
    assert ".ghost-label { display: none; }" in css  # 320px 顶栏不换行
    assert ".cat-main { flex-basis: calc(100% - 80px); }" in css  # 图标+标题保持同行


def test_ui_stays_offline_without_external_assets():
    css = _read("app.css")
    assert "@import" not in css
    # CSS 仅允许勾选图标里的 data: SVG 命名空间；不允许远程资源
    stripped = css.replace("http://www.w3.org/2000/svg", "")
    assert "http://" not in stripped and "https://" not in stripped
    assert "url(" in css and "data:image/svg+xml" in css
    theme = _read("theme.js")
    assert "http://" not in theme and "https://" not in theme
    html = _read("index.html")
    assert "http://" not in html and "https://" not in html
    assert "<script>" not in html  # 仍无内联脚本（CSP script-src 'self'）


def test_new_static_assets_exist_and_are_packaged():
    for name in ("index.html", "app.css", "app.js", "theme.js", "favicon.svg"):
        path = STATIC_DIR / name
        assert path.is_file() and path.stat().st_size > 200, name
    pyproject = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "static" in pyproject
    assert '"/static/theme.js"' in _read("index.html")
    # favicon 与品牌同款渐变
    fav = _read("favicon.svg")
    assert "linearGradient" in fav and "#14b8a6" in fav


def test_accessibility_guards_remain_in_place():
    html = _read("index.html")
    assert html.count('aria-label="关闭"') == 1
    assert 'aria-label="关闭历史"' in html
    assert 'role="progressbar"' in html and 'aria-valuenow' in _read("app.js")
    js = _read("app.js")
    assert "inert" in js
    assert "focus({ preventScroll: true })" in js
    css = _read("app.css")
    assert "prefers-reduced-motion: reduce" in css
    assert ".ambient::before { animation: none; }" in css
    # 装饰性图标不允许进入读屏
    assert 'class="brand-mark" aria-hidden="true"' in html
    assert "'aria-hidden': 'true', html: groupIcon" in js


def test_theme_specific_check_mark_icons_are_distinct():
    """浅色主题的勾是白色，深色主题（浅色按钮底）的勾是深色，保证对勾可见。"""
    css = _read("app.css")
    light, dark = css.split(':root[data-theme="dark"]', 1)
    marks = re.findall(r"--check-mark: url\(\"data:image/svg\+xml,(.*?)\"\);", light + dark, re.S)
    assert len(marks) >= 2
    assert "%23ffffff" in light and ("%2304231b" in dark or "%230" in dark)


# ---------------------------------------------------------------------------
# v0.11.0 设计评审后的语义/交互修订
# ---------------------------------------------------------------------------
def test_recommend_button_copy_matches_its_action():
    """“推荐”只套用勾选、不执行清理：文案改成应用推荐方案，真正动作叫核对并清理。"""
    html = _read("index.html")
    assert "应用推荐方案" in html and "核对并清理" in html
    js = _read("app.js")
    assert "function recommendedApplied()" in js
    assert "已应用推荐 · " in js and "应用推荐方案 · " in js
    assert "已应用推荐 · ${formatBytes(recBytes)}" in js
    assert "应用推荐方案 · ${formatBytes(recBytes)}" in js
    for stale in ("一键推荐", "预览并清理"):
        assert stale not in html, stale
        assert stale not in js, stale
    assert "点击“核对并清理”" in js
    # 推荐集合与 selectRecommended 的候选统一走 recommendedCats()
    assert "const rec = recommendedCats();" in js


def test_legend_reports_per_risk_size():
    html = _read("index.html")
    for risk in ("safe", "moderate", "risky"):
        assert f'id="legend-{risk}"' in html
    js = _read("app.js")
    assert "`legend-${risk}`" in js
    assert "filter((c) => c.risk === risk)" in js
    css = _read("app.css")
    assert ".legend b {" in css


def test_partial_result_gets_warning_state_not_celebration():
    js = _read("app.js")
    assert "eyebrow.textContent = nothingDone || binFailed ? '需要注意' : '部分完成'" in js
    assert "eyebrow.classList.add('is-warn')" in js
    assert "result-big${showWarn ? ' is-warn' : ''}" in js
    assert "class: 'result-note'" in js
    assert "${r.restored_count} 项已恢复" in js
    css = _read("app.css")
    assert ".modal-head .eyebrow.is-warn" in css
    assert ".result-big.is-warn" in css
    assert ".result-note {" in css


def test_modal_scrolls_internally_and_keeps_footer_visible():
    """矮屏/长弹窗：头部固定、正文滚动；footer 被移到滚动区外，主按钮始终可见且不盖正文。"""
    css = _read("app.css")
    assert "max-height: calc(100dvh - 112px)" in css
    assert "max-height: calc(100dvh - 42px)" in css
    assert "overflow-y: auto; overscroll-behavior: contain" in css
    js = _read("app.js")
    assert "const foot = body.querySelector('.modal-foot');" in js
    assert "if (foot) $('#modal').append(foot);" in js
    assert "for (const old of $$('#modal > .modal-foot')) old.remove();" in js
    assert "review-group-name" in js and "review-group-count" in js
    # ≤760 起恢复两列方式卡（不再 1fr 堆叠），≤440 隐藏装饰图标以保持紧凑
    assert ".mode-grid { grid-template-columns: 1fr; }" not in css
    assert ".mode-icon { display: none; }" in css


def test_history_uses_human_labels_and_neutral_undone_badge():
    js = _read("app.js")
    assert "const known = catByKey(c);" in js
    assert "text: known ? known.label : c === 'recycle_bin' ? '清空回收站' : c" in js
    assert "class: 'badge badge-undone'" in js
    assert ".badge-undone" in _read("app.css")


def test_bin_review_has_single_danger_notice_and_readable_disabled_button():
    js = _read("app.js")
    assert "if (pv.dangerous && pv.dangerous.length && !isBin) {" in js
    css = _read("app.css")
    assert ".btn-danger:disabled { background: var(--surface-tint); color: var(--faint);" in css
    # 手机端操作坞压缩为单行：隐藏 分类/目标 小胶囊，保留“已选 + 体积 + 清空选择”
    assert ".sel-chip { display: none; }" in css
    assert ".actionbar-buttons { width: auto; margin-left: auto; }" in css
