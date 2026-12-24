/* PC Cleaner · 主题初始化
 * 在首帧渲染前同步执行，避免深浅色闪烁。显式选择记在 localStorage；
 * 未选择过时跟随系统 prefers-color-scheme。
 */
(function () {
  'use strict';
  var KEY = 'pc_cleaner_theme';
  var saved = '';
  try { saved = localStorage.getItem(KEY) || ''; } catch (err) { /* 隐私模式忽略 */ }
  var theme = saved === 'light' || saved === 'dark'
    ? saved
    : (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  document.documentElement.setAttribute('data-theme', theme);
})();
