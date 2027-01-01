/* PC Cleaner · 本地清理控制台（v0.12.1 · Aurora Glass）
 * 全部原生 JS、无外部依赖。所有来自服务端（文件名、分类说明等）的字符串
 * 都用 textContent 写入 DOM，不使用 innerHTML，避免 XSS。
 */
(() => {
  'use strict';

  // ------------------------------------------------------------------------
  // 基础工具
  // ------------------------------------------------------------------------
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  class ApiError extends Error {
    constructor(message, status, data) {
      super(message);
      this.status = status || 0;
      this.data = data || null;
    }
  }

  const ICON = {
    chevron:
      '<svg viewBox="0 0 16 16" width="14" height="14" fill="none" aria-hidden="true"><path d="M4 6l4 4 4-4" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    check:
      '<svg viewBox="0 0 24 24" width="26" height="26" fill="none" aria-hidden="true"><path d="m6 12.5 4 4 8-9" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    warn:
      '<svg viewBox="0 0 24 24" width="26" height="26" fill="none" aria-hidden="true"><path d="M12 7v6" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/><circle cx="12" cy="16.6" r="1.3" fill="currentColor"/></svg>',
    leaf:
      '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" aria-hidden="true"><path d="M5 15.5C5 9.8 9.2 5.6 18.5 5c.6 0 1 .4 1 1-.3 8.7-4.5 13-11.4 13.3-1.8 0-3.1-.8-3.1-3.8Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="M5.5 18.5c2.5-4.3 5.8-7 10.2-9" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>',
    sparkles:
      '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" aria-hidden="true"><path d="m12 4 1.7 4.6L18 10.3l-4.3 1.7L12 16.6l-1.7-4.6L6 10.3l4.3-1.7L12 4Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/><path d="m18.5 15 .7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7.7-1.8Z" fill="currentColor"/></svg>',
    search:
      '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" aria-hidden="true"><circle cx="10.5" cy="10.5" r="5.8" stroke="currentColor" stroke-width="1.6"/><path d="m15 15 4.4 4.4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
    checkCircle:
      '<svg viewBox="0 0 24 24" width="22" height="22" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="8" stroke="currentColor" stroke-width="1.6"/><path d="m8.5 12.2 2.5 2.5 4.5-5" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    recycle:
      '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" aria-hidden="true"><path d="M4.6 12a7.4 7.4 0 0 1 12.6-5.2M19.4 12a7.4 7.4 0 0 1-12.6 5.2" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/><path d="M17.3 3.5v3.5h-3.5M6.7 20.5V17h3.5" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    trash:
      '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" aria-hidden="true"><path d="M4.5 7.2h15M9.6 7.2V5.4a1.2 1.2 0 0 1 1.2-1.2h2.4a1.2 1.2 0 0 1 1.2 1.2v1.8M6.8 7.2l.9 11a1.6 1.6 0 0 0 1.6 1.4h5.4a1.6 1.6 0 0 0 1.6-1.4l.9-11M10.2 10.8v5M13.8 10.8v5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    // 分组图标（全部为静态 SVG 常量，不接受服务端字符串）
    group: {
      all: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="m12 3.6 8.6 4.6L12 12.8 3.4 8.2 12 3.6Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="m4.3 12 7.7 4.2 7.7-4.2M4.3 15.7 12 19.9l7.7-4.2" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
      system: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="7" y="7" width="10" height="10" rx="2.6" stroke="currentColor" stroke-width="1.6"/><path d="M9.6 3.2v2.4M14.4 3.2v2.4M9.6 18.4v2.4M14.4 18.4v2.4M3.2 9.6h2.4M3.2 14.4h2.4M18.4 9.6h2.4M18.4 14.4h2.4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
      apps: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="4" y="4" width="6.6" height="6.6" rx="2" stroke="currentColor" stroke-width="1.6"/><rect x="13.4" y="4" width="6.6" height="6.6" rx="2" stroke="currentColor" stroke-width="1.6"/><rect x="4" y="13.4" width="6.6" height="6.6" rx="2" stroke="currentColor" stroke-width="1.6"/><rect x="13.4" y="13.4" width="6.6" height="6.6" rx="2" stroke="currentColor" stroke-width="1.6"/></svg>',
      dev: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="3.2" y="5" width="17.6" height="14" rx="3" stroke="currentColor" stroke-width="1.6"/><path d="m7.5 9.9 2.6 2.4-2.6 2.4M12.4 14.8h4.1" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
      downloads: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 3.8v10.4M8 10.4l4 4 4-4M4.5 17.2v1.4a1.4 1.4 0 0 0 1.4 1.4h12.2a1.4 1.4 0 0 0 1.4-1.4v-1.4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
      traces: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M4.4 12a7.6 7.6 0 1 0 2.2-5.4M4.4 4.5v3.5H8" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/><path d="M12 8.2v4l2.7 1.6" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
      shortcuts: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M10.2 13.8a4 4 0 0 0 5.7 0l2.5-2.5a4 4 0 0 0-5.7-5.7l-1.3 1.2" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/><path d="M13.8 10.2a4 4 0 0 0-5.7 0l-2.5 2.5a4 4 0 0 0 5.7 5.7l1.3-1.2" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
      advanced: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M4 8h9.6M18.4 8H20M4 16h1.6M10.4 16H20" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/><circle cx="16" cy="8" r="2.3" stroke="currentColor" stroke-width="1.6"/><circle cx="8" cy="16" r="2.3" stroke="currentColor" stroke-width="1.6"/></svg>',
      default: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M3.5 7.6a2 2 0 0 1 2-2h4l2 2.2h7a2 2 0 0 1 2 2v7.1a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2V7.6Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg>',
    },
    // 分类级图标（v0.12.0）：常用分类用更贴切的轮廓，其余回退到分组图标
    cat: {
      system_temp: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M6.6 3.6h10.8M6.6 20.4h10.8M7.2 3.6c0 3.9 2.3 5.5 4.8 6.9 2.5-1.4 4.8-3 4.8-6.9M7.2 20.4c0-3.9 2.3-5.5 4.8-6.9 2.5 1.4 4.8 3 4.8 6.9" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
      system_logs: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M6.4 3.4h7.2l4 4v13.2H6.4V3.4Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="M13.6 3.4v4h4M9.3 11.6h5.4M9.3 15h5.4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>',
      gpu_caches: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="3.4" y="6" width="17.2" height="12" rx="2.4" stroke="currentColor" stroke-width="1.6"/><circle cx="12" cy="12" r="2.6" stroke="currentColor" stroke-width="1.6"/><path d="M8 3.4V6M16 3.4V6M8 18v2.6M16 18v2.6" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
      wechat_cache: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M4.6 6.4A2.4 2.4 0 0 1 7 4h10a2.4 2.4 0 0 1 2.4 2.4v6.4A2.4 2.4 0 0 1 17 15.2h-6.2L6.4 18.6v-3.4H7a2.4 2.4 0 0 1-2.4-2.4V6.4Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="M8.5 8.9h7M8.5 11.7h4.4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>',
      web_cache: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="8.2" stroke="currentColor" stroke-width="1.6"/><path d="M3.8 12h16.4M12 3.8c2.4 2.2 3.6 4.9 3.6 8.2s-1.2 6-3.6 8.2c-2.4-2.2-3.6-4.9-3.6-8.2s1.2-6 3.6-8.2Z" stroke="currentColor" stroke-width="1.5"/></svg>',
      browser_data: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><circle cx="12" cy="12" r="8.2" stroke="currentColor" stroke-width="1.6"/><path d="M3.8 12h16.4M12 3.8c2.4 2.2 3.6 4.9 3.6 8.2s-1.2 6-3.6 8.2c-2.4-2.2-3.6-4.9-3.6-8.2s1.2-6 3.6-8.2Z" stroke="currentColor" stroke-width="1.5"/></svg>',
      browser_privacy: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M12 3.4 5.2 6v5.2c0 4 2.8 7.4 6.8 9.2 4-1.8 6.8-5.2 6.8-9.2V6L12 3.4Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="m9 12 2.1 2.1 4-4.3" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
      dev_caches: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="m8.2 8.2-3.7 3.8 3.7 3.8M15.8 8.2l3.7 3.8-3.7 3.8M13.4 5.6l-2.8 12.8" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
      database_compact: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><ellipse cx="12" cy="6.4" rx="7" ry="3" stroke="currentColor" stroke-width="1.6"/><path d="M5 6.4v5.2c0 1.6 3.1 3 7 3s7-1.4 7-3V6.4M5 11.6v5.2c0 1.6 3.1 3 7 3s7-1.4 7-3v-5.2" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
      usage_traces: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M3.2 12h3.9l2.1-5.4 3.7 10.8 2.2-5.4h5.7" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
      windows_old: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><rect x="3.6" y="4.4" width="16.8" height="4.2" rx="1.2" stroke="currentColor" stroke-width="1.6"/><path d="M5.2 8.6v9.6a1.6 1.6 0 0 0 1.6 1.6h10.4a1.6 1.6 0 0 0 1.6-1.6V8.6M9.5 12.4h5" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>',
      hidden_installer_backups: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="m12 3.4 8 4.2v8.8l-8 4.2-8-4.2V7.6L12 3.4Z" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/><path d="M4 7.6 12 12l8-4.4M12 12v8.6" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/></svg>',
      recycle_and_diagnostics: '<svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M5.5 9.2V7.6a1.6 1.6 0 0 1 1.6-1.6h8.4a1.6 1.6 0 0 1 1.6 1.6v1.6M14.6 4.4l2.5 1.6-2.5 1.6" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/><path d="M18.5 14.8v1.6a1.6 1.6 0 0 1-1.6 1.6H8.5a1.6 1.6 0 0 1-1.6-1.6v-1.6M9.4 19.6 6.9 18l2.5-1.6" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    },
  };

  function groupIcon(group) {
    return (ICON.group && ICON.group[group]) || ICON.group.default;
  }

  /** 分类级图标优先；未单独设计的分类回退到分组图标。 */
  function categoryIcon(cat) {
    return (ICON.cat && ICON.cat[cat.key]) || groupIcon(cat.group);
  }

  const NOTE_LABELS = { web: '网页版', cli: '命令行', mcp: 'MCP', shred: '粉碎' };

  /** 创建元素。props 中 text 用 textContent；html 仅用于本文件内的受信任静态 SVG。 */
  function el(tag, props, ...children) {
    const node = document.createElement(tag);
    if (props) {
      for (const [key, value] of Object.entries(props)) {
        if (value === null || value === undefined || value === false) continue;
        if (key === 'class') node.className = value;
        else if (key === 'text') node.textContent = value;
        else if (key === 'html') node.innerHTML = value;
        else if (key === 'dataset') Object.assign(node.dataset, value);
        else if (key === 'value') node.value = value;
        else if (key === 'checked') node.checked = Boolean(value);
        else if (key === 'disabled') node.disabled = Boolean(value);
        else if (key.startsWith('on') && typeof value === 'function') {
          node.addEventListener(key.slice(2).toLowerCase(), value);
        } else if (value === true) node.setAttribute(key, '');
        else node.setAttribute(key, String(value));
      }
    }
    append(node, children);
    return node;
  }

  function append(node, children) {
    for (const child of children.flat(Infinity)) {
      if (child === null || child === undefined || child === false) continue;
      node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
  }

  function formatBytes(num) {
    let n = Number(num) || 0;
    if (n < 0) n = 0;
    const units = ['B', 'KB', 'MB', 'GB', 'TB', 'PB'];
    let i = 0;
    while (n >= 1024 && i < units.length - 1) {
      n /= 1024;
      i += 1;
    }
    return i === 0 ? `${Math.round(n)} ${units[i]}` : `${n.toFixed(2)} ${units[i]}`;
  }

  function debounce(fn, ms) {
    let timer = null;
    return (...args) => {
      clearTimeout(timer);
      timer = setTimeout(() => fn(...args), ms);
    };
  }

  // ------------------------------------------------------------------------
  // 主题：浅色 / 深色。首帧由 theme.js 在 CSS 之前写好 data-theme，避免闪烁；
  // 用户点按后写入 localStorage，未选择过时跟随系统偏好。
  // ------------------------------------------------------------------------
  const THEME_KEY = 'pc_cleaner_theme';

  function currentTheme() {
    return document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light';
  }

  function syncThemeUI() {
    const dark = currentTheme() === 'dark';
    const btn = $('#btn-theme');
    if (btn) {
      const label = dark ? '切换到浅色主题' : '切换到深色主题';
      btn.setAttribute('aria-label', label);
      btn.title = label;
    }
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', dark ? '#060b0e' : '#eef4f0');
  }

  function applyTheme(next) {
    document.documentElement.setAttribute('data-theme', next);
    try { localStorage.setItem(THEME_KEY, next); } catch (err) { /* 隐私模式忽略 */ }
    syncThemeUI();
  }

  function prefersReducedMotion() {
    return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  }

  function toggleTheme() {
    const next = currentTheme() === 'dark' ? 'light' : 'dark';
    // 主题切换走 View Transitions：以按钮为圆心做圆形扩散（不支持/减弱动效时直接切）。
    if (typeof document.startViewTransition === 'function' && !prefersReducedMotion()) {
      const btn = $('#btn-theme');
      const rect = btn ? btn.getBoundingClientRect() : null;
      const x = rect ? rect.left + rect.width / 2 : window.innerWidth / 2;
      const y = rect ? rect.top + rect.height / 2 : 0;
      const radius = Math.hypot(
        Math.max(x, window.innerWidth - x),
        Math.max(y, window.innerHeight - y)
      );
      try {
        const transition = document.startViewTransition(() => applyTheme(next));
        transition.ready.then(() => {
          document.documentElement.animate(
            { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`] },
            { duration: 560, easing: 'cubic-bezier(0.22, 0.9, 0.24, 1)', pseudoElement: '::view-transition-new(root)' }
          );
        }).catch(() => { /* 动画快照失败时主题已经切换 */ });
        return;
      } catch (err) { /* 回退到直接切换 */ }
    }
    applyTheme(next);
  }

  // ------------------------------------------------------------------------
  // 状态
  // ------------------------------------------------------------------------
  const S = {
    token: '',
    boot: null,
    bootError: null,
    scan: null,
    scanning: false,
    scanError: null,
    scanLive: null,
    scanGen: 0,
    selected: new Map(), // key -> Set<path>
    expanded: new Set(),
    showRisky: false,
    filter: 'all',
    sort: 'size_desc',
    search: '',
    activeGroup: 'all',
    mode: 'recycle',
    modal: null,
    drawerOpen: false,
    history: null,
    freshList: false, // 扫描刚完成：下一次 renderList 给卡片加错峰入场（只播一次）
  };

  // Hero 中心数字的滚动动画状态（from → to 用 rAF 插值，扫描中/减弱动效时直接写值）
  const heroNumber = { last: null, raf: 0 };

  // ------------------------------------------------------------------------
  // API
  // ------------------------------------------------------------------------
  // v0.10.1：令牌只放在同源 JS 的 sessionStorage / X-PC-Token 请求头里，不用 Cookie。
  // sessionStorage 按 scheme+host+port 隔离；Cookie 不按端口隔离会泄露给同机其他服务。
  function loadToken() {
    let token = '';
    const m = /(?:^#|&)token=([^&]+)/.exec(location.hash || '');
    if (m) {
      try { token = decodeURIComponent(m[1]); } catch (err) { token = ''; }
      if (token) {
        try { sessionStorage.setItem('pc_cleaner_token', token); } catch (err) { /* 忽略 */ }
      }
      try { history.replaceState(null, '', location.pathname + location.search); } catch (err) { /* 忽略 */ }
    }
    if (!token) {
      try { token = sessionStorage.getItem('pc_cleaner_token') || ''; } catch (err) { token = ''; }
    }
    return token;
  }

  async function api(path, options = {}) {
    const method = options.method || 'GET';
    const init = {
      method,
      credentials: 'same-origin',
      headers: { Accept: 'application/json' },
    };
    if (S.token) init.headers['X-PC-Token'] = S.token;
    if (method !== 'GET') {
      init.headers['Content-Type'] = 'application/json';
      init.headers['X-PC-CSRF'] = '1';
      init.body = JSON.stringify(options.body || {});
    }
    let res;
    try {
      res = await fetch(path, init);
    } catch (err) {
      throw new ApiError('无法连接本地服务，请确认启动窗口仍在运行', 0);
    }
    let data = null;
    try {
      data = await res.json();
    } catch (err) {
      data = null;
    }
    if (!res.ok || (data && data.ok === false)) {
      const msg = (data && data.error) || `请求失败（HTTP ${res.status}）`;
      throw new ApiError(msg, res.status, data);
    }
    return data;
  }

  // ------------------------------------------------------------------------
  // Toast
  // ------------------------------------------------------------------------
  function showToast(message, kind = 'info', timeout = 3800) {
    const host = $('#toast-host');
    // 同时只保留最新一条：读取/选择时的连续提示不再堆叠遮挡右侧卡片。
    for (const old of $$('.toast', host)) old.remove();
    const node = el('div', { class: `toast ${kind}`, text: message });
    host.append(node);
    setTimeout(() => {
      node.classList.add('is-leaving');
      setTimeout(() => node.remove(), 240);
    }, timeout);
  }

  // ------------------------------------------------------------------------
  // 选择模型
  // ------------------------------------------------------------------------
  function catByKey(key) {
    if (!S.scan) return null;
    return S.scan.categories.find((c) => c.key === key) || null;
  }

  function selectedPaths(key) {
    return S.selected.get(key) || new Set();
  }

  function totalSelected() {
    let cats = 0;
    let targets = 0;
    let bytes = 0;
    if (!S.scan) return { cats, targets, bytes };
    for (const c of S.scan.categories) {
      const set = S.selected.get(c.key);
      if (!set || !set.size) continue;
      cats += 1;
      targets += set.size;
      for (const t of c.targets) {
        if (set.has(t.path)) bytes += t.size_bytes;
      }
    }
    return { cats, targets, bytes };
  }

  function selectCategory(cat) {
    if (!cat || cat.admin_blocked || !cat.targets.length) return;
    S.selected.set(cat.key, new Set(cat.targets.map((t) => t.path)));
  }

  function deselectCategory(cat) {
    if (cat) S.selected.delete(cat.key);
  }

  function setTargetSelected(cat, path, on) {
    let set = S.selected.get(cat.key);
    if (!set) {
      set = new Set();
      S.selected.set(cat.key, set);
    }
    if (on) set.add(path);
    else set.delete(path);
    if (!set.size) S.selected.delete(cat.key);
  }

  function buildSelection() {
    const out = [];
    if (!S.scan) return out;
    for (const c of S.scan.categories) {
      const set = S.selected.get(c.key);
      if (set && set.size) out.push({ category: c.key, paths: Array.from(set) });
    }
    return out;
  }

  // ------------------------------------------------------------------------
  // 渲染：顶栏 / Hero / 进度条 / 侧栏
  // ------------------------------------------------------------------------
  function renderChrome() {
    const chip = $('#chip-admin');
    if (S.boot) {
      chip.hidden = false;
      chip.textContent = S.boot.admin ? (S.boot.elevated ? '管理员 · UAC' : '管理员') : '标准权限';
      chip.classList.toggle('is-admin', !!S.boot.admin);
      chip.title = S.boot.admin ? '网页版以管理员权限运行' : '网页版以标准权限运行';
      const version = $('#app-version');
      if (version && S.boot.version) version.textContent = `v${S.boot.version}`;
      $('#recycle-size').textContent = S.boot.recycle_bin.size;
      $('#btn-empty-bin').disabled = !(S.boot.recycle_bin.size_bytes > 0);
      $('#mode-note').textContent = S.boot.recycle_available
        ? S.boot.default_mode === 'recycle'
          ? '默认：移入回收站 · 可恢复'
          : '默认：永久删除'
        : '回收站不可用';
      // 系统盘容量（/api/state 的可选只读字段；旧服务端没有 disk 时隐藏整行）
      const diskRow = $('#disk-row');
      const disk = S.boot.disk;
      if (diskRow) {
        if (disk && Number(disk.total_bytes) > 0) {
          diskRow.hidden = false;
          const pct = Math.max(0, Math.min(100, Number(disk.percent_used) || 0));
          $('#disk-drive').textContent = disk.drive ? `${disk.drive} 系统盘` : '系统盘';
          $('#disk-free').textContent = disk.free;
          $('#disk-total').textContent = `共 ${disk.total} · 已用 ${pct.toFixed(1)}%`;
          const usedBar = $('#disk-used');
          usedBar.style.width = `${pct}%`;
          usedBar.classList.toggle('is-high', pct >= 90);
        } else {
          diskRow.hidden = true;
        }
      }
    }
  }

  /** 环形仪表：pct 0-100。SVG 用 pathLength=100，dashoffset 越小弧越长。 */
  function setGauge(pct) {
    const ring = $('#hero-ring');
    if (!ring) return;
    const p = Math.max(0, Math.min(100, Number(pct) || 0));
    ring.style.strokeDashoffset = String(100 - p);
    // 0% 时圆头 linecap 仍会画出一个蓝点；直接隐藏填充弧，避免空状态出现“幽灵圆点”。
    ring.style.opacity = p > 0 ? '1' : '0';
  }

  /** 环形仪表口径：有勾选时 = 已选体积占比；未勾选时 = 推荐清理体积占比。 */
  function selectionPct(sel) {
    const total = S.scan ? S.scan.totals.size_bytes : 0;
    if (!(total > 0)) return 0;
    if (sel && sel.targets > 0) return Math.min(100, Math.round((sel.bytes / total) * 100));
    const rec = Number((S.scan && S.scan.totals.recommended_size_bytes) || 0);
    return rec > 0 ? Math.min(100, Math.round((rec / total) * 100)) : 0;
  }

  /** 推荐方案包含的分类（与 selectRecommended 的候选完全一致）。 */
  function recommendedCats() {
    if (!S.scan) return [];
    return S.scan.categories.filter((c) => c.recommended && !c.admin_blocked && c.target_count > 0);
  }

  /** 当前勾选是否恰好等于整套推荐方案。 */
  function recommendedApplied() {
    const rec = recommendedCats();
    if (!rec.length) return false;
    const sel = totalSelected();
    const targets = rec.reduce((n, c) => n + c.target_count, 0);
    if (sel.targets !== targets || sel.targets === 0) return false;
    return rec.every((c) => selectedPaths(c.key).size === c.target_count);
  }

  /** 「应用推荐方案」按钮文案与状态：它只套用推荐勾选，不执行清理。 */
  function syncRecommendButton() {
    const recBtn = $('#btn-recommend');
    const label = $('#btn-recommend-label');
    if (!recBtn || !label) return;
    recBtn.disabled = !(S.scan && !S.scanning && !S.bootError);
    const applied = recommendedApplied();
    const recBytes = Number((S.scan && S.scan.totals.recommended_size_bytes) || 0);
    let text = '应用推荐方案';
    if (S.scan && recBytes > 0) {
      text = applied ? `已应用推荐 · ${formatBytes(recBytes)}` : `应用推荐方案 · ${formatBytes(recBytes)}`;
    }
    label.textContent = text;
    recBtn.classList.toggle('is-applied', applied);
  }

  /**
   * Hero 中心数字：数值变化用 rAF 平滑滚动（减弱动效 / 无旧数值时直接写值）。
   * 扫描过程中由 renderHero 直接写「扫描中…」或发现体积，不走这里。
   */
  function cancelHeroNumberAnim() {
    if (heroNumber.raf) cancelAnimationFrame(heroNumber.raf);
    heroNumber.raf = 0;
  }

  function setHeroNumber(bytes) {
    const el = $('#hero-size');
    const to = Math.max(0, Number(bytes) || 0);
    if (!el) return;
    const from = heroNumber.last;
    if (!(Number.isFinite(from) && from > 0 && from !== to) || prefersReducedMotion()) {
      cancelHeroNumberAnim();
      el.textContent = formatBytes(to);
      heroNumber.last = to;
      return;
    }
    cancelHeroNumberAnim();
    const start = performance.now();
    const duration = 460;
    const tick = (now) => {
      const t = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      el.textContent = formatBytes(from + (to - from) * eased);
      if (t < 1) {
        heroNumber.raf = requestAnimationFrame(tick);
      } else {
        heroNumber.raf = 0;
        heroNumber.last = to;
        el.textContent = formatBytes(to);
      }
    };
    heroNumber.raf = requestAnimationFrame(tick);
  }

  /**
   * 环形仪表 + 中心数字 + 说明 pill：
   *  - 未勾选：中心 = 可清理总量，弧长 = 推荐方案占比；
   *  - 已勾选：中心 = 已选体积，弧长 = 已选占可清理总量的比例。
   * 扫描进行中由 renderHero 单独驱动「扫描进度」，这里直接返回。
   */
  function updateHeroSelection() {
    if (S.scanning) return;
    const pill = $('#hero-selected');
    if (!S.scan) {
      setGauge(0);
      if (pill) pill.textContent = '';
      return;
    }
    const sel = totalSelected();
    const total = S.scan.totals.size_bytes;
    const pct = selectionPct(sel);
    setGauge(pct);
    const labelEl = $('#hero-gauge-label');
    if (sel.targets > 0) {
      setHeroNumber(sel.bytes);
      labelEl.textContent = '已选空间';
      pill.textContent = `已选 ${pct}% · 共 ${formatBytes(total)}`;
    } else {
      setHeroNumber(total);
      labelEl.textContent = '可清理空间';
      pill.textContent = pct > 0 ? `推荐方案 ${pct}%` : '';
    }
  }

  function renderHero() {
    const card = $('.hero-card');
    const sizeEl = $('#hero-size');
    const catsEl = $('#hero-cats');
    const tgtEl = $('#hero-targets');
    const tag = $('#hero-card-tag');
    const gaugeLabel = $('#hero-gauge-label');
    const selText = $('#hero-selected');
    const recEl = $('#hero-recommended');
    const durEl = $('#hero-duration');
    const modeEl = $('#hero-mode');
    // 操作按钮状态：扫描完成后启用“应用推荐方案”，扫描中禁用“重新扫描”
    const recBtn = $('#btn-recommend');
    recBtn.disabled = !(S.scan && !S.scanning && !S.bootError);
    const scanBtn = $('#btn-scan');
    scanBtn.disabled = S.scanning;
    $('#btn-scan-label').textContent = S.scanning ? '扫描中…' : '重新扫描';
    // v0.10.1：启动完成之前与扫描进行中，禁止切换深度扫描（否则会并发第二个扫描）
    const deepToggle = $('#toggle-deep');
    deepToggle.disabled = !S.boot || S.scanning;
    if (card) card.classList.toggle('is-scanning', !!S.scanning);
    for (const risk of ['safe', 'moderate', 'risky']) {
      const node = document.getElementById(`legend-${risk}`);
      if (node) node.textContent = '';
      const seg = document.getElementById(`risk-seg-${risk}`);
      if (seg) seg.style.width = '0%';
    }
    const riskBar = $('#risk-bar');
    if (riskBar) riskBar.hidden = true;
    if (S.bootError) {
      cancelHeroNumberAnim();
      heroNumber.last = null;
      sizeEl.textContent = '—';
      catsEl.textContent = '服务连接失败';
      tgtEl.textContent = '—';
      tag.textContent = '不可用';
      tag.classList.remove('is-done', 'is-live');
      gaugeLabel.textContent = '可清理空间';
      selText.textContent = '';
      recEl.textContent = '—';
      durEl.textContent = '—';
      modeEl.textContent = '—';
      syncRecommendButton();
      setGauge(0);
      return;
    }
    if (S.scanning) {
      cancelHeroNumberAnim();
      heroNumber.last = null;
      const st = (S.scanLive && S.scanLive.stats) || {};
      const prog = (S.scanLive && S.scanLive.progress) || {};
      const cur = Number(prog.current || 0);
      const total = Number(prog.total || 0);
      const pct = total > 0 ? Math.min(100, Math.round((cur / total) * 100)) : 0;
      sizeEl.textContent = st.size_bytes ? formatBytes(st.size_bytes) : '扫描中…';
      catsEl.textContent = prog.total ? `已扫描 ${prog.current || 0} / ${prog.total} 个分类` : '正在扫描…';
      tgtEl.textContent = `${st.targets || 0} 个目标`;
      tag.textContent = '扫描中';
      tag.classList.remove('is-done');
      tag.classList.add('is-live');
      gaugeLabel.textContent = '扫描进度';
      selText.textContent = total ? `${pct}%` : '';
      recEl.textContent = '—';
      durEl.textContent = '—';
      modeEl.textContent = deepToggle.checked ? '深度扫描' : '标准扫描';
      syncRecommendButton();
      setGauge(pct);
      return;
    }
    tag.classList.remove('is-live');
    gaugeLabel.textContent = '可清理空间';
    if (S.scan) {
      const t = S.scan.totals;
      sizeEl.textContent = formatBytes(t.size_bytes);
      catsEl.textContent = t.categories_with_content
        ? `${t.categories_with_content} 个分类有内容`
        : '没有可清理的内容';
      tgtEl.textContent = `${t.target_count} 个目标`;
      tag.textContent = '扫描完成';
      tag.classList.add('is-done');
      recEl.textContent = formatBytes(t.recommended_size_bytes || 0);
      durEl.textContent = `${Number(S.scan.duration || 0).toFixed(1)} 秒`;
      modeEl.textContent = S.scan.deep ? '深度扫描' : '标准扫描';
      for (const risk of ['safe', 'moderate', 'risky']) {
        const node = document.getElementById(`legend-${risk}`);
        const bytes = S.scan.categories
          .filter((c) => c.risk === risk)
          .reduce((n, c) => n + c.size_bytes, 0);
        if (node) node.textContent = bytes > 0 ? formatBytes(bytes) : '';
        const seg = document.getElementById(`risk-seg-${risk}`);
        if (seg) seg.style.width = t.size_bytes > 0 ? `${((bytes / t.size_bytes) * 100).toFixed(1)}%` : '0%';
      }
      if (riskBar) riskBar.hidden = !(t.size_bytes > 0);
    } else {
      cancelHeroNumberAnim();
      heroNumber.last = null;
      sizeEl.textContent = '—';
      catsEl.textContent = '等待扫描';
      tgtEl.textContent = '— 个目标';
      tag.textContent = '尚未扫描';
      tag.classList.remove('is-done');
      recEl.textContent = '—';
      durEl.textContent = '—';
      modeEl.textContent = '—';
    }
    syncRecommendButton();
    updateHeroSelection();
  }

  function renderScanStrip() {
    const strip = $('#scan-strip');
    if (!S.scanning) {
      strip.hidden = true;
      return;
    }
    strip.hidden = false;
    const job = S.scanLive;
    const p = (job && job.progress) || {};
    const cur = Number(p.current || 0);
    const total = Number(p.total || 0);
    const pct = total > 0 ? Math.min(100, Math.round((cur / total) * 100)) : 0;
    $('#scan-strip-label').textContent = `正在扫描 · ${p.label || '准备中…'}`;
    $('#scan-strip-count').textContent = total ? `${cur} / ${total}` : '';
    $('#scan-bar-fill').style.width = `${pct}%`;
    $('#scan-bar').setAttribute('aria-valuenow', String(pct));
    const st = (job && job.stats) || {};
    $('#scan-live').textContent = st.targets
      ? `已发现 ${st.targets} 个目标 · ${formatBytes(st.size_bytes || 0)} · 已完成 ${st.categories_done || 0}/${st.categories_total || total || 0} 个分类`
      : '正在遍历缓存目录，请稍候…';
  }

  function renderNav() {
    const nav = $('#group-nav');
    nav.replaceChildren();
    if (!S.boot) return;
    const cats = S.scan ? S.scan.categories : [];
    const base = cats.filter((c) => S.showRisky || c.risk !== 'risky');
    const addNav = (group, label, items) => {
      const bytes = items.reduce((s, c) => s + c.size_bytes, 0);
      const btn = el(
        'button',
        {
          class: `nav-item g-${group}${S.activeGroup === group ? ' active' : ''}`,
          type: 'button',
          dataset: { group },
          title: items.length ? `${items.length} 个分类 · ${formatBytes(bytes)}` : '',
          onclick: () => scrollToGroup(group),
        },
        el('span', { class: 'n-icon', 'aria-hidden': 'true', html: groupIcon(group) }),
        el('span', { class: 'n-label', text: label }),
        el('span', { class: 'n-count', text: items.length ? String(items.length) : '' })
      );
      nav.append(btn);
    };
    addNav('all', '全部', base.filter((c) => c.target_count > 0 || c.admin_blocked));
    for (const g of S.boot.group_order) {
      const items = base.filter((c) => c.group === g && (c.target_count > 0 || c.admin_blocked));
      if (items.length) addNav(g, S.boot.group_labels[g] || g, items);
    }
    if (!S.scan) nav.append(el('p', { class: 'side-hint', text: '扫描完成后可按分组快速跳转。' }));
  }

  function scrollToGroup(group) {
    S.activeGroup = group;
    // 只切换 active 类，不重建导航按钮——否则键盘用户的焦点会被丢弃
    for (const btn of $$('#group-nav .nav-item')) {
      btn.classList.toggle('active', btn.dataset.group === group);
    }
    if (group === 'all') {
      $('#category-list').scrollIntoView({ behavior: 'smooth', block: 'start' });
      return;
    }
    const head = document.getElementById(`group-${group}`);
    if (head) head.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  // ------------------------------------------------------------------------
  // 渲染：分类列表
  // ------------------------------------------------------------------------
  function riskBadge(risk) {
    const map = {
      safe: ['risk-safe', '安全'],
      moderate: ['risk-moderate', '谨慎'],
      risky: ['risk-risky', '高风险'],
    };
    const [cls, label] = map[risk] || map.safe;
    return el('span', { class: `badge ${cls}`, text: label });
  }

  function matchesQuery(cat, q) {
    if (cat.label.toLowerCase().includes(q)) return true;
    if (cat.key.toLowerCase().includes(q)) return true;
    if ((cat.note || '').toLowerCase().includes(q)) return true;
    return cat.targets.some(
      (t) =>
        (t.path || '').toLowerCase().includes(q) ||
        (t.label || '').toLowerCase().includes(q) ||
        (t.name || '').toLowerCase().includes(q)
    );
  }

  function sortCats(list) {
    const arr = list.slice();
    if (S.sort === 'size_asc') arr.sort((a, b) => a.size_bytes - b.size_bytes || a.label.localeCompare(b.label, 'zh-CN'));
    else if (S.sort === 'name_asc') arr.sort((a, b) => a.label.localeCompare(b.label, 'zh-CN'));
    else arr.sort((a, b) => b.size_bytes - a.size_bytes || a.label.localeCompare(b.label, 'zh-CN'));
    return arr;
  }

  function renderCard(cat) {
    const sel = selectedPaths(cat.key);
    const allSelected = cat.target_count > 0 && sel.size === cat.target_count;
    const partial = sel.size > 0 && !allSelected;
    const expanded = S.expanded.has(cat.key);
    const groupKey = cat.group || 'apps';
    const card = el('article', {
      class:
        `cat-card g-${groupKey}` +
        (allSelected ? ' is-selected' : '') +
        (cat.admin_blocked ? ' is-blocked' : '') +
        (cat.risk === 'risky' ? ' is-risky' : ''),
      dataset: { key: cat.key },
    });

    const cb = el('input', {
      type: 'checkbox',
      checked: allSelected,
      disabled: cat.admin_blocked || cat.target_count === 0,
      'aria-label': `选择分类：${cat.label}`,
    });
    cb.indeterminate = partial;
    cb.addEventListener('change', () => {
      if (cb.checked) selectCategory(cat);
      else deselectCategory(cat);
      selectionChanged();
    });

    const badges = [riskBadge(cat.risk)];
    if (cat.recommended) badges.push(el('span', { class: 'badge tag-reco', text: '推荐' }));
    if (cat.all_excluded) badges.push(el('span', { class: 'badge tag-optin', text: '需单独选择' }));
    if (cat.admin_blocked) badges.push(el('span', { class: 'badge tag-lock', text: '需要管理员' }));
    else if (cat.requires_admin) badges.push(el('span', { class: 'badge tag-admin', text: '需管理员权限' }));

    const noteText = cat.admin_blocked
      ? '此分类需要管理员权限，当前未提权无法扫描。请以管理员身份重新启动网页版。'
      : cat.note;
    const metrics = cat.admin_blocked
      ? el('div', { class: 'cat-metrics' }, el('div', { class: 'cat-size', text: '—' }), el('div', { class: 'cat-count', text: '已跳过' }))
      : el(
          'div',
          { class: 'cat-metrics' },
          el('div', { class: 'cat-size', text: cat.size }),
          el('div', { class: 'cat-count', text: `${cat.target_count} 个目标` })
        );

    const expandBtn = el('button', {
      class: 'chevron',
      type: 'button',
      'aria-expanded': String(expanded),
      'aria-label': `${expanded ? '收起' : '展开'} ${cat.label} 的目标明细`,
      disabled: cat.admin_blocked || cat.target_count === 0,
      html: ICON.chevron,
    });
    expandBtn.addEventListener('click', () => {
      if (S.expanded.has(cat.key)) S.expanded.delete(cat.key);
      else S.expanded.add(cat.key);
      renderList();
      const again = document.querySelector(`.cat-card[data-key="${CSS.escape(cat.key)}"] .chevron`);
      if (again) again.focus();
    });

    const head = el(
      'div',
      { class: 'cat-head' },
      el('label', { class: 'check' }, cb),
      el('span', { class: 'cat-icon', 'aria-hidden': 'true', html: categoryIcon(cat) }),
      el('div', { class: 'cat-main' }, el('h3', { class: 'cat-title' }, cat.label, ...badges), noteText ? el('p', { class: 'cat-note', title: noteText, text: noteText }) : null),
      el('div', { class: 'cat-side' }, metrics, expandBtn)
    );
    card.append(head);
    if (expanded && cat.target_count > 0 && !cat.admin_blocked) card.append(renderTargets(cat));
    return card;
  }

  function renderTargets(cat) {
    const wrap = el('div', { class: 'targets' });
    const sel = selectedPaths(cat.key);
    wrap.append(
      el(
        'div',
        { class: 'targets-head' },
        el('span', {
          text: `目标明细 · 共 ${cat.target_count} 项${Number(cat.file_count) > 0 ? ` · ${cat.file_count} 个文件` : ''}`,
        }),
        el('span', { class: 'spacer' }),
        el('button', { class: 'link-btn', type: 'button', onclick: () => { selectCategory(cat); selectionChanged(); } }, '全选'),
        el('button', { class: 'link-btn', type: 'button', onclick: () => { deselectCategory(cat); selectionChanged(); } }, '全不选')
      )
    );
    const ul = el('ul', { class: 'target-list' });
    const limit = 150;
    const sorted = cat.targets.slice().sort((a, b) => b.size_bytes - a.size_bytes);
    for (const t of sorted.slice(0, limit)) {
      const cb = el('input', {
        type: 'checkbox',
        checked: sel.has(t.path),
        'aria-label': `选择目标：${t.label || t.name}`,
        dataset: { path: t.path },
      });
      cb.addEventListener('change', () => {
        setTargetSelected(cat, t.path, cb.checked);
        selectionChanged();
      });
      const kindText = t.kind === 'file' ? '文件' : t.action_label || '目录';
      const riskChip = t.risk && t.risk !== cat.risk ? riskBadge(t.risk) : null;
      ul.append(
        el(
          'li',
          { class: 'target-row' },
          el('label', { class: 'check' }, cb),
          el('span', { class: 't-kind', text: kindText }),
          el('div', { class: 't-main' }, el('div', { class: 't-label', text: t.label || t.name }), el('div', { class: 't-path', title: t.path, text: t.path })),
          riskChip,
          el('span', { class: 't-size', text: t.size })
        )
      );
    }
    wrap.append(ul);
    if (cat.targets.length > limit) {
      wrap.append(el('p', { class: 'side-hint', text: `仅显示体积最大的 ${limit} 项目标；“全选/全不选”作用于该分类全部 ${cat.targets.length} 项目标。` }));
    }
    return wrap;
  }

  function renderEmptyFor(empty, ctx) {
    empty.replaceChildren();
    const add = (iconHtml, title, desc) => {
      empty.append(el('div', { class: 'empty-icon', html: iconHtml }), el('h3', { text: title }), el('p', { text: desc }));
    };
    if (ctx.q) {
      add(ICON.search, `没有找到匹配「${ctx.q}」的分类`, '试试更短的关键词，或清空搜索后重新浏览。');
      empty.append(el('button', {
        class: 'link-btn', type: 'button',
        onclick: () => { const input = $('#search'); input.value = ''; S.search = ''; renderList(); input.focus(); },
      }, '清空搜索'));
    } else if (S.filter === 'selected') {
      add(ICON.checkCircle, '还没有选中任何内容', '回到“全部”，勾选分类或展开后逐项挑选。');
      empty.append(el('button', {
        class: 'link-btn', type: 'button',
        onclick: () => { const all = document.querySelector('.filter-btn[data-filter="all"]'); if (all) all.click(); },
      }, '回到「全部」'));
    } else if (S.scan && S.scan.totals.target_count === 0) {
      add(ICON.leaf, '很干净，没有发现可清理的内容', '可以试试开启“深度扫描”，查看更多可清理的缓存。');
      if (!S.scan.deep) {
        empty.append(el('button', {
          class: 'btn btn-primary btn-sm', type: 'button',
          onclick: () => { $('#toggle-deep').checked = true; startScan(); },
        }, '开启深度扫描并重新扫描'));
      }
    } else {
      add(ICON.sparkles, '当前没有可显示的分类', '可以切换筛选条件，或显示高风险分类。');
    }
    if (!S.showRisky && ctx.hiddenRisky > 0) {
      empty.append(
        el('button', {
          class: 'link-btn',
          type: 'button',
          onclick: () => { S.showRisky = true; $('#toggle-risky').checked = true; renderNav(); renderList(); },
        }, `显示 ${ctx.hiddenRisky} 个高风险分类`)
      );
    }
  }

  function renderList() {
    const fresh = S.freshList;
    S.freshList = false;
    const list = $('#category-list');
    list.replaceChildren();
    const empty = $('#empty-state');
    empty.hidden = true;
    empty.replaceChildren();
    if (S.bootError) {
      list.append(
        el('div', { class: 'error-card' },
          el('span', { text: S.bootError.startsWith('需要访问令牌') ? S.bootError : `无法连接本地服务：${S.bootError}` }),
          el('button', { class: 'btn btn-ghost btn-sm', type: 'button', onclick: () => init() }, '重试连接'))
      );
      return;
    }
    if (S.scanError) {
      list.append(
        el('div', { class: 'error-card' },
          el('span', { text: `扫描失败：${S.scanError}` }),
          el('button', { class: 'btn btn-ghost btn-sm', type: 'button', onclick: () => startScan() }, '重试扫描'))
      );
      return;
    }
    if (!S.scan) {
      for (let i = 0; i < 5; i += 1) list.append(el('div', { class: 'skeleton-card' }));
      return;
    }
    const all = S.scan.categories;
    // v0.10.1：只统计“被隐藏且真的有内容”的高风险分类（0 目标的不算，避免空状态自相矛盾）
    const hiddenRisky = all.filter((c) => c.risk === 'risky' && (c.target_count > 0 || c.admin_blocked)).length;
    const shown = all.filter((c) => S.showRisky || c.risk !== 'risky');
    const q = S.search.trim();
    let items = shown.filter((c) => c.target_count > 0 || c.admin_blocked || (q && matchesQuery(c, q)));
    if (S.filter === 'content') items = items.filter((c) => c.target_count > 0);
    if (S.filter === 'selected') items = items.filter((c) => selectedPaths(c.key).size > 0);
    if (q) items = items.filter((c) => matchesQuery(c, q));

    if (!items.length) {
      renderEmptyFor(empty, { q, hiddenRisky });
      empty.hidden = false;
      return;
    }
    const byGroup = new Map();
    for (const c of items) {
      const g = c.group || 'apps';
      if (!byGroup.has(g)) byGroup.set(g, []);
      byGroup.get(g).push(c);
    }
    const order = S.boot.group_order.filter((g) => byGroup.has(g));
    for (const g of byGroup.keys()) if (!order.includes(g)) order.push(g);
    let cardIndex = 0;
    for (const g of order) {
      const groupItems = sortCats(byGroup.get(g));
      const totalBytes = groupItems.reduce((s, c) => s + c.size_bytes, 0);
      list.append(
        el('div', { class: `group-head g-${g}`, id: `group-${g}` },
          el('span', { class: 'group-title' },
            el('span', { class: 'group-icon', 'aria-hidden': 'true', html: groupIcon(g) }),
            el('span', { text: S.boot.group_labels[g] || g })),
          el('span', { class: 'group-line' }),
          el('span', { class: 'group-meta', text: `${groupItems.length} 个分类 · ${formatBytes(totalBytes)}` }))
      );
      for (const c of groupItems) {
        const card = renderCard(c);
        if (fresh) {
          card.classList.add('is-enter');
          card.style.setProperty('--i', String(Math.min(cardIndex, 12)));
        }
        cardIndex += 1;
        list.append(card);
      }
    }
    if (!S.showRisky && hiddenRisky > 0 && !q) {
      list.append(
        el('div', { class: 'hidden-note' },
          el('span', { text: `另有 ${hiddenRisky} 个高风险分类已隐藏（如事件日志、浏览器隐私数据等）。` }),
          el('button', {
            class: 'link-btn', type: 'button',
            onclick: () => { S.showRisky = true; $('#toggle-risky').checked = true; renderNav(); renderList(); },
          }, '显示高风险分类'))
      );
    }
  }

  function syncCards() {
    for (const card of $$('#category-list .cat-card')) {
      const cat = catByKey(card.dataset.key);
      if (!cat) continue;
      const set = selectedPaths(cat.key);
      const box = card.querySelector('.cat-head input[type="checkbox"]');
      if (box) {
        box.checked = cat.target_count > 0 && set.size === cat.target_count;
        box.indeterminate = set.size > 0 && set.size < cat.target_count;
      }
      card.classList.toggle('is-selected', set.size > 0);
      for (const tbox of card.querySelectorAll('.target-row input[type="checkbox"]')) {
        tbox.checked = set.has(tbox.dataset.path);
      }
    }
  }

  function updateSelectionUI() {
    const sel = totalSelected();
    $('#sel-cats').textContent = String(sel.cats);
    $('#sel-targets').textContent = String(sel.targets);
    $('#sel-size').textContent = formatBytes(sel.bytes);
    $('#btn-clear-selection').hidden = sel.targets === 0;
    $('#btn-review').disabled = !(S.scan && sel.targets > 0) || S.scanning;
    // 扫描进行中时环形仪表代表扫描进度；updateHeroSelection 内部会直接返回
    syncRecommendButton();
    updateHeroSelection();
    syncCards();
  }

  function selectionChanged() {
    updateSelectionUI();
    if (S.filter === 'selected') renderList();
  }

  function renderAll() {
    renderChrome();
    renderHero();
    renderScanStrip();
    renderNav();
    renderList();
    updateSelectionUI();
  }

  // ------------------------------------------------------------------------
  // 扫描
  // ------------------------------------------------------------------------
  async function startScan() {
    // v0.10.1：同一页面内不并发多个扫描（按钮在扫描中已禁用，这里兜底）
    if (S.scanning) return;
    const gen = ++S.scanGen;
    S.scan = null;
    S.scanning = true;
    S.scanError = null;
    S.scanLive = null;
    S.selected.clear();
    S.expanded.clear();
    S.activeGroup = 'all';
    renderAll();
    try {
      const started = await api('/api/scan', { method: 'POST', body: { deep: $('#toggle-deep').checked } });
      const job = await pollScan(started.job_id, gen);
      if (!job || gen !== S.scanGen) return;
      S.scanning = false;
      S.scanLive = null;
      S.scan = job.result;
      S.freshList = true;
      renderAll();
      const t = S.scan.totals;
      // v0.10.1：扫描后刷新 /api/state，让回收站占用与管理员状态保持最新
      void refreshBootLight();
      showToast(
        t.target_count
          ? `扫描完成：发现 ${t.target_count} 个目标，约 ${formatBytes(t.size_bytes)}`
          : '扫描完成：没有发现可清理的内容',
        'ok'
      );
    } catch (err) {
      if (gen !== S.scanGen) return;
      S.scanning = false;
      S.scanLive = null;
      S.scanError = err.message || '扫描失败';
      renderAll();
      showToast(S.scanError, 'error');
    }
  }

  async function pollScan(jobId, gen) {
    while (gen === S.scanGen) {
      const res = await api(`/api/jobs/${jobId}`);
      const job = res.job;
      if (gen !== S.scanGen) return null;
      S.scanLive = job;
      renderScanStrip();
      renderHero();
      if (job.status === 'done') return job;
      if (job.status === 'error') throw new ApiError(job.error || '扫描失败', 500, job);
      await sleep(320);
    }
    return null;
  }

  // ------------------------------------------------------------------------
  // 快捷操作
  // ------------------------------------------------------------------------
  function selectRecommended() {
    if (!S.scan || S.scanning) return;
    const rec = recommendedCats();
    if (!rec.length) {
      showToast('没有找到可推荐的清理项');
      return;
    }
    S.selected.clear();
    for (const c of rec) S.selected.set(c.key, new Set(c.targets.map((t) => t.path)));
    selectionChanged();
    if (S.filter === 'content' || S.filter === 'all') renderList();
    const bytes = rec.reduce((s, c) => s + c.size_bytes, 0);
    showToast(`已选中 ${rec.length} 个推荐分类，约 ${formatBytes(bytes)}。核对后点击“核对并清理”。`, 'ok');
  }

  function clearSelection() {
    S.selected.clear();
    selectionChanged();
  }

  // ------------------------------------------------------------------------
  // 弹窗：预览 / 确认 / 执行 / 结果 / 撤销
  // ------------------------------------------------------------------------
  const BG_SELECTORS = ['.topbar', '.page', '.actionbar'];

  // v0.10.1：弹窗/抽屉打开时让背景 inert（键盘与读屏都无法进入背后的控件）
  function updateBackgroundInert() {
    const on = !!S.modal || S.drawerOpen;
    for (const sel of BG_SELECTORS) {
      const node = $(sel);
      if (node) node.inert = on;
    }
  }

  function openModal(trigger) {
    S.modalTrigger = trigger || document.activeElement || null;
    // 轻提示层级高于弹窗：打开弹窗前清掉，避免遮住底部确认按钮。
    for (const node of $$('#toast-host .toast')) node.remove();
    $('#modal-backdrop').hidden = false;
    document.body.classList.add('no-scroll');
    updateBackgroundInert();
    $('#modal').focus({ preventScroll: true });
  }

  function closeModal() {
    const m = S.modal;
    if (!m) return;
    if (m.view === 'running' || m.view === 'undoing') return;
    S.modal = null;
    $('#modal-backdrop').hidden = true;
    $('#modal-body').replaceChildren();
    for (const old of $$('#modal > .modal-foot')) old.remove();
    // v0.10.1：清理方式是一次性选择——取消/关闭后回到默认模式，
    // 避免下次打开时意外沿用上次在弹窗里试过的“永久删除”。
    if (S.boot) S.mode = S.boot.default_mode === 'permanent' ? 'permanent' : 'recycle';
    if (!S.drawerOpen) document.body.classList.remove('no-scroll');
    updateBackgroundInert();
    const trigger = S.modalTrigger;
    S.modalTrigger = null;
    if (trigger && trigger.isConnected && !trigger.disabled) {
      try { trigger.focus({ preventScroll: true }); } catch (err) { /* 忽略 */ }
    }
    let rescan = false;
    if (m.view === 'result' && m.result) {
      if (Number(m.result.deleted || 0) > 0 || (m.result.recycle_bin && m.result.recycle_bin.deleted)) rescan = true;
    }
    if (m.view === 'undo_result' && m.undoResult && Number(m.undoResult.restored_count || 0) > 0) rescan = true;
    if (rescan) {
      showToast('内容已变化，正在刷新扫描结果…');
      startScan();
    }
  }

  function renderModal() {
    const m = S.modal;
    if (!m) return;
    const body = $('#modal-body');
    body.replaceChildren();
    // 上一次渲染把 footer 挪到了 #modal 下（固定在滚动正文之外）；重绘前先清掉。
    for (const old of $$('#modal > .modal-foot')) old.remove();
    const title = $('#modal-title');
    const eyebrow = $('#modal-eyebrow');
    const closeBtn = $('#modal-close');
    const busy = m.view === 'running' || m.view === 'undoing';
    closeBtn.disabled = busy;
    const views = {
      review: ['确认清理', m.recycle_bin ? '清空回收站' : '核对清理内容', renderReview],
      running: ['执行中 · 请保持窗口打开', '正在清理', renderRunning],
      result: ['已完成', '清理结果', renderResult],
      failed: ['清理失败', '清理未完成', renderFailed],
      unknown: ['执行中 · 状态待确认', '清理状态待确认', renderUnknown],
      undoing: ['撤销清理', '正在恢复', renderUndoing],
      undo_result: ['撤销清理', '恢复结果', renderUndoResult],
    };
    const [ey, ti, fn] = views[m.view] || views.review;
    eyebrow.classList.remove('is-warn');
    eyebrow.textContent = ey;
    title.textContent = ti;
    body.append(fn(m));
    // 把弹窗底部操作条移到滚动正文之外：正文滚动时按钮始终可见，且不会盖住正文。
    const foot = body.querySelector('.modal-foot');
    if (foot) $('#modal').append(foot);
    // 焦点保持在对话框内：重绘后原焦点元素被移除（activeElement 落到 body 或
    // 背景控件）时，焦点回到对话框本身，而不是让 Tab 跑到背景页面。
    const modalNode = $('#modal');
    const active = document.activeElement;
    if (!active || active === document.body || !modalNode.contains(active) || active.disabled) {
      modalNode.focus({ preventScroll: true });
    }
  }

  function renderFailed(m) {
    return el('div', {},
      el('div', { class: 'alert danger', text: m.error || '清理任务失败' }),
      el('p', { class: 'run-tip', text: '任务异常中止；已处理的部分仍会写入清理历史（如有）。' }),
      el('div', { class: 'result-actions' },
        el('button', { class: 'btn btn-primary', type: 'button', onclick: () => closeModal() }, '关闭')));
  }

  function renderUnknown(m) {
    return el('div', {},
      el('div', { class: 'alert warning', text: m.error || '暂时无法获取任务状态。' }),
      el('p', { class: 'run-tip', text: '清理任务可能仍在后台进行。“继续查询”只会重新读取任务状态，不会重复执行清理。' }),
      el('div', { class: 'result-actions' },
        el('button', { class: 'btn btn-ghost', type: 'button', onclick: () => closeModal() }, '关闭'),
        el('button', {
          class: 'btn btn-primary', type: 'button',
          onclick: () => {
            if (!m.run || !m.run.jobId) return;
            m.view = 'running';
            m.error = null;
            renderModal();
            trackCleanJob(m, m.run.jobId);
          },
        }, '继续查询')));
  }

  async function openReview(trigger) {
    if (!S.scan || S.scanning) return;
    const selection = buildSelection();
    if (!selection.length) {
      showToast('请先勾选要清理的分类或目标');
      return;
    }
    S.modal = { view: 'review', loading: true, preview: null, error: null, ack: '', recycle_bin: false };
    openModal(trigger);
    renderModal();
    await refreshPreview(selection, S.mode);
  }

  async function openRecycleBinReview(trigger) {
    // v0.10.1：仅清空回收站与扫描快照无关——首次扫描进行中、扫描失败后也能操作。
    S.modal = { view: 'review', loading: true, preview: null, error: null, ack: '', recycle_bin: true };
    openModal(trigger);
    renderModal();
    // v0.10.1：清空回收站与清理方式无关，固定按 recycle 送预览，
    // 否则用户上次切过“永久删除”时危险原因里会多出无关的“永久删除”。
    await refreshPreview([], 'recycle');
  }

  async function refreshPreview(selection, mode) {
    const m = S.modal;
    if (!m) return;
    if (!S.scan && !m.recycle_bin) return;
    m.loading = true;
    m.error = null;
    renderModal();
    try {
      const pv = await api('/api/preview', {
        method: 'POST',
        body: {
          // 清空回收站不需要扫描快照；普通预览必须带最近一次扫描的 scan_id
          scan_id: S.scan ? S.scan.scan_id : '',
          selection,
          mode: m.recycle_bin ? 'recycle' : mode,
          recycle_bin: !!m.recycle_bin,
        },
      });
      if (S.modal !== m) return;
      m.preview = pv;
      m.loading = false;
      renderModal();
    } catch (err) {
      if (S.modal !== m) return;
      m.loading = false;
      m.error = err.message;
      renderModal();
    }
  }

  async function retryPreview() {
    const m = S.modal;
    if (!m) return;
    if (!m.recycle_bin && !S.scan) {
      showToast('扫描结果已失效，请重新扫描');
      return;
    }
    await refreshPreview(m.recycle_bin ? [] : buildSelection(), m.recycle_bin ? 'recycle' : S.mode);
  }

  async function changeMode(mode) {
    const m = S.modal;
    if (!m || !m.preview || m.loading) return;
    if (mode === m.preview.mode) return;
    S.mode = mode;
    m.ack = '';
    await refreshPreview(m.recycle_bin ? [] : buildSelection(), mode);
  }

  function updateAckUI() {
    const m = S.modal;
    if (!m || !m.preview) return;
    const pv = m.preview;
    const ok = !pv.needs_acknowledge || (m.ack || '').trim() === pv.acknowledge_text;
    const hint = $('#ack-hint');
    const input = $('#ack-input');
    const btn = $('#btn-confirm');
    if (hint) {
      hint.textContent = ok ? (pv.needs_acknowledge ? '已确认，可以继续。' : '') : '需完整输入确认文字后才能执行。';
      hint.classList.toggle('is-ok', ok && !!pv.needs_acknowledge);
    }
    if (input) input.classList.toggle('is-ok', ok && !!pv.needs_acknowledge);
    if (btn) btn.disabled = !ok || !!m.loading;
  }

  function tileNode(label, value, hint, cls) {
    return el('div', { class: 'tile' },
      el('div', { class: 'tile-label', text: label }),
      el('div', { class: `tile-value${cls ? ' ' + cls : ''}`, text: value }),
      hint ? el('div', { class: 'tile-hint', text: hint }) : null);
  }

  function renderReview(m) {
    const wrap = el('div', {});
    if (m.error) wrap.append(el('div', { class: 'alert danger', text: m.error }));
    const pv = m.preview;
    if (!pv) {
      if (m.error) {
        // v0.10.1：预览失败后给出路可走——此前永远转圈，只有“取消”。
        wrap.append(el('p', { class: 'run-tip', text: '预览未生成，没有执行任何清理。可以重试预览，或重新扫描后再选。' }));
        wrap.append(el('div', { class: 'modal-foot' },
          el('span', { class: 'foot-note', text: '' }),
          el('button', { class: 'btn btn-ghost', type: 'button', onclick: () => closeModal() }, '取消'),
          el('button', { class: 'btn btn-ghost', type: 'button', onclick: () => { closeModal(); startScan(); } }, '重新扫描'),
          el('button', { class: 'btn btn-primary', type: 'button', disabled: !!m.loading, onclick: () => retryPreview() }, m.loading ? '正在重试…' : '重试预览')));
      } else {
        wrap.append(el('div', { class: 'run-box' },
          el('div', { class: 'run-top' }, el('span', { class: 'spinner' }), el('span', { text: '正在准备预览…' }))));
        wrap.append(el('div', { class: 'modal-foot' },
          el('button', { class: 'btn btn-ghost', type: 'button', onclick: () => closeModal() }, '取消')));
      }
      return wrap;
    }

    const isBin = !!pv.recycle_bin;
    if (isBin) {
      wrap.append(el('div', { class: 'summary-tiles is-single' },
        tileNode('回收站占用', pv.recycle_bin_size, '清空后不可恢复', 'danger')));
    } else {
      wrap.append(el('div', { class: 'summary-tiles' },
        tileNode('分类', String(pv.categories.length), ''),
        tileNode('目标', String(pv.target_count), ''),
        tileNode('预计空间', pv.total_size, '', 'accent')));
    }

    if (!isBin) {
      wrap.append(el('div', { class: 'section-title', text: '清理方式' }));
      const recycleDisabled = !S.boot.recycle_available || !!m.loading;
      const optRecycle = el('label', {
        class: `mode-option${pv.mode === 'recycle' ? ' is-checked' : ''}${recycleDisabled && pv.mode !== 'recycle' ? ' is-disabled' : ''}`,
      },
        el('input', {
          type: 'radio', name: 'clean-mode', value: 'recycle', checked: pv.mode === 'recycle',
          disabled: recycleDisabled || !!m.loading, onchange: () => changeMode('recycle'),
        }),
        el('span', { class: 'mode-icon', 'aria-hidden': 'true', html: ICON.recycle }),
        el('span', {},
          el('span', { class: 'mode-title', text: '移入回收站' }),
          el('span', {
            class: 'mode-desc',
            text: S.boot.recycle_available
              ? '可恢复；清空回收站后才会真正释放空间。'
              : '当前环境不可用（send2trash 缺失）。',
          }))
      );
      const optPermanent = el('label', {
        class: `mode-option is-danger${pv.mode === 'permanent' ? ' is-checked' : ''}${m.loading ? ' is-disabled' : ''}`,
      },
        el('input', {
          type: 'radio', name: 'clean-mode', value: 'permanent', checked: pv.mode === 'permanent',
          disabled: !!m.loading, onchange: () => changeMode('permanent'),
        }),
        el('span', { class: 'mode-icon', 'aria-hidden': 'true', html: ICON.trash }),
        el('span', {},
          el('span', { class: 'mode-title', text: '永久删除' }),
          el('span', { class: 'mode-desc', text: '不可恢复。只在明确不需要这些文件时选择。' }))
      );
      wrap.append(el('div', { class: 'mode-grid' }, optRecycle, optPermanent));
    }

    if (isBin) {
      wrap.append(el('div', { class: 'alert danger', text: `将清空回收站：约 ${pv.recycle_bin_size}（清空后不可恢复）` }));
    }
    // 仅清空回收站时上面已有一条专门的危险说明，不再重复列同义项。
    if (pv.dangerous && pv.dangerous.length && !isBin) {
      wrap.append(el('div', { class: 'alert danger' },
        el('strong', { text: '此操作包含不可恢复的项目：' }),
        el('ul', {}, ...pv.dangerous.map((d) => el('li', { text: d })))));
    }
    if (pv.needs_acknowledge) {
      const input = el('input', {
        id: 'ack-input', type: 'text', autocomplete: 'off', spellcheck: 'false',
        placeholder: `输入「${pv.acknowledge_text}」`, value: m.ack || '',
        'aria-label': `请输入 ${pv.acknowledge_text} 以确认`,
      });
      input.addEventListener('input', () => {
        m.ack = input.value;
        updateAckUI();
      });
      const ok = (m.ack || '').trim() === pv.acknowledge_text;
      wrap.append(el('div', { class: 'ack-field' },
        el('label', { for: 'ack-input', text: `这是不可恢复的操作，请输入「${pv.acknowledge_text}」以继续：` }),
        input,
        el('div', { id: 'ack-hint', class: `ack-hint${ok ? ' is-ok' : ''}`, text: ok ? '已确认，可以继续。' : '需完整输入确认文字后才能执行。' })));
    }

    wrap.append(el('div', { class: 'section-title', text: '将清理的内容' }));
    const groups = el('div', { class: 'review-groups' });
    if (pv.recycle_bin) {
      groups.append(el('div', { class: 'review-group' },
        el('div', { class: 'review-group-left' }, el('span', { class: 'badge risk-risky', text: '不可恢复' }), el('span', { text: '清空回收站' })),
        el('span', { class: 'review-group-size', text: pv.recycle_bin_size })));
    }
    for (const c of pv.categories) {
      groups.append(el('div', { class: 'review-group' },
        el('div', { class: 'review-group-left' },
          riskBadge(c.risk),
          el('span', { class: 'review-group-name', text: c.label }),
          el('span', { class: 'muted small review-group-count', text: `${c.target_count} 个目标` })),
        el('span', { class: 'review-group-size', text: c.size })));
    }
    wrap.append(groups);

    if (pv.items && pv.items.length) {
      const details = el('details', { class: 'items' },
        el('summary', { text: `查看目标明细（${pv.item_count} 项，按体积排序）` }));
      const list = el('div', { class: 'items-list' });
      for (const it of pv.items) {
        list.append(el('div', { class: 'item-row' },
          el('span', { class: 'item-path', title: it.path, text: it.path }),
          el('span', { class: 'item-size', text: it.size })));
      }
      details.append(list);
      if (pv.items_truncated) details.append(el('p', { class: 'side-hint', text: `仅显示前 ${pv.items.length} 项（共 ${pv.item_count} 项）。` }));
      wrap.append(details);
    }

    let confirmText;
    if (isBin) confirmText = `清空回收站 · ${pv.recycle_bin_size}`;
    else if (pv.mode === 'permanent') confirmText = `永久删除 · ${pv.total_size}`;
    else confirmText = `移入回收站 · ${pv.total_size}`;
    const confirmBtn = el('button', {
      id: 'btn-confirm',
      class: `btn ${pv.mode === 'permanent' || isBin || pv.needs_acknowledge ? 'btn-danger' : 'btn-primary'}`,
      type: 'button',
      onclick: () => confirmClean(),
    }, confirmText);
    confirmBtn.disabled = !!m.loading || (pv.needs_acknowledge && (m.ack || '').trim() !== pv.acknowledge_text);

    wrap.append(el('div', { class: 'modal-foot' },
      el('span', { class: 'foot-note', text: m.loading ? '正在更新预览…' : '确认前不会删除任何内容' }),
      el('button', { class: 'btn btn-ghost', type: 'button', onclick: () => closeModal() }, '取消'),
      confirmBtn));
    return wrap;
  }

  async function confirmClean() {
    const m = S.modal;
    if (!m || !m.preview) return;
    if (m.view === 'running' || m.view === 'undoing') return;
    const pv = m.preview;
    if (pv.needs_acknowledge && (m.ack || '').trim() !== pv.acknowledge_text) return;
    m.view = 'running';
    m.error = null;
    m.run = {
      progress: { current: 0, total: Math.max(1, pv.target_count + (pv.recycle_bin ? 1 : 0)), label: '准备清理…' },
      events: [],
      stats: {},
      jobId: null,
    };
    renderModal();
    try {
      const started = await api('/api/clean', {
        method: 'POST',
        body: { preview_id: pv.preview_id, acknowledge: (m.ack || '').trim() },
      });
      m.run.jobId = started.job_id;
      await trackCleanJob(m, started.job_id);
    } catch (err) {
      if (S.modal !== m) return;
      m.view = 'review';
      // v0.10.1：服务端对同一 preview_id 幂等——网络错误后重新点确认不会重复
      // 执行：要么接上已启动的同一个任务，要么这一次真正启动。绝不换新令牌重来。
      m.error = err.status === 0
        ? '与本地服务的连接中断，无法确认请求是否到达。请再次点击确认（同一预览令牌不会重复清理）。'
        : err.message;
      renderModal();
      if (err.status === 400 && /预览/.test(err.message || '')) {
        await refreshPreview(m.recycle_bin ? [] : buildSelection(), m.recycle_bin ? 'recycle' : S.mode);
      }
    }
  }

  async function trackCleanJob(m, jobId) {
    let failures = 0;
    while (S.modal === m) {
      let data;
      try {
        data = await api(`/api/jobs/${jobId}`);
        failures = 0;
      } catch (err) {
        // v0.10.1：轮询偶发失败不能把“已提交的清理”退回成可确认的预览——
        // 那会让用户再次确认、在第一个任务仍在运行时启动第二个清理。
        failures += 1;
        if (failures <= 6) {
          await sleep(Math.min(350 * failures, 1500));
          continue;
        }
        if (S.modal === m) {
          m.view = 'unknown';
          m.error = `暂时无法获取任务状态：${err.message}`;
          m.run = m.run || { events: [], stats: {}, progress: {} };
          m.run.jobId = jobId;
          renderModal();
        }
        return;
      }
      const job = data.job;
      if (job.status === 'running') {
        m.run = m.run || { events: [], stats: {}, progress: {} };
        m.run.jobId = jobId;
        const prevEvents = m.run.events || [];
        m.run.progress = job.progress || m.run.progress || {};
        m.run.events = job.events || prevEvents;
        m.run.stats = job.stats || m.run.stats || {};
        renderModal();
        await sleep(240);
        continue;
      }
      if (job.status === 'done') {
        m.view = 'result';
        m.result = job.result;
        refreshBootLight();
        refreshHistoryBadge();
        renderModal();
        return;
      }
      if (job.status === 'error') {
        m.view = 'failed';
        m.error = job.error || '清理失败';
        renderModal();
        return;
      }
      m.view = 'unknown';
      m.error = `未知的任务状态：${job.status}`;
      if (m.run) m.run.jobId = jobId;
      renderModal();
      return;
    }
  }

  function renderRunning(m) {
    const run = m.run || { progress: {}, events: [], stats: {} };
    const p = run.progress || {};
    const cur = Number(p.current || 0);
    const total = Number(p.total || 1);
    const pct = total > 0 ? Math.min(100, Math.round((cur / total) * 100)) : 0;
    const counts = (run.stats && run.stats.counts) || {};
    const labels = {
      recycle: '进回收站', permanent: '已删除', compact: '已压缩', failed: '失败', skipped_in_use: '占用跳过',
      skipped: '部分清理', vanished: '已消失', partial: '部分成功', partial_recycle: '部分进回收站',
      partial_permanent: '部分删除', partial_mixed: '部分混合', recycle_unavailable: '回收站不可用',
    };
    const parts = Object.entries(counts)
      .filter(([, n]) => Number(n) > 0)
      .map(([k, n]) => `${labels[k] || k} ${n}`)
      .join(' · ');

    const fill = el('div', { class: 'run-bar-fill' });
    fill.style.width = `${pct}%`;
    const ev = el('ul', { class: 'run-events' });
    const events = (run.events || []).slice(-10);
    for (const e of events) ev.append(el('li', { class: e.kind || 'info', text: e.text || '' }));
    if (!events.length) ev.append(el('li', { text: '等待第一个目标完成…' }));

    return el('div', { class: 'run-box' },
      el('div', { class: 'run-top' }, el('span', { class: 'spinner' }), el('span', { class: 'run-label', text: `正在清理… ${cur}/${total}` })),
      el('div', { class: 'run-bar' }, fill),
      el('div', { class: 'run-current', text: p.label || '' }),
      el('div', { class: 'run-counts', text: parts ? `${parts} · 进度 ${pct}%` : `进度 ${pct}%` }),
      ev,
      el('p', { class: 'run-tip', text: '清理完成后会显示结果并写入清理历史；请保持此窗口打开。' }));
  }

  function renderResult(m) {
    const r = m.result || {};
    const wrap = el('div', {});
    if (m.error) wrap.append(el('div', { class: 'alert danger', text: m.error }));

    // v0.10.1：三种口径分别展示——仅压缩数据库（VACUUM，不删数据）、
    // 仅清空回收站、以及普通清理（移入回收站 / 永久删除）。
    const compactOnly = !!r.compact_only || r.mode === 'compact';
    const bin = r.recycle_bin || null;
    const binOnly = r.bin_only === true || (!!bin && Number(r.deleted || 0) === 0 && !compactOnly);
    const failed = Number(r.failed || 0);
    const skipped = Number(r.skipped || 0);
    const skippedInUse = Number(r.skipped_in_use || 0);
    const vanished = Number(r.vanished || 0);
    // 被占用跳过 / 扫描后消失也算“未处理”：全被跳过时不能显示绿勾“清理完成”
    const partial = failed > 0 || skipped > 0 || skippedInUse > 0 || vanished > 0;
    const nothingDone = !compactOnly && !binOnly && Number(r.deleted || 0) === 0 && partial;
    const binFailed = binOnly && !!bin && !!bin.failed;

    let sub;
    let bigText;
    if (compactOnly) {
      sub = '已对 SQLite 数据库执行 VACUUM 压缩（不删除任何数据），只回收空闲页。';
      bigText = Number(r.deleted || 0) === 0 && partial ? '数据库压缩未完成' : `已压缩数据库 ${r.freed}`;
    } else if (binOnly) {
      sub = '回收站内的文件已永久删除，无法恢复。';
      if (bin.failed) bigText = '回收站清空失败';
      else if (bin.deleted) bigText = `已清空回收站 ${formatBytes(bin.freed || 0)}`;
      else bigText = '回收站本来就是空的';
    } else if (nothingDone) {
      sub = r.mode === 'recycle'
        ? '没有目标被清理（可能正被占用或已不存在）；未移动任何文件到回收站。'
        : '没有目标被清理（可能正被占用或已不存在）。';
      bigText = '未清理任何目标';
    } else if (r.mode === 'recycle') {
      sub = '文件已移入回收站，可在清理历史中撤销；清空回收站后才会真正释放空间。';
      bigText = `已移入回收站 ${r.recycled}`;
    } else {
      sub = '文件已被永久删除，无法从回收站恢复。';
      bigText = `已释放 ${r.freed}`;
    }

    let titleText = '清理完成';
    if (binFailed) titleText = '清空回收站失败';
    else if (nothingDone) titleText = '没有清理任何目标';
    else if (partial) titleText = '清理完成，部分项目未处理';
    const showWarn = partial || nothingDone || binFailed;

    // 部分成功 / 全部未处理时，顶部状态标签与主数字都改为警示色（不能仍是“已完成”）。
    if (showWarn) {
      const eyebrow = $('#modal-eyebrow');
      if (eyebrow) {
        eyebrow.textContent = nothingDone || binFailed ? '需要注意' : '部分完成';
        eyebrow.classList.add('is-warn');
      }
    }
    wrap.append(el('div', { class: 'result-hero' },
      el('div', { class: `result-icon${showWarn ? ' warn' : ''}`, html: showWarn ? ICON.warn : ICON.check }),
      el('h3', { class: 'result-title', text: titleText }),
      el('p', { class: 'result-sub', text: sub })));
    wrap.append(el('div', { class: `result-big${showWarn ? ' is-warn' : ''}`, text: bigText }));

    if (bin && !binOnly) {
      if (bin.failed) wrap.append(el('div', { class: 'alert warning', text: '回收站清空失败（可能有文件被占用或权限不足）。' }));
      else if (bin.deleted) wrap.append(el('div', { class: 'alert info', text: `回收站已清空，释放约 ${formatBytes(bin.freed || 0)}。` }));
      else wrap.append(el('div', { class: 'alert info', text: '回收站本来就是空的，无需清空。' }));
    } else if (binOnly && bin.failed) {
      wrap.append(el('div', { class: 'alert warning', text: '回收站清空失败（可能有文件被占用或权限不足）。' }));
    }

    const grid = el('div', { class: 'result-grid' });
    const addTile = (label, value, hint) => {
      grid.append(el('div', { class: 'tile' },
        el('div', { class: 'tile-label', text: label }),
        el('div', { class: 'tile-value', text: String(value) }),
        el('div', { class: 'tile-hint', text: hint })));
    };
    if (compactOnly) {
      addTile('压缩数据库', r.compacted, '个 SQLite 库（VACUUM）');
      if (Number(r.failed || 0)) addTile('失败', r.failed, '个目标未处理');
      if (Number(r.skipped || 0)) addTile('部分清理', r.skipped, '个目录有子项被占用');
      if (Number(r.skipped_in_use || 0)) addTile('占用跳过', r.skipped_in_use, '个目标正被使用');
      if (Number(r.vanished || 0)) addTile('已消失', r.vanished, '个目标已不存在');
      if (Number(r.freed_bytes || 0)) addTile('实际释放', r.freed, '');
    } else if (binOnly) {
      addTile('回收站释放', formatBytes(bin.freed || 0), bin.failed ? '清空失败' : '');
    } else {
      addTile('成功处理', r.deleted, '个目标');
      if (Number(r.compacted || 0)) addTile('压缩数据库', r.compacted, '个 SQLite 库（VACUUM）');
      if (Number(r.skipped || 0)) addTile('部分清理', r.skipped, '个目录有子项被占用');
      if (Number(r.skipped_in_use || 0)) addTile('占用跳过', r.skipped_in_use, '个目标正被使用');
      if (Number(r.failed || 0)) addTile('失败', r.failed, '个目标未处理');
      if (Number(r.vanished || 0)) addTile('已消失', r.vanished, '个目标已不存在');
      if (Number(r.freed_bytes || 0) && (r.mode !== 'recycle' || Number(r.compacted || 0) > 0)) addTile('实际释放', r.freed, '');
    }
    wrap.append(grid);
    if (partial && !nothingDone) {
      const bits = [];
      if (skippedInUse) bits.push(`${skippedInUse} 项正被占用`);
      if (vanished) bits.push(`${vanished} 项在扫描后已不存在`);
      if (skipped) bits.push(`${skipped} 个目录有子项被占用`);
      if (failed) bits.push(`${failed} 项失败`);
      wrap.append(el('p', {
        class: 'result-note',
        text: `未处理：${bits.join('、')}。被占用的文件可稍后重新扫描再试。`,
      }));
    }

    if (r.history_recorded === false) {
      wrap.append(el('div', { class: 'alert warning', text: '本次操作未写入清理历史，无法撤销（enable_history 可能已关闭，或历史落盘失败）。' }));
    }

    const left = el('div', { class: 'left' });
    if (r.undoable && r.session_id) {
      left.append(el('button', { class: 'btn btn-ghost', type: 'button', onclick: () => beginUndo(r.session_id, m) }, '撤销本次清理'));
    }
    left.append(el('button', {
      class: 'link-btn', type: 'button',
      onclick: () => { closeModal(); openDrawer(); },
    }, '查看清理历史'));
    wrap.append(el('div', { class: 'result-actions' },
      left,
      el('button', { class: 'btn btn-primary', type: 'button', onclick: () => closeModal() }, '完成')));
    return wrap;
  }

  function renderUndoing() {
    return el('div', { class: 'run-box' },
      el('div', { class: 'run-top' }, el('span', { class: 'spinner' }), el('span', { class: 'run-label', text: '正在从回收站恢复文件，请稍候…' })),
      el('p', { class: 'run-tip', text: '恢复只会还原到原位置；若原位置已有同名文件则跳过，不会覆盖。' }));
  }

  function renderUndoResult(m) {
    const r = m.undoResult;
    const wrap = el('div', {});
    if (m.error) wrap.append(el('div', { class: 'alert danger', text: m.error }));
    if (r) {
      const okAll = !!r.ok;
      wrap.append(el('div', { class: 'result-hero' },
        el('div', { class: `result-icon${okAll ? '' : ' warn'}`, html: okAll ? ICON.check : ICON.warn }),
        el('h3', { class: 'result-title', text: okAll ? '已全部恢复' : r.restored_count > 0 ? '部分恢复成功' : '未能恢复' }),
        el('p', {
          class: 'result-sub',
          text: r.restored_count > 0
            ? `已从回收站恢复 ${r.restored_count} 项${r.skipped_count ? `，${r.skipped_count} 项未能恢复` : ''}。`
            : '回收站里可能已没有对应记录，或原位置已有同名文件。',
        })));
      wrap.append(el('div', { class: `result-big${okAll ? '' : ' is-warn'}`, text: `${r.restored_count} 项已恢复` }));
      if (r.skipped && r.skipped.length) {
        const box = el('div', { class: 'skip-list' });
        for (const s of r.skipped.slice(0, 50)) box.append(el('div', { class: 'skip-item', text: s }));
        wrap.append(el('div', { class: 'alert warning' }, el('strong', { text: '以下项目被跳过：' }), box));
      }
    }
    const actions = el('div', { class: 'result-actions' });
    if (!r && m.undoJobId) {
      actions.append(el('button', {
        class: 'btn btn-ghost', type: 'button',
        onclick: () => {
          m.view = 'undoing';
          m.error = null;
          renderModal();
          trackUndoJob(m, m.undoJobId);
        },
      }, '重新查询'));
    }
    actions.append(el('button', { class: 'btn btn-primary', type: 'button', onclick: () => closeModal() }, '完成'));
    wrap.append(actions);
    return wrap;
  }

  async function beginUndo(sessionId, fromModal) {
    const m = fromModal || { view: 'undoing', error: null, undoResult: null };
    m.view = 'undoing';
    m.error = null;
    m.undoResult = null;
    S.modal = m;
    if (!fromModal) openModal(document.activeElement);
    renderModal();
    try {
      const started = await api('/api/undo', { method: 'POST', body: { session_id: sessionId } });
      m.undoJobId = started.job_id;
      await trackUndoJob(m, started.job_id);
    } catch (err) {
      if (S.modal !== m) return;
      m.error = err.message;
      m.view = 'undo_result';
      m.undoResult = null;
      renderModal();
    }
  }

  async function trackUndoJob(m, jobId) {
    let failures = 0;
    while (S.modal === m) {
      let data;
      try {
        data = await api(`/api/jobs/${jobId}`);
        failures = 0;
      } catch (err) {
        // v0.10.1：恢复轮询偶发失败同样做有限重试；不把“未知”误报成“未能恢复”。
        failures += 1;
        if (failures <= 6) {
          await sleep(Math.min(350 * failures, 1500));
          continue;
        }
        if (S.modal === m) {
          m.error = `暂时无法获取恢复任务状态：${err.message}`;
          m.view = 'undo_result';
          m.undoResult = null;
          m.undoJobId = jobId;
          renderModal();
        }
        return;
      }
      const job = data.job;
      if (job.status === 'running') {
        await sleep(300);
        continue;
      }
      m.undoJobId = jobId;
      if (job.status === 'done') {
        m.view = 'undo_result';
        m.undoResult = job.result;
        refreshBootLight();
        refreshHistoryBadge();
        renderModal();
        return;
      }
      m.error = job.error || '恢复失败';
      m.view = 'undo_result';
      m.undoResult = null;
      renderModal();
      return;
    }
  }

  // ------------------------------------------------------------------------
  // 历史抽屉
  // ------------------------------------------------------------------------
  async function openDrawer() {
    S.drawerOpen = true;
    $('#drawer-backdrop').hidden = false;
    document.body.classList.add('no-scroll');
    updateBackgroundInert();
    const body = $('#drawer-body');
    body.replaceChildren(el('p', { class: 'history-empty', text: '正在加载清理历史…' }));
    $('#drawer').focus({ preventScroll: true });
    try {
      S.history = await api('/api/history');
      renderDrawer();
    } catch (err) {
      body.replaceChildren(el('div', { class: 'alert danger', text: err.message }));
    }
  }

  function closeDrawer() {
    S.drawerOpen = false;
    $('#drawer-backdrop').hidden = true;
    if (!S.modal) document.body.classList.remove('no-scroll');
    updateBackgroundInert();
    if (!S.modal) {
      const trigger = $('#btn-history');
      if (trigger) {
        try { trigger.focus({ preventScroll: true }); } catch (err) { /* 忽略 */ }
      }
    }
  }

  function renderDrawer() {
    const body = $('#drawer-body');
    body.replaceChildren();
    const sessions = (S.history && S.history.sessions) || [];
    if (!sessions.length) {
      body.append(el('div', { class: 'history-empty' },
        el('div', { class: 'empty-icon', html: ICON.leaf }),
        el('p', { text: '还没有清理记录。完成一次清理后，可以在这里查看并撤销。' })));
      return;
    }
    // 历史汇总：按当前列出的记录（最多 60 条）累加，清理次数取服务端 total。
    const sum = { deleted: 0, freed: 0, recycled: 0 };
    for (const s of sessions) {
      sum.deleted += Number(s.deleted) || 0;
      sum.freed += Number(s.freed_bytes) || 0;
      sum.recycled += Number(s.recycled_bytes) || 0;
    }
    const totalCount = Number((S.history && S.history.total) || sessions.length);
    body.append(el('div', {
      class: 'history-summary',
      title: `按当前列出的 ${sessions.length} 条记录汇总`,
    },
      el('div', { class: 'hs-item' }, el('span', { text: '清理次数' }), el('strong', { text: String(totalCount) })),
      el('div', { class: 'hs-item' }, el('span', { text: '处理目标' }), el('strong', { text: String(sum.deleted) })),
      el('div', { class: 'hs-item' }, el('span', { text: '已释放' }), el('strong', { text: formatBytes(sum.freed) })),
      el('div', { class: 'hs-item' }, el('span', { text: '进回收站' }), el('strong', { text: formatBytes(sum.recycled) })),
    ));
    for (const s of sessions) {
      const item = el('div', { class: 'history-item' });
      const top = el('div', { class: 'history-top' });
      top.append(el('span', { class: 'history-time', text: s.ts || '—' }));
      const modeInfo = s.mode === 'recycle'
        ? ['risk-safe', '回收站']
        : s.mode === 'compact' ? ['risk-safe', '数据库压缩'] : ['risk-moderate', '永久删除'];
      top.append(el('span', { class: `badge ${modeInfo[0]}`, text: modeInfo[1] }));
      if (s.note) top.append(el('span', { class: 'chip', text: NOTE_LABELS[s.note] || s.note }));
      if (s.undone) top.append(el('span', { class: 'badge badge-undone', text: '已撤销' }));
      if (s.interrupted) top.append(el('span', { class: 'badge risk-risky', text: '已中断' }));
      item.append(top);

      const stats = [`处理 ${s.deleted} 个目标`];
      if (s.recycled_bytes) stats.push(`进回收站 ${s.recycled}`);
      if (s.freed_bytes) stats.push(`释放 ${s.freed}`);
      if (s.skipped) stats.push(`部分清理 ${s.skipped}`);
      if (s.failed) stats.push(`失败 ${s.failed}`);
      if (s.skipped_in_use) stats.push(`占用跳过 ${s.skipped_in_use}`);
      if (s.vanished) stats.push(`已消失 ${s.vanished}`);
      item.append(el('div', { class: 'history-stats', text: stats.join(' · ') }));

      if (s.categories && s.categories.length) {
        const cats = el('div', { class: 'history-cats' });
        for (const c of s.categories.slice(0, 8)) {
          const known = catByKey(c);
          cats.append(el('span', {
            class: 'chip',
            title: known ? `${known.label}（${c}）` : c,
            text: known ? known.label : c === 'recycle_bin' ? '清空回收站' : c,
          }));
        }
        if (s.categories.length > 8) cats.append(el('span', { class: 'chip', text: `+${s.categories.length - 8}` }));
        item.append(cats);
      }
      if (s.can_undo) {
        item.append(el('div', { class: 'history-actions' },
          el('button', {
            class: 'btn btn-ghost btn-sm', type: 'button',
            onclick: () => { closeDrawer(); beginUndo(s.session_id); },
          }, '撤销此清理')));
      }
      body.append(item);
    }
  }

  // ------------------------------------------------------------------------
  // 轻量状态刷新
  // ------------------------------------------------------------------------
  async function refreshBootLight() {
    try {
      S.boot = await api('/api/state');
      renderChrome();
    } catch (err) {
      /* 忽略：不阻断当前结果展示 */
    }
  }

  async function refreshHistoryBadge() {
    try {
      const h = await api('/api/history');
      S.history = h;
      const pill = $('#history-count');
      const n = Number(h.total || 0);
      pill.textContent = String(n);
      pill.hidden = n === 0;
      if (S.drawerOpen) renderDrawer();
    } catch (err) {
      /* 忽略 */
    }
  }

  // ------------------------------------------------------------------------
  // 事件绑定与启动
  // ------------------------------------------------------------------------
  function bindEvents() {
    $('#btn-theme').addEventListener('click', toggleTheme);
    $('#btn-recommend').addEventListener('click', selectRecommended);
    $('#btn-scan').addEventListener('click', () => startScan());
    $('#toggle-deep').addEventListener('change', () => startScan());
    $('#toggle-risky').addEventListener('change', (ev) => {
      S.showRisky = ev.target.checked;
      renderNav();
      renderList();
      updateSelectionUI();
    });
    $('#search').addEventListener('input', debounce((ev) => {
      S.search = String(ev.target.value || '').trim().toLowerCase();
      renderList();
    }, 120));
    $$('.filter-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        $$('.filter-btn').forEach((b) => b.classList.remove('active'));
        btn.classList.add('active');
        S.filter = btn.dataset.filter || 'all';
        renderList();
        updateSelectionUI();
      });
    });
    $('#sort').addEventListener('change', (ev) => {
      S.sort = ev.target.value;
      renderList();
      updateSelectionUI();
    });
    $('#btn-clear-selection').addEventListener('click', clearSelection);
    $('#btn-review').addEventListener('click', () => openReview($('#btn-review')));
    $('#btn-empty-bin').addEventListener('click', () => openRecycleBinReview($('#btn-empty-bin')));
    $('#btn-history').addEventListener('click', openDrawer);

    $('#modal-close').addEventListener('click', closeModal);
    $('#modal-backdrop').addEventListener('mousedown', (ev) => {
      if (ev.target === $('#modal-backdrop')) closeModal();
    });
    const drawerBackdrop = $('#drawer-backdrop');
    drawerBackdrop.addEventListener('mousedown', (ev) => {
      if (ev.target === drawerBackdrop) closeDrawer();
    });
    $('#drawer-close').addEventListener('click', closeDrawer);

    document.addEventListener('keydown', (ev) => {
      // Ctrl+K / ⌘K：聚焦搜索框（弹窗/抽屉打开时不抢焦点）
      if ((ev.ctrlKey || ev.metaKey) && !ev.altKey && (ev.key === 'k' || ev.key === 'K')) {
        if (S.modal || S.drawerOpen) return;
        ev.preventDefault();
        const search = $('#search');
        if (search) { search.focus(); search.select(); }
        return;
      }
      if (ev.key === 'Tab') {
        // v0.10.1：弹窗/抽屉内的焦点陷阱（Tab 在首尾循环，不进入背景页面）
        const root = S.modal ? $('#modal') : S.drawerOpen ? $('#drawer') : null;
        if (!root) return;
        const focusables = $$('button, [href], input, select, textarea, summary, [tabindex]:not([tabindex="-1"])', root)
          .filter((elx) => !elx.disabled && elx.getClientRects().length > 0);
        if (!focusables.length) {
          ev.preventDefault();
          root.focus({ preventScroll: true });
          return;
        }
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        const active = document.activeElement;
        if (ev.shiftKey && (active === first || !root.contains(active))) {
          ev.preventDefault();
          last.focus();
        } else if (!ev.shiftKey && (active === last || !root.contains(active))) {
          ev.preventDefault();
          first.focus();
        }
        return;
      }
      // 搜索框内按 Esc：退出搜索，而不是关闭其它东西
      if (ev.key === 'Escape' && !S.modal && !S.drawerOpen && document.activeElement === $('#search')) {
        document.activeElement.blur();
        return;
      }
      if (ev.key !== 'Escape') return;
      if (S.drawerOpen) {
        closeDrawer();
      } else if (S.modal) {
        closeModal();
      }
    });
    window.addEventListener('beforeunload', (ev) => {
      if (S.modal && (S.modal.view === 'running' || S.modal.view === 'undoing')) {
        ev.preventDefault();
        ev.returnValue = '';
      }
    });
  }

  let bound = false;

  async function init() {
    // v0.10.1：事件只绑定一次——重试连接时不能重复 addEventListener，
    // 否则一次点击会触发两次处理（例如推荐/审查被请求两遍）。
    if (!bound) {
      bindEvents();
      bound = true;
    }
    syncThemeUI();
    S.token = loadToken();
    if (!S.token) {
      S.bootError = '需要访问令牌：请回到启动窗口，复制完整的访问地址（含 #token=…）重新打开，或重新运行 --web。';
      renderAll();
      return;
    }
    try {
      S.boot = await api('/api/state');
      S.bootError = null;
    } catch (err) {
      S.bootError = err.message;
      renderAll();
      return;
    }
    S.mode = S.boot.default_mode === 'permanent' ? 'permanent' : 'recycle';
    S.showRisky = !!S.boot.show_risky_default;
    $('#toggle-deep').checked = !!S.boot.deep_default;
    $('#toggle-risky').checked = S.showRisky;
    renderAll();
    refreshHistoryBadge();
    // v0.10.1：仅首次启动自动扫描；重试连接时若已有扫描在跑/已扫过，不再叠加新扫描
    if (S.scanGen === 0 && !S.scanning) await startScan();
    void refreshBootLight();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => { void init(); });
  } else {
    void init();
  }
})();
