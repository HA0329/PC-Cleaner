# 规则可信度审计（v0.9.25）

> 本文由 `tools/audit_rules.py` 从 `pc_cleaner/rules.json` 生成，请勿手工编辑。
> 审计目标是“规则是否有可追溯的依据、是否标清风险”，不是在 Windows 上逐条复验路径。

## 方法与边界

- 证据等级：`high` = 厂商文档/官方路径 + 可重建缓存；`medium` = 上游规则/实机观察 + 明确保护；`low` = 系统敏感或尚未充分核验。
- 所有路径仍由 Windows 扫描器按环境变量展开；本审计只做静态检查，不执行删除。
- 事件日志（`.evtx`）单独放在 `forensic_logs`：它不是缓存，删除会破坏审计/排障证据，默认不选。
- `confidence` 是保守评级，不把“没在 Windows 上复验”的规则冒充 high。

## 汇总

| 指标 | 数值 |
| --- | --- |
| 分类 | 40 |
| 目标 | 390 |
| 有证据分类 | 40 |
| high / medium / low | 3 / 31 / 6 |
| safe / moderate / risky 分类 | 11 / 22 / 7 |
| 低置信度分类 | downloads, forensic_logs, extreme_stealth, virtualization_caches, remote_desktop_caches, app_caches_extra |

## 证据来源

| ID | 类型 | 名称 | 链接 |
| --- | --- | --- | --- |
| `local-observation` | local-observation | 项目历史中的 Windows 实机观察 | （项目内记录） |
| `bleachbit` | upstream-rule | BleachBit cleaners | https://github.com/bleachbit/bleachbit |
| `dism-plus-plus` | upstream-rule | Dism++ 空间回收规则 | https://github.com/Chuyu-Team/Dism-Multi-language |
| `microsoft-learn` | vendor-doc | Microsoft Learn Windows 文档 | https://learn.microsoft.com/windows/ |
| `mozilla-support` | vendor-doc | Mozilla Support：Firefox 配置与缓存位置 | https://support.mozilla.org/ |
| `opera-support` | vendor-doc | Opera 官方论坛：缓存目录 | https://forums.opera.com/topic/10900/cache-folder-for-o30/1 |
| `zoom-support` | vendor-doc | Zoom Support：清除缓存与 Cookie | https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0079998 |
| `vmware-support` | vendor-doc | VMware 官方知识库 | https://kb.vmware.com/ |
| `docker-docs` | vendor-doc | Docker Desktop 文档 | https://docs.docker.com/desktop/ |
| `todesk-support` | vendor-doc | ToDesk 官方支持 | https://www.todesk.com/ |
| `sunlogin-support` | vendor-doc | 向日葵远程控制服务支持 | https://sunlogin.oray.com/ |
| `anydesk-support` | vendor-doc | AnyDesk 支持中心 | https://support.anydesk.com/ |
| `teamviewer-support` | vendor-doc | TeamViewer 支持 | https://www.teamviewer.com/en/support/ |
| `slack-support` | vendor-doc | Slack Help Center | https://slack.com/help |
| `discord-support` | vendor-doc | Discord 支持：清理缓存 | https://support.discord.com/hc/en-us/articles/31623498041623 |
| `microsoft-store-support` | vendor-doc | Microsoft Store 缓存重置说明 | https://support.microsoft.com/windows/free-up-drive-space-in-windows |
| `onedrive-support` | vendor-doc | OneDrive 支持 | https://support.microsoft.com/onedrive |
| `microsoft-teams-support` | vendor-doc | Microsoft Teams 支持 | https://support.microsoft.com/teams |
| `notion-support` | vendor-doc | Notion Help Center | https://www.notion.com/help |
| `obsidian-support` | vendor-doc | Obsidian Help | https://help.obsidian.md/ |
| `signal-support` | vendor-doc | Signal Support | https://support.signal.org/ |
| `microsoft-iis` | vendor-doc | Microsoft IIS 文档 | https://learn.microsoft.com/iis/ |

## 分类总表

| 分类 | 名称 | 风险 | 目标 | 置信度 | 来源 | 闸门 |
| --- | --- | --- | ---: | --- | --- | --- |
| `system_temp` | 系统临时文件 | safe | 8 | high | `microsoft-learn`, `bleachbit`, `local-observation` | — |
| `gpu_caches` | GPU 着色器缓存 | safe | 9 | high | `local-observation`, `bleachbit` | — |
| `nvidia_app_cache` | NVIDIA 应用缓存 | safe | 3 | medium | `local-observation` | — |
| `web_cache` | 浏览器/网页缓存 | safe | 31 | high | `mozilla-support`, `opera-support`, `bleachbit`, `local-observation` | — |
| `wechat_cache` | 微信运行缓存 | safe | 16 | medium | `local-observation` | — |
| `office_caches` | 办公软件缓存 | safe | 3 | medium | `local-observation` | — |
| `media_caches` | 多媒体设计软件缓存 | safe | 2 | medium | `local-observation` | — |
| `comm_caches` | 通信工具缓存 | safe | 7 | medium | `zoom-support`, `local-observation` | — |
| `game_caches` | 游戏平台缓存 | moderate | 10 | medium | `local-observation` | — |
| `game_runtime_cache` | 游戏运行时缓存 | moderate | 6 | medium | `local-observation` | — |
| `live_stream_cache` | 直播伴侣/电竞平台缓存 | moderate | 9 | medium | `local-observation` | — |
| `dev_caches` | 开发工具缓存 | moderate | 34 | medium | `local-observation`, `bleachbit` | 不随 --all |
| `downloads_temp` | 未完成下载/下载残片 | moderate | 5 | medium | `local-observation` | — |
| `downloads_installers` | 下载的安装包/镜像/压缩包 | moderate | 9 | medium | `local-observation` | 不随 --all |
| `downloads_extracted` | 已解压的下载压缩包 | moderate | 3 | medium | `local-observation` | 不随 --all |
| `downloads` | 下载/旧文件 | risky | 1 | low | `local-observation` | — |
| `system_admin` | 系统深度清理(需管理员) | moderate | 20 | medium | `microsoft-learn`, `dism-plus-plus`, `local-observation` | 管理员 |
| `forensic_logs` | Windows 事件日志(高风险) | risky | 3 | low | `microsoft-learn`, `dism-plus-plus`, `local-observation` | 管理员 / 不随 --all |
| `system_wer` | Windows 错误报告归档(需管理员) | moderate | 3 | medium | `microsoft-learn`, `dism-plus-plus` | 管理员 |
| `system_logs` | 系统日志与诊断残留 | moderate | 31 | medium | `microsoft-learn`, `dism-plus-plus`, `local-observation` | 管理员 |
| `windows_old` | 旧版 Windows 残留 | risky | 1 | medium | `microsoft-learn`, `dism-plus-plus` | 管理员 |
| `dev_purge` | 项目构建产物(高风险) | risky | 1 | medium | `bleachbit`, `local-observation` | — |
| `browser_privacy` | 浏览器隐私数据(高风险) | risky | 9 | medium | `bleachbit`, `local-observation` | — |
| `browser_data` | 浏览器站点数据(高风险) | risky | 27 | medium | `bleachbit`, `mozilla-support`, `local-observation` | — |
| `database_compact` | 浏览器数据库压缩 | moderate | 12 | medium | `bleachbit`, `local-observation` | — |
| `webview2_caches` | WebView2 嵌入式浏览器缓存 | moderate | 8 | medium | `microsoft-learn`, `local-observation` | — |
| `hidden_installer_backups` | 隐蔽的安装包/升级残留 | moderate | 2 | medium | `microsoft-learn`, `dism-plus-plus` | 管理员 |
| `recycle_and_diagnostics` | 回收站与诊断日志(ETL) | moderate | 3 | medium | `microsoft-learn`, `dism-plus-plus` | 管理员 |
| `cloud_app_hidden` | 云盘与商店应用缓存 | safe | 4 | medium | `microsoft-learn`, `local-observation` | — |
| `cloud_reauth` | OneDrive 重新授权缓存 | moderate | 1 | medium | `microsoft-learn`, `local-observation` | 不随 --all |
| `java_rdp_legacy` | Java/远程桌面缓存 | safe | 2 | medium | `local-observation` | — |
| `rdp_legacy_cache` | 远程桌面旧版缓存(用户文档) | moderate | 1 | medium | `microsoft-learn`, `local-observation` | 不随 --all |
| `crash_telemetry` | 崩溃上报与遥测数据 | safe | 3 | medium | `microsoft-learn`, `local-observation` | — |
| `extreme_stealth` | 变态级隐蔽缓存(系统账户/下载中断/媒体应用) | moderate | 13 | low | `local-observation`, `dism-plus-plus` | 管理员 |
| `broken_shortcuts` | 失效快捷方式 | risky | 3 | medium | `local-observation` | — |
| `usage_traces` | 使用痕迹 | moderate | 3 | medium | `microsoft-learn`, `local-observation` | 不随 --all |
| `virtualization_caches` | 虚拟机/容器缓存 | moderate | 12 | low | `local-observation`, `vmware-support`, `docker-docs` | 管理员 / 不随 --all |
| `remote_desktop_caches` | 远程控制日志 | moderate | 12 | low | `local-observation`, `todesk-support`, `sunlogin-support`, `anydesk-support`, `teamviewer-support` | 管理员 / 不随 --all |
| `collab_app_caches` | 协作/商店应用缓存 | moderate | 20 | medium | `slack-support`, `discord-support`, `microsoft-store-support`, `onedrive-support`, `microsoft-teams-support`, `notion-support`, `obsidian-support`, `signal-support`, `local-observation` | 不随 --all |
| `app_caches_extra` | 应用/游戏缓存补充 | moderate | 40 | low | `local-observation`, `bleachbit` | 不随 --all |

## 390 条目标明细

| # | 分类 | 类型 | 路径 / 模式 | 说明 | 为什么可信 | 标记 |
| ---: | --- | --- | --- | --- | --- | --- |
| 1 | `system_temp` | clear_dir | %TEMP% | 用户临时文件 | 用户级临时文件、CrashDumps、Explorer 缩略图/图标缓存、WebCache、用户 WER 与字体缓存。最近文档/跳转列表已归 usage_traces，不在本类；默认清理的是可重建内容。 | — |
| 2 | `system_temp` | clear_dir | %LOCALAPPDATA%/CrashDumps | 崩溃转储缓存 | 用户级临时文件、CrashDumps、Explorer 缩略图/图标缓存、WebCache、用户 WER 与字体缓存。最近文档/跳转列表已归 usage_traces，不在本类；默认清理的是可重建内容。 | 占用跳过 |
| 3 | `system_temp` | glob_files | %LOCALAPPDATA%/Microsoft/Windows/Explorer :: thumbcache_*.db | 缩略图缓存 | 用户级临时文件、CrashDumps、Explorer 缩略图/图标缓存、WebCache、用户 WER 与字体缓存。最近文档/跳转列表已归 usage_traces，不在本类；默认清理的是可重建内容。 | 占用跳过 |
| 4 | `system_temp` | glob_files | %LOCALAPPDATA%/Microsoft/Windows/Explorer :: iconcache_*.db | 图标缓存 | 用户级临时文件、CrashDumps、Explorer 缩略图/图标缓存、WebCache、用户 WER 与字体缓存。最近文档/跳转列表已归 usage_traces，不在本类；默认清理的是可重建内容。 | 占用跳过 |
| 5 | `system_temp` | clear_dir | %LOCALAPPDATA%/Microsoft/Windows/WebCache | 网页窗口缓存 | 用户级临时文件、CrashDumps、Explorer 缩略图/图标缓存、WebCache、用户 WER 与字体缓存。最近文档/跳转列表已归 usage_traces，不在本类；默认清理的是可重建内容。 | 占用跳过 |
| 6 | `system_temp` | clear_dir | %LOCALAPPDATA%/Microsoft/Windows/WER | Windows 错误报告 | 用户级临时文件、CrashDumps、Explorer 缩略图/图标缓存、WebCache、用户 WER 与字体缓存。最近文档/跳转列表已归 usage_traces，不在本类；默认清理的是可重建内容。 | 占用跳过 |
| 7 | `system_temp` | clear_dir | %LOCALAPPDATA%/Microsoft/Windows/Caches | Windows 图标/字体缓存 | 用户级临时文件、CrashDumps、Explorer 缩略图/图标缓存、WebCache、用户 WER 与字体缓存。最近文档/跳转列表已归 usage_traces，不在本类；默认清理的是可重建内容。 | deep / 占用跳过 |
| 8 | `system_temp` | clear_dir | %LOCALAPPDATA%/Microsoft/FontCache/4/CloudFonts | 系统云端字体缓存 | 用户级临时文件、CrashDumps、Explorer 缩略图/图标缓存、WebCache、用户 WER 与字体缓存。最近文档/跳转列表已归 usage_traces，不在本类；默认清理的是可重建内容。 | deep / 占用跳过 |
| 9 | `gpu_caches` | clear_dir | %LOCALAPPDATA%/NVIDIA/DXCache | NVIDIA DXCache | NVIDIA/AMD/Intel/DirectX 着色器、计算与持久缓存；驱动和游戏会自动重建。只清缓存目录，不碰驱动安装目录。 | 占用跳过 |
| 10 | `gpu_caches` | clear_dir | %LOCALAPPDATA%/NVIDIA/GLCache | NVIDIA GLCache | NVIDIA/AMD/Intel/DirectX 着色器、计算与持久缓存；驱动和游戏会自动重建。只清缓存目录，不碰驱动安装目录。 | 占用跳过 |
| 11 | `gpu_caches` | clear_dir | %LOCALAPPDATA%/AMD/DXCache | AMD DXCache | NVIDIA/AMD/Intel/DirectX 着色器、计算与持久缓存；驱动和游戏会自动重建。只清缓存目录，不碰驱动安装目录。 | 占用跳过 |
| 12 | `gpu_caches` | clear_dir | %LOCALAPPDATA%/AMD/GLCache | AMD GLCache | NVIDIA/AMD/Intel/DirectX 着色器、计算与持久缓存；驱动和游戏会自动重建。只清缓存目录，不碰驱动安装目录。 | 占用跳过 |
| 13 | `gpu_caches` | clear_dir | %LOCALAPPDATA%/D3DSCache | DirectX 着色器缓存(D3DSCache) | NVIDIA/AMD/Intel/DirectX 着色器、计算与持久缓存；驱动和游戏会自动重建。只清缓存目录，不碰驱动安装目录。 | 占用跳过 |
| 14 | `gpu_caches` | clear_dir | %PROGRAMDATA%/NVIDIA Corporation/NV_Cache | NVIDIA NV_Cache 缓存 | NVIDIA/AMD/Intel/DirectX 着色器、计算与持久缓存；驱动和游戏会自动重建。只清缓存目录，不碰驱动安装目录。 | 占用跳过 |
| 15 | `gpu_caches` | clear_dir | %USERPROFILE%/AppData/LocalLow/NVIDIA/DXCache | NVIDIA DXCache(LocalLow) | NVIDIA/AMD/Intel/DirectX 着色器、计算与持久缓存；驱动和游戏会自动重建。只清缓存目录，不碰驱动安装目录。 | 占用跳过 |
| 16 | `gpu_caches` | clear_dir | %LOCALAPPDATA%/Intel/ShaderCache | Intel 着色器缓存 | NVIDIA/AMD/Intel/DirectX 着色器、计算与持久缓存；驱动和游戏会自动重建。只清缓存目录，不碰驱动安装目录。 | 占用跳过 |
| 17 | `gpu_caches` | clear_dir | %LOCALAPPDATA%/NVIDIA/ComputeCache | NVIDIA 计算缓存(ComputeCache) | NVIDIA/AMD/Intel/DirectX 着色器、计算与持久缓存；驱动和游戏会自动重建。只清缓存目录，不碰驱动安装目录。 | 占用跳过 |
| 18 | `nvidia_app_cache` | clear_dir | %LOCALAPPDATA%/NVIDIA Corporation/NVIDIA App/CefCache | NVIDIA App 界面缓存 | NVIDIA App / Overlay 的 CEF 界面缓存与 ApplicationOntology 应用识别缓存；不含驱动、设置和游戏配置。 | 占用跳过 |
| 19 | `nvidia_app_cache` | clear_dir | %LOCALAPPDATA%/NVIDIA Corporation/NVIDIA Overlay/CefCache | NVIDIA Overlay 界面缓存 | NVIDIA App / Overlay 的 CEF 界面缓存与 ApplicationOntology 应用识别缓存；不含驱动、设置和游戏配置。 | 占用跳过 |
| 20 | `nvidia_app_cache` | clear_dir | %LOCALAPPDATA%/NVIDIA Corporation/NVIDIA App/NvBackend/ApplicationOntology | NVIDIA 应用识别缓存 | NVIDIA App / Overlay 的 CEF 界面缓存与 ApplicationOntology 应用识别缓存；不含驱动、设置和游戏配置。 | deep / 占用跳过 |
| 21 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */Cache | Edge 缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 22 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */Code Cache | Edge 代码缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 23 | `web_cache` | clear_dir | %LOCALAPPDATA%/Steam/htmlcache | Steam 网页缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 24 | `web_cache` | clear_dir | %LOCALAPPDATA%/Microsoft/Windows/INetCache | INetCache | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 25 | `web_cache` | clear_dir | %LOCALAPPDATA%/Microsoft/Edge/User Data/component_crx_cache | Edge 组件缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 26 | `web_cache` | clear_dir | %LOCALAPPDATA%/Microsoft/Edge/User Data/extensions_crx_cache | Edge 扩展缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 27 | `web_cache` | clear_dir | %LOCALAPPDATA%/Microsoft/Edge/User Data/GrShaderCache | Edge 着色器缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 28 | `web_cache` | clear_dir | %LOCALAPPDATA%/Microsoft/Edge/User Data/ShaderCache | Edge 常驻着色器缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 29 | `web_cache` | clear_dir | %LOCALAPPDATA%/Microsoft/Edge/User Data/GPUPersistentCache | Edge GPU 持久缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 30 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */GPUCache | Edge GPU 缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 31 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */DawnGraphiteCache | Edge Dawn 缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 32 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */DawnWebGPUCache | Edge WebGPU 缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 33 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Google/Chrome/User Data :: */Cache | Chrome 缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 34 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Google/Chrome/User Data :: */Code Cache | Chrome 代码缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 35 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Google/Chrome/User Data :: */GPUCache | Chrome GPU 缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 36 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Google/Chrome/User Data :: */DawnGraphiteCache | Chrome Dawn 缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 37 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Google/Chrome/User Data :: */DawnWebGPUCache | Chrome WebGPU 缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 38 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Mozilla/Firefox/Profiles :: */cache2 | Firefox 缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 39 | `web_cache` | glob_dirs | %LOCALAPPDATA%/BraveSoftware/Brave-Browser/User Data :: */Cache | Brave 缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 40 | `web_cache` | glob_dirs | %LOCALAPPDATA%/BraveSoftware/Brave-Browser/User Data :: */GPUCache | Brave GPU 缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 41 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Vivaldi/User Data :: */Cache | Vivaldi 缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 42 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Vivaldi/User Data :: */GPUCache | Vivaldi GPU 缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 43 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Opera Software/Opera Stable :: **/Cache | Opera 缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 44 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Opera Software/Opera Stable :: **/GPUCache | Opera GPU 缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 45 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */Service Worker/CacheStorage | Edge Service Worker 缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | deep / 占用跳过 |
| 46 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Google/Chrome/User Data :: */Service Worker/CacheStorage | Chrome Service Worker 缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | deep / 占用跳过 |
| 47 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */DawnCache | Edge DawnCache | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | deep / 占用跳过 |
| 48 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Google/Chrome/User Data :: */DawnCache | Chrome DawnCache | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | deep / 占用跳过 |
| 49 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Tencent/QQBrowser/User Data :: */Cache | QQ 浏览器缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 50 | `web_cache` | glob_dirs | %LOCALAPPDATA%/Tencent/QQBrowser/User Data :: */Code Cache | QQ 浏览器代码缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 51 | `web_cache` | clear_dir | %LOCALAPPDATA%/SogouExplorer/WebCache | 搜狗浏览器缓存 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera/QQ/搜狗/Steam 的网页缓存与 INetCache。Firefox cache2、Opera Cache 已按官方 Local 路径修正；Cookie/历史/登录数据在 browser_privacy/browser_data，不在本类。 | 占用跳过 |
| 52 | `wechat_cache` | clear_dir | %APPDATA%/Tencent/xwechat/update / %APPDATA%/Tencent/xwechat/update_1 | 微信 4.x 升级包缓存（update） | 微信 4.x 网络缓存、日志、升级包、插件模块与小程序容器缓存；3.x 只清日志/临时目录。聊天数据目录（xwechat_files、WeChat Files）绝不触碰。 | 占用跳过 |
| 53 | `wechat_cache` | clear_dir | %APPDATA%/Tencent/xwechat/log / %APPDATA%/Tencent/xwechat/logs | 微信 4.x 运行日志 | 微信 4.x 网络缓存、日志、升级包、插件模块与小程序容器缓存；3.x 只清日志/临时目录。聊天数据目录（xwechat_files、WeChat Files）绝不触碰。 | 占用跳过 |
| 54 | `wechat_cache` | clear_dir | %APPDATA%/Tencent/xwechat/crashinfo / %APPDATA%/Tencent/xwechat/crash | 微信 4.x 崩溃报告 | 微信 4.x 网络缓存、日志、升级包、插件模块与小程序容器缓存；3.x 只清日志/临时目录。聊天数据目录（xwechat_files、WeChat Files）绝不触碰。 | 占用跳过 |
| 55 | `wechat_cache` | clear_dir | %APPDATA%/Tencent/xwechat/net / %APPDATA%/Tencent/xwechat/net_1 | 微信 4.x 网络缓存 | 微信 4.x 网络缓存、日志、升级包、插件模块与小程序容器缓存；3.x 只清日志/临时目录。聊天数据目录（xwechat_files、WeChat Files）绝不触碰。 | 占用跳过 |
| 56 | `wechat_cache` | glob_dirs | %APPDATA%/Tencent/xwechat :: net_* | 微信 4.x 网络缓存(其它实例) | 微信 4.x 网络缓存、日志、升级包、插件模块与小程序容器缓存；3.x 只清日志/临时目录。聊天数据目录（xwechat_files、WeChat Files）绝不触碰。 | 占用跳过 |
| 57 | `wechat_cache` | clear_dir | %APPDATA%/Tencent/xwechat/xplugin/plugins | 微信 4.x 插件模块（按需重下） | 微信 4.x 网络缓存、日志、升级包、插件模块与小程序容器缓存；3.x 只清日志/临时目录。聊天数据目录（xwechat_files、WeChat Files）绝不触碰。 | 占用跳过 |
| 58 | `wechat_cache` | glob_dirs | %APPDATA%/Tencent/xwechat/radium / %APPDATA%/Tencent/xwechat/radium/cache :: web | 微信小程序容器网页缓存 | 微信 4.x 网络缓存、日志、升级包、插件模块与小程序容器缓存；3.x 只清日志/临时目录。聊天数据目录（xwechat_files、WeChat Files）绝不触碰。 | 占用跳过 |
| 59 | `wechat_cache` | glob_dirs | %APPDATA%/Tencent/xwechat/radium/users :: */applet | 微信小程序包缓存 | 微信 4.x 网络缓存、日志、升级包、插件模块与小程序容器缓存；3.x 只清日志/临时目录。聊天数据目录（xwechat_files、WeChat Files）绝不触碰。 | 占用跳过 |
| 60 | `wechat_cache` | glob_dirs | %APPDATA%/Tencent/xwechat/radium/users :: */xworker | 微信小程序 xworker 缓存 | 微信 4.x 网络缓存、日志、升级包、插件模块与小程序容器缓存；3.x 只清日志/临时目录。聊天数据目录（xwechat_files、WeChat Files）绝不触碰。 | 占用跳过 |
| 61 | `wechat_cache` | glob_dirs | %APPDATA%/Tencent/xwechat/radium/users :: */udr | 微信小程序 udr 缓存 | 微信 4.x 网络缓存、日志、升级包、插件模块与小程序容器缓存；3.x 只清日志/临时目录。聊天数据目录（xwechat_files、WeChat Files）绝不触碰。 | 占用跳过 |
| 62 | `wechat_cache` | glob_dirs | %APPDATA%/Tencent/xwechat/radium/users / %APPDATA%/Tencent/xwechat/applet :: */Cache | 小程序容器 Cache 目录 | 微信 4.x 网络缓存、日志、升级包、插件模块与小程序容器缓存；3.x 只清日志/临时目录。聊天数据目录（xwechat_files、WeChat Files）绝不触碰。 | 占用跳过 |
| 63 | `wechat_cache` | clear_dir | %APPDATA%/Tencent/xwechat/xplugin/download | 微信插件下载缓存 | 微信 4.x 网络缓存、日志、升级包、插件模块与小程序容器缓存；3.x 只清日志/临时目录。聊天数据目录（xwechat_files、WeChat Files）绝不触碰。 | 占用跳过 |
| 64 | `wechat_cache` | glob_dirs | %APPDATA%/Tencent/xwechat :: cef_cache | 微信内置浏览器缓存 | 微信 4.x 网络缓存、日志、升级包、插件模块与小程序容器缓存；3.x 只清日志/临时目录。聊天数据目录（xwechat_files、WeChat Files）绝不触碰。 | 占用跳过 |
| 65 | `wechat_cache` | glob_dirs | %APPDATA%/Tencent/xwechat :: */Cache | 微信组件缓存 | 微信 4.x 网络缓存、日志、升级包、插件模块与小程序容器缓存；3.x 只清日志/临时目录。聊天数据目录（xwechat_files、WeChat Files）绝不触碰。 | 占用跳过 |
| 66 | `wechat_cache` | clear_dir | %APPDATA%/Tencent/WeChat/Logs | 微信 3.x 日志（若存在） | 微信 4.x 网络缓存、日志、升级包、插件模块与小程序容器缓存；3.x 只清日志/临时目录。聊天数据目录（xwechat_files、WeChat Files）绝不触碰。 | 占用跳过 |
| 67 | `wechat_cache` | clear_dir | %LOCALAPPDATA%/Tencent/WeChat/Temp | 微信 3.x 临时文件（若存在） | 微信 4.x 网络缓存、日志、升级包、插件模块与小程序容器缓存；3.x 只清日志/临时目录。聊天数据目录（xwechat_files、WeChat Files）绝不触碰。 | 占用跳过 |
| 68 | `office_caches` | clear_dir | %LOCALAPPDATA%/Microsoft/Office/16.0/OfficeFileCache | Office 文档同步缓存（OneDrive/SharePoint） | Office 文档同步缓存、智能查找缓存、WPS 缓存；均为可重建的本地副本，云端文件不受影响。 | 占用跳过 |
| 69 | `office_caches` | clear_dir | %LOCALAPPDATA%/Microsoft/Office/16.0/SmartLookupCache | Office 智能查找缓存 | Office 文档同步缓存、智能查找缓存、WPS 缓存；均为可重建的本地副本，云端文件不受影响。 | 占用跳过 |
| 70 | `office_caches` | clear_dir | %APPDATA%/Kingsoft/wps/cache | WPS 缓存 | Office 文档同步缓存、智能查找缓存、WPS 缓存；均为可重建的本地副本，云端文件不受影响。 | 占用跳过 |
| 71 | `media_caches` | clear_dir | %APPDATA%/Adobe/Common/Media Cache | Adobe 媒体缓存 | Adobe Premiere Pro / After Effects 媒体缓存与缓存文件；项目工程和源素材不在此列。 | 占用跳过 |
| 72 | `media_caches` | clear_dir | %APPDATA%/Adobe/Common/Media Cache Files | Adobe 媒体缓存文件 | Adobe Premiere Pro / After Effects 媒体缓存与缓存文件；项目工程和源素材不在此列。 | 占用跳过 |
| 73 | `comm_caches` | clear_dir | %APPDATA%/Zoom/cache / %APPDATA%/Zoom/data | Zoom 缓存/数据 | Zoom 官方建议清理 data 下的缓存；旧版 cache 目录仍作为候选保留。 | 占用跳过 |
| 74 | `comm_caches` | clear_dir | %APPDATA%/discord/Cache | Discord 缓存 | Zoom / Discord / Telegram / Slack / Teams / 飞书缓存与更新残留。Zoom 按官方说明清 cache/data；Teams/Slack/飞书只清 Cache/Code Cache/GPUCache。 | 占用跳过 |
| 75 | `comm_caches` | clear_dir | %APPDATA%/discord/Code Cache | Discord 代码缓存 | Zoom / Discord / Telegram / Slack / Teams / 飞书缓存与更新残留。Zoom 按官方说明清 cache/data；Teams/Slack/飞书只清 Cache/Code Cache/GPUCache。 | 占用跳过 |
| 76 | `comm_caches` | clear_dir | %LOCALAPPDATA%/Telegram Desktop/tupdates | Telegram 更新缓存 | Zoom / Discord / Telegram / Slack / Teams / 飞书缓存与更新残留。Zoom 按官方说明清 cache/data；Teams/Slack/飞书只清 Cache/Code Cache/GPUCache。 | deep / 占用跳过 |
| 77 | `comm_caches` | clear_dir | %APPDATA%/Slack/Cache / %APPDATA%/Slack/Code Cache / %APPDATA%/Slack/GPUCache | Slack 缓存 | Zoom / Discord / Telegram / Slack / Teams / 飞书缓存与更新残留。Zoom 按官方说明清 cache/data；Teams/Slack/飞书只清 Cache/Code Cache/GPUCache。 | 占用跳过 |
| 78 | `comm_caches` | clear_dir | %APPDATA%/Microsoft/Teams/Cache / %APPDATA%/Microsoft/Teams/Code Cache / %APPDATA%/Microsoft/Teams/GPUCache / %LOCALAPPDATA%/Microsoft/Teams/Cache / %LOCALAPPDATA%/Microsoft/Teams… | Microsoft Teams 缓存 | Zoom / Discord / Telegram / Slack / Teams / 飞书缓存与更新残留。Zoom 按官方说明清 cache/data；Teams/Slack/飞书只清 Cache/Code Cache/GPUCache。 | 占用跳过 |
| 79 | `comm_caches` | clear_dir | %LOCALAPPDATA%/feishu/cache / %LOCALAPPDATA%/Lark/cache | 飞书/Lark 缓存 | Zoom / Discord / Telegram / Slack / Teams / 飞书缓存与更新残留。Zoom 按官方说明清 cache/data；Teams/Slack/飞书只清 Cache/Code Cache/GPUCache。 | 占用跳过 |
| 80 | `game_caches` | clear_dir | %LOCALAPPDATA%/perfectworldarena-updater/pending | 完美世界更新包缓存 | Steam/Epic/Battle.net/GOG/Riot/完美世界平台的缓存、日志与着色器；不碰 steamapps/common 游戏本体和存档。 | 占用跳过 |
| 81 | `game_caches` | glob_files | %LOCALAPPDATA%/perfectworldarena-updater :: installer*.exe | 完美世界更新安装包残留 | Steam/Epic/Battle.net/GOG/Riot/完美世界平台的缓存、日志与着色器；不碰 steamapps/common 游戏本体和存档。 | 占用跳过 |
| 82 | `game_caches` | clear_dir | %LOCALAPPDATA%/Steam/appcache | Steam 应用缓存 | Steam/Epic/Battle.net/GOG/Riot/完美世界平台的缓存、日志与着色器；不碰 steamapps/common 游戏本体和存档。 | 占用跳过 |
| 83 | `game_caches` | clear_dir | %LOCALAPPDATA%/Steam/logs | Steam 日志 | Steam/Epic/Battle.net/GOG/Riot/完美世界平台的缓存、日志与着色器；不碰 steamapps/common 游戏本体和存档。 | 占用跳过 |
| 84 | `game_caches` | glob_files | %LOCALAPPDATA%/Steam/htmlcache :: *.log | Steam 网页缓存日志 | Steam/Epic/Battle.net/GOG/Riot/完美世界平台的缓存、日志与着色器；不碰 steamapps/common 游戏本体和存档。 | 占用跳过 |
| 85 | `game_caches` | find_dirs | %PROGRAMFILES(X86)%/Steam/steamapps / %PROGRAMFILES%/Steam/steamapps / D:/Steam/steamapps / E:/Steam/steamapps / D:/Program Files (x86)/Steam/steamapps / E:/Program Files/Steam/st… | Steam 着色器缓存 | Steam/Epic/Battle.net/GOG/Riot/完美世界平台的缓存、日志与着色器；不碰 steamapps/common 游戏本体和存档。 | 占用跳过 |
| 86 | `game_caches` | clear_dir | %LOCALAPPDATA%/EpicGamesLauncher/Saved/webcache | Epic 启动器网页缓存 | Steam/Epic/Battle.net/GOG/Riot/完美世界平台的缓存、日志与着色器；不碰 steamapps/common 游戏本体和存档。 | 占用跳过 |
| 87 | `game_caches` | clear_dir | %APPDATA%/Battle.net/Cache | Battle.net 缓存 | Steam/Epic/Battle.net/GOG/Riot/完美世界平台的缓存、日志与着色器；不碰 steamapps/common 游戏本体和存档。 | 占用跳过 |
| 88 | `game_caches` | clear_dir | %LOCALAPPDATA%/GOG.com/Galaxy/Cache | GOG Galaxy 缓存 | Steam/Epic/Battle.net/GOG/Riot/完美世界平台的缓存、日志与着色器；不碰 steamapps/common 游戏本体和存档。 | 占用跳过 |
| 89 | `game_caches` | clear_dir | %LOCALAPPDATA%/Riot Games/Riot Client/Cache | Riot 客户端缓存 | Steam/Epic/Battle.net/GOG/Riot/完美世界平台的缓存、日志与着色器；不碰 steamapps/common 游戏本体和存档。 | 占用跳过 |
| 90 | `game_runtime_cache` | clear_dir | %LOCALAPPDATA%/VALORANT/Saved/Cache | 无畏契约缓存 | 无畏契约/三角洲/Unreal/CS:GO 运行时缓存与日志；CS:GO 可能含配置，标 moderate，清理前需确认。 | 占用跳过 |
| 91 | `game_runtime_cache` | clear_dir | %LOCALAPPDATA%/VALORANT/Saved/Logs | 无畏契约日志 | 无畏契约/三角洲/Unreal/CS:GO 运行时缓存与日志；CS:GO 可能含配置，标 moderate，清理前需确认。 | 占用跳过 |
| 92 | `game_runtime_cache` | clear_dir | %LOCALAPPDATA%/DeltaForce/Saved/Cache | 三角洲行动缓存 | 无畏契约/三角洲/Unreal/CS:GO 运行时缓存与日志；CS:GO 可能含配置，标 moderate，清理前需确认。 | 占用跳过 |
| 93 | `game_runtime_cache` | clear_dir | %LOCALAPPDATA%/UnrealEngine/Common/Cache | Unreal Engine 缓存 | 无畏契约/三角洲/Unreal/CS:GO 运行时缓存与日志；CS:GO 可能含配置，标 moderate，清理前需确认。 | 占用跳过 |
| 94 | `game_runtime_cache` | clear_dir | %LOCALAPPDATA%/Counter-Strike Global Offensive | CS:GO 缓存（可能含配置，请确认） | 无畏契约/三角洲/Unreal/CS:GO 运行时缓存与日志；CS:GO 可能含配置，标 moderate，清理前需确认。 | 占用跳过 |
| 95 | `game_runtime_cache` | glob_dirs | %LOCALAPPDATA% :: */Saved/Cache | 常见游戏 Cache 目录 | 无畏契约/三角洲/Unreal/CS:GO 运行时缓存与日志；CS:GO 可能含配置，标 moderate，清理前需确认。 | deep / 占用跳过 |
| 96 | `live_stream_cache` | clear_dir | %APPDATA%/perfectworldarena/Cache | 完美世界竞技平台缓存 | 抖音直播伴侣、完美世界竞技平台、Wmpvp 的网页分区、WebStore、组件缓存与运行日志；不碰直播配置和录制文件。 | 占用跳过 |
| 97 | `live_stream_cache` | glob_dirs | %APPDATA%/perfectworldarena :: Partitions | 完美世界竞技平台网页分区缓存 | 抖音直播伴侣、完美世界竞技平台、Wmpvp 的网页分区、WebStore、组件缓存与运行日志；不碰直播配置和录制文件。 | 占用跳过 |
| 98 | `live_stream_cache` | glob_dirs | %APPDATA%/perfectworldarena :: */Cache | 完美世界竞技平台缓存(兼容) | 抖音直播伴侣、完美世界竞技平台、Wmpvp 的网页分区、WebStore、组件缓存与运行日志；不碰直播配置和录制文件。 | 占用跳过 |
| 99 | `live_stream_cache` | clear_dir | %APPDATA%/Wmpvp/cache | Wmpvp 缓存 | 抖音直播伴侣、完美世界竞技平台、Wmpvp 的网页分区、WebStore、组件缓存与运行日志；不碰直播配置和录制文件。 | 占用跳过 |
| 100 | `live_stream_cache` | clear_dir | %APPDATA%/Wmpvp/Log | Wmpvp 运行日志 | 抖音直播伴侣、完美世界竞技平台、Wmpvp 的网页分区、WebStore、组件缓存与运行日志；不碰直播配置和录制文件。 | 占用跳过 |
| 101 | `live_stream_cache` | clear_dir | %APPDATA%/webcast_mate/Partitions | 直播伴侣网页分区缓存 | 抖音直播伴侣、完美世界竞技平台、Wmpvp 的网页分区、WebStore、组件缓存与运行日志；不碰直播配置和录制文件。 | 占用跳过 |
| 102 | `live_stream_cache` | clear_dir | %APPDATA%/webcast_mate/WBStore | 直播伴侣 WebStore 缓存 | 抖音直播伴侣、完美世界竞技平台、Wmpvp 的网页分区、WebStore、组件缓存与运行日志；不碰直播配置和录制文件。 | 占用跳过 |
| 103 | `live_stream_cache` | glob_dirs | %APPDATA%/webcast_mate :: */Cache | 直播伴侣组件缓存 | 抖音直播伴侣、完美世界竞技平台、Wmpvp 的网页分区、WebStore、组件缓存与运行日志；不碰直播配置和录制文件。 | 占用跳过 |
| 104 | `live_stream_cache` | clear_dir | %APPDATA%/webcast_mate/logs | 直播伴侣运行日志 | 抖音直播伴侣、完美世界竞技平台、Wmpvp 的网页分区、WebStore、组件缓存与运行日志；不碰直播配置和录制文件。 | 占用跳过 |
| 105 | `dev_caches` | clear_dir | %LOCALAPPDATA%/pnpm-cache | pnpm 缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 106 | `dev_caches` | clear_dir | %LOCALAPPDATA%/pnpm/store | pnpm store | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 107 | `dev_caches` | clear_dir | D:/.pnpm-store | D 盘 pnpm store | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 108 | `dev_caches` | glob_dirs | %SYSTEMDRIVE%/ :: .pnpm-store | 系统盘根 pnpm store | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 109 | `dev_caches` | glob_dirs | D:/ :: .pnpm-store | D 盘根 pnpm store | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 110 | `dev_caches` | glob_dirs | E:/ :: .pnpm-store | E 盘根 pnpm store | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 111 | `dev_caches` | clear_dir | %LOCALAPPDATA%/pip/cache | pip 缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 112 | `dev_caches` | clear_dir | %LOCALAPPDATA%/npm-cache/_npx | npm npx 安装目录（正在运行的 npx/AI 工具会被破坏，占用时自动跳过） | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 113 | `dev_caches` | clear_dir | %LOCALAPPDATA%/npm-cache/_cacache | npm 内容寻址缓存(_cacache) | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 114 | `dev_caches` | clear_dir | %LOCALAPPDATA%/npm-cache/_logs | npm 调试日志 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 115 | `dev_caches` | clear_dir | %APPDATA%/npm-cache/_npx | npm npx 缓存(Roaming) | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 116 | `dev_caches` | clear_dir | %LOCALAPPDATA%/node/corepack | corepack 包管理器缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 117 | `dev_caches` | clear_dir | %LOCALAPPDATA%/uv/cache | uv 缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 118 | `dev_caches` | clear_dir | %LOCALAPPDATA%/Yarn/Cache | yarn 缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 119 | `dev_caches` | clear_dir | %LOCALAPPDATA%/go-build | Go 构建缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 120 | `dev_caches` | clear_dir | ~/go/pkg/mod/cache | Go 模块缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 121 | `dev_caches` | clear_dir | ~/.cargo/registry | cargo 依赖缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 122 | `dev_caches` | clear_dir | ~/.gradle/caches | Gradle 缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 123 | `dev_caches` | clear_dir | %LOCALAPPDATA%/NuGet/v3-cache | NuGet 缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 124 | `dev_caches` | clear_dir | %TEMP%/WinGet | WinGet 临时安装包 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 125 | `dev_caches` | find_dirs | <CWD> :: names=__pycache__,.pytest_cache,.mypy_cache,.ruff_cache | 散落工具缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 126 | `dev_caches` | clear_dir | %LOCALAPPDATA%/electron/Cache | Electron 缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | deep / 占用跳过 |
| 127 | `dev_caches` | clear_dir | %USERPROFILE%/.docker/cache | Docker 构建缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | deep / 占用跳过 |
| 128 | `dev_caches` | clear_dir | %APPDATA%/Code/CachedData | VS Code 旧版本安装包残留 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | deep / 占用跳过 |
| 129 | `dev_caches` | clear_dir | %APPDATA%/Code/logs | VS Code 日志 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | deep / 占用跳过 |
| 130 | `dev_caches` | clear_dir | %APPDATA%/Code/Cache | VS Code 缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | deep / 占用跳过 |
| 131 | `dev_caches` | clear_dir | %USERPROFILE%/.android/cache | Android SDK 缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | deep / 占用跳过 |
| 132 | `dev_caches` | clear_dir | %USERPROFILE%/.m2/repository | Maven 本地仓库 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | deep / 占用跳过 |
| 133 | `dev_caches` | clear_dir | %LOCALAPPDATA%/Unity/Editor/Cache | Unity 编辑器缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | deep / 占用跳过 |
| 134 | `dev_caches` | glob_dirs | %APPDATA%/JetBrains :: */cache | JetBrains IDE 缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 135 | `dev_caches` | glob_dirs | %APPDATA%/JetBrains :: */log | JetBrains IDE 日志 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | deep / 占用跳过 |
| 136 | `dev_caches` | glob_dirs | %LOCALAPPDATA%/Microsoft/VisualStudio :: */Cache | Visual Studio 缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 137 | `dev_caches` | glob_dirs | %LOCALAPPDATA%/Microsoft/VSCommon :: */cache | VS Common 缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | 占用跳过 |
| 138 | `dev_caches` | glob_dirs | %LOCALAPPDATA%/Microsoft/VisualStudio :: */ComponentModelCache | VS 组件模型缓存 | pnpm/npm/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、IDE 日志、Electron/Docker/Unity 缓存。均可重建但成本高，all_excluded，需显式选择。 | deep / 占用跳过 |
| 139 | `downloads_temp` | glob_files | ~/Downloads :: *.crdownload | Chrome/Edge 未完成下载 | 只清理 Downloads 根目录下的浏览器/下载器未完成文件（.crdownload/.part/.partial/.opdownload/.download），要求 30 天未修改且未被进程占用。已完成的文件、子目录中的文件一律不动。 | 占用跳过 / ≥30天 |
| 140 | `downloads_temp` | glob_files | ~/Downloads :: *.part | Firefox/下载器未完成下载 | 只清理 Downloads 根目录下的浏览器/下载器未完成文件（.crdownload/.part/.partial/.opdownload/.download），要求 30 天未修改且未被进程占用。已完成的文件、子目录中的文件一律不动。 | 占用跳过 / ≥30天 |
| 141 | `downloads_temp` | glob_files | ~/Downloads :: *.partial | 未完成下载(.partial) | 只清理 Downloads 根目录下的浏览器/下载器未完成文件（.crdownload/.part/.partial/.opdownload/.download），要求 30 天未修改且未被进程占用。已完成的文件、子目录中的文件一律不动。 | 占用跳过 / ≥30天 |
| 142 | `downloads_temp` | glob_files | ~/Downloads :: *.opdownload | Opera 未完成下载 | 只清理 Downloads 根目录下的浏览器/下载器未完成文件（.crdownload/.part/.partial/.opdownload/.download），要求 30 天未修改且未被进程占用。已完成的文件、子目录中的文件一律不动。 | 占用跳过 / ≥30天 |
| 143 | `downloads_temp` | glob_files | ~/Downloads :: *.download | 未完成下载(.download) | 只清理 Downloads 根目录下的浏览器/下载器未完成文件（.crdownload/.part/.partial/.opdownload/.download），要求 30 天未修改且未被进程占用。已完成的文件、子目录中的文件一律不动。 | 占用跳过 / ≥30天 |
| 144 | `downloads_installers` | glob_files | ~/Downloads :: *.exe | 下载的安装包(.exe) | Downloads 根目录 90/180 天未修改、达到体积阈值的安装包/镜像/压缩包；all_excluded，不随 --all 选中。 | 占用跳过 / ≥90天 / ≥10MB |
| 145 | `downloads_installers` | glob_files | ~/Downloads :: *.msi | 下载的安装包(.msi) | Downloads 根目录 90/180 天未修改、达到体积阈值的安装包/镜像/压缩包；all_excluded，不随 --all 选中。 | 占用跳过 / ≥90天 / ≥1MB |
| 146 | `downloads_installers` | glob_files | ~/Downloads :: *.msix | 下载的安装包(.msix) | Downloads 根目录 90/180 天未修改、达到体积阈值的安装包/镜像/压缩包；all_excluded，不随 --all 选中。 | 占用跳过 / ≥90天 / ≥1MB |
| 147 | `downloads_installers` | glob_files | ~/Downloads :: *.appx | 下载的安装包(.appx) | Downloads 根目录 90/180 天未修改、达到体积阈值的安装包/镜像/压缩包；all_excluded，不随 --all 选中。 | 占用跳过 / ≥90天 / ≥1MB |
| 148 | `downloads_installers` | glob_files | ~/Downloads :: *.iso | 下载的系统镜像(.iso) | Downloads 根目录 90/180 天未修改、达到体积阈值的安装包/镜像/压缩包；all_excluded，不随 --all 选中。 | 占用跳过 / ≥180天 / ≥100MB |
| 149 | `downloads_installers` | glob_files | ~/Downloads :: *.zip | 下载的大压缩包(.zip) | Downloads 根目录 90/180 天未修改、达到体积阈值的安装包/镜像/压缩包；all_excluded，不随 --all 选中。 | 占用跳过 / ≥180天 / ≥50MB |
| 150 | `downloads_installers` | glob_files | ~/Downloads :: *.7z | 下载的大压缩包(.7z) | Downloads 根目录 90/180 天未修改、达到体积阈值的安装包/镜像/压缩包；all_excluded，不随 --all 选中。 | 占用跳过 / ≥180天 / ≥50MB |
| 151 | `downloads_installers` | glob_files | ~/Downloads :: *.rar | 下载的大压缩包(.rar) | Downloads 根目录 90/180 天未修改、达到体积阈值的安装包/镜像/压缩包；all_excluded，不随 --all 选中。 | 占用跳过 / ≥180天 / ≥50MB |
| 152 | `downloads_installers` | glob_files | ~/Downloads :: *.cab | 下载的更新包(.cab) | Downloads 根目录 90/180 天未修改、达到体积阈值的安装包/镜像/压缩包；all_excluded，不随 --all 选中。 | 占用跳过 / ≥180天 / ≥10MB |
| 153 | `downloads_extracted` | glob_files | ~/Downloads :: *.zip | 已解压的压缩包(.zip) | 仅当压缩包旁存在同名解压目录时才清理，且要求 30 天未修改、达到体积阈值；all_excluded。 | 占用跳过 / ≥30天 / ≥50MB / 需同名解压目录 |
| 154 | `downloads_extracted` | glob_files | ~/Downloads :: *.7z | 已解压的压缩包(.7z) | 仅当压缩包旁存在同名解压目录时才清理，且要求 30 天未修改、达到体积阈值；all_excluded。 | 占用跳过 / ≥30天 / ≥50MB / 需同名解压目录 |
| 155 | `downloads_extracted` | glob_files | ~/Downloads :: *.rar | 已解压的压缩包(.rar) | 仅当压缩包旁存在同名解压目录时才清理，且要求 30 天未修改、达到体积阈值；all_excluded。 | 占用跳过 / ≥30天 / ≥50MB / 需同名解压目录 |
| 156 | `downloads` | files_by_rule | ~/Downloads | 下载的大/旧文件 | Downloads 根目录 100MB+ 且 180 天未修改的大/旧文件；不递归、不碰子目录。risky，默认隐藏。 | ≥180天 / ≥100MB |
| 157 | `system_admin` | clear_dir | %WINDIR%/SoftwareDistribution/Download | Windows 更新缓存 | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留、字体/遥测服务缓存；全部需管理员。事件日志已移至 forensic_logs，不再混在系统清理里。 | 占用跳过 |
| 158 | `system_admin` | clear_dir | %WINDIR%/Prefetch | 预读取(Prefetch)（清理后首次启动/常用程序可能变慢） | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留、字体/遥测服务缓存；全部需管理员。事件日志已移至 forensic_logs，不再混在系统清理里。 | — |
| 159 | `system_admin` | clear_dir | %WINDIR%/Temp | 系统临时文件(Windows\Temp) | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留、字体/遥测服务缓存；全部需管理员。事件日志已移至 forensic_logs，不再混在系统清理里。 | — |
| 160 | `system_admin` | clear_dir | %WINDIR%/SystemTemp | 系统服务临时文件(Windows\SystemTemp，24H2 新增) | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留、字体/遥测服务缓存；全部需管理员。事件日志已移至 forensic_logs，不再混在系统清理里。 | — |
| 161 | `system_admin` | glob_dirs | %SYSTEMDRIVE%/ :: found.* | chkdsk 残留(found.*)（只清空内容，恢复出的碎片无法找回） | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留、字体/遥测服务缓存；全部需管理员。事件日志已移至 forensic_logs，不再混在系统清理里。 | 占用跳过 |
| 162 | `system_admin` | glob_files | %WINDIR% :: KB*.log | Windows 更新日志(KB*.log) | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留、字体/遥测服务缓存；全部需管理员。事件日志已移至 forensic_logs，不再混在系统清理里。 | 占用跳过 |
| 163 | `system_admin` | glob_files | %WINDIR% :: *.bak | Windows 备份残留(*.bak) | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留、字体/遥测服务缓存；全部需管理员。事件日志已移至 forensic_logs，不再混在系统清理里。 | 占用跳过 |
| 164 | `system_admin` | clear_dir | %WINDIR%/Logs/WindowsUpdate | Windows 更新诊断日志 | 与 system_logs 重叠；扫描时会去重，保留旧分类兼容。 | 占用跳过 / 重叠:system_logs 的同名日志规则 |
| 165 | `system_admin` | glob_files | %WINDIR% :: MEMORY.DMP | 系统崩溃内存转储(MEMORY.DMP) | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留、字体/遥测服务缓存；全部需管理员。事件日志已移至 forensic_logs，不再混在系统清理里。 | 占用跳过 |
| 166 | `system_admin` | glob_files | %WINDIR%/Minidump :: *.dmp | 系统崩溃转储 | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留、字体/遥测服务缓存；全部需管理员。事件日志已移至 forensic_logs，不再混在系统清理里。 | 占用跳过 |
| 167 | `system_admin` | glob_files | %WINDIR%/LiveKernelReports :: **/*.dmp | Live 内核报告 | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留、字体/遥测服务缓存；全部需管理员。事件日志已移至 forensic_logs，不再混在系统清理里。 | 占用跳过 |
| 168 | `system_admin` | glob_dirs | %WINDIR%/assembly :: NativeImages_* | .NET 原生映像缓存(可重建) | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留、字体/遥测服务缓存；全部需管理员。事件日志已移至 forensic_logs，不再混在系统清理里。 | deep / 占用跳过 |
| 169 | `system_admin` | clear_dir | %SYSTEMDRIVE%/ProgramData/DeliveryOptimization | Windows 传递优化(P2P)缓存 | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留、字体/遥测服务缓存；全部需管理员。事件日志已移至 forensic_logs，不再混在系统清理里。 | deep / 占用跳过 |
| 170 | `system_admin` | clear_dir | %WINDIR%/Logs/CBS | CBS 组件服务日志 | 与 system_logs 重叠；扫描时会去重，保留旧分类兼容。 | deep / 占用跳过 / 重叠:system_logs 的同名日志规则 |
| 171 | `system_admin` | clear_dir | %PROGRAMDATA%/Microsoft/Search/Data/Applications/Windows/Projects | Windows 搜索索引缓存 | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留、字体/遥测服务缓存；全部需管理员。事件日志已移至 forensic_logs，不再混在系统清理里。 | deep / 占用跳过 |
| 172 | `system_admin` | clear_dir | %SYSTEMDRIVE%/$WinREAgent | Windows 恢复环境更新残留($WinREAgent) | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留、字体/遥测服务缓存；全部需管理员。事件日志已移至 forensic_logs，不再混在系统清理里。 | 占用跳过 |
| 173 | `system_admin` | clear_dir | %PROGRAMDATA%/Microsoft/Windows/DeviceMetadataCache | 设备元数据缓存 | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留、字体/遥测服务缓存；全部需管理员。事件日志已移至 forensic_logs，不再混在系统清理里。 | 占用跳过 |
| 174 | `system_admin` | clear_dir | %WINDIR%/ServiceProfiles/LocalService/AppData/Local/FontCache | 系统字体缓存(服务账户) | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留、字体/遥测服务缓存；全部需管理员。事件日志已移至 forensic_logs，不再混在系统清理里。 | 占用跳过 |
| 175 | `system_admin` | glob_files | %WINDIR%/ServiceProfiles/LocalService/AppData/Local :: FontCache*.old | 系统字体缓存旧文件 | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留、字体/遥测服务缓存；全部需管理员。事件日志已移至 forensic_logs，不再混在系统清理里。 | 占用跳过 |
| 176 | `system_admin` | clear_dir | %PROGRAMDATA%/Microsoft/Diagnosis/ServiceStore | 微软遥测服务存储 | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留、字体/遥测服务缓存；全部需管理员。事件日志已移至 forensic_logs，不再混在系统清理里。 | deep / 占用跳过 |
| 177 | `forensic_logs` | glob_files | %WINDIR%/System32/winevt/Logs :: Archive-*.evtx | Windows 事件日志归档(Archive-*.evtx) | 归档事件日志不是缓存；删除会破坏审计/排障历史。 | 占用跳过 |
| 178 | `forensic_logs` | glob_files | %WINDIR%/System32/winevt/Logs :: *.evtx | 30 天以上的事件日志 | 30 天以上的 .evtx 仍可能用于故障排查/审计，必须显式开启。 | deep / 占用跳过 / ≥30天 |
| 179 | `forensic_logs` | glob_files | %WINDIR%/System32/winevt/Logs :: *.evtx | 30 天以上且 >50MB 的事件日志 | 只挑超大事件日志；仍是审计证据，默认不选。 | 占用跳过 / ≥30天 / ≥50MB / 重叠:forensic_logs 的 *.evtx 全量规则；仅保留大文件优先展示 |
| 180 | `system_wer` | clear_dir | %PROGRAMDATA%/Microsoft/Windows/WER/ReportArchive | 系统级 WER 报告归档 | ProgramData 下的系统级 WER 报告归档/队列/临时文件；只影响错误报告，不影响系统运行。 | 占用跳过 |
| 181 | `system_wer` | clear_dir | %PROGRAMDATA%/Microsoft/Windows/WER/ReportQueue | 系统级 WER 报告队列 | ProgramData 下的系统级 WER 报告归档/队列/临时文件；只影响错误报告，不影响系统运行。 | 占用跳过 |
| 182 | `system_wer` | clear_dir | %PROGRAMDATA%/Microsoft/Windows/WER/Temp | 系统级 WER 临时文件 | ProgramData 下的系统级 WER 报告归档/队列/临时文件；只影响错误报告，不影响系统运行。 | 占用跳过 |
| 183 | `system_logs` | clear_dir | %WINDIR%/Logs/DISM | DISM 部署日志 | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 184 | `system_logs` | clear_dir | %WINDIR%/Logs/CBS | CBS 组件服务日志 | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 185 | `system_logs` | clear_dir | %WINDIR%/Logs/waasmedic | Windows 更新修复日志(waasmedic) | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 186 | `system_logs` | clear_dir | %WINDIR%/Logs/MoSetup | 模块安装日志(MoSetup) | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 187 | `system_logs` | clear_dir | %WINDIR%/Logs/SIH | 系统完整性诊断日志(SIH) | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 188 | `system_logs` | clear_dir | %WINDIR%/Logs/WindowsUpdate | Windows 更新诊断日志 | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 189 | `system_logs` | clear_dir | %WINDIR%/Logs/NetSetup | 网络安装日志(NetSetup) | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 190 | `system_logs` | glob_files | %WINDIR%/Logs :: *.log | Windows 根目录日志文件 | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 191 | `system_logs` | glob_files | %WINDIR%/Logs :: *.etl | Windows 根目录跟踪日志 | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 192 | `system_logs` | glob_dirs | %WINDIR%/System32/LogFiles :: * | 系统 LogFiles 诊断日志 | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 193 | `system_logs` | glob_files | %WINDIR%/INF :: setupapi.*.log | 驱动安装日志(setupapi) | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 194 | `system_logs` | glob_files | %WINDIR%/INF :: setupact.log | 驱动安装日志(setupact) | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 195 | `system_logs` | glob_files | %WINDIR%/INF :: setuperr.log | 驱动安装错误日志(setuperr) | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 196 | `system_logs` | glob_files | %WINDIR% :: WindowsUpdate.log | Windows 更新日志 | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 197 | `system_logs` | glob_files | %WINDIR% :: DtcInstall.log | DTC 安装日志 | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 198 | `system_logs` | glob_files | %WINDIR% :: PFRO.log | 待处理文件重命名操作日志 | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 199 | `system_logs` | clear_dir | %PROGRAMDATA%/USOShared/Logs | 更新编排服务日志(USOShared) | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 200 | `system_logs` | clear_dir | %PROGRAMDATA%/USOPrivate/UpdateStore | 更新状态存储(USOPrivate)（清空后 Windows 更新历史/编排状态重置） | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | deep / 占用跳过 |
| 201 | `system_logs` | clear_dir | %PROGRAMDATA%/Microsoft/Windows/DeliveryOptimization/Cache | 传递优化(P2P)缓存 | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 202 | `system_logs` | glob_dirs | %PROGRAMDATA%/Microsoft/Windows/DeliveryOptimization :: Cache | 传递优化缓存(兼容路径) | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 203 | `system_logs` | glob_files | %PROGRAMDATA%/Microsoft/Windows/DeliveryOptimization/Logs :: *.etl | 传递优化跟踪日志 | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 204 | `system_logs` | clear_dir | %WINDIR%/Panther | 安装程序日志(Panther) | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 205 | `system_logs` | glob_files | %WINDIR%/Panther :: *.log | 安装程序日志文件 | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 206 | `system_logs` | clear_dir | %WINDIR%/debug | Windows 调试输出目录 | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 207 | `system_logs` | clear_dir | %LOCALAPPDATA%/Microsoft/Windows/SettingSync | 设置同步缓存(SettingSync) | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | deep / 占用跳过 |
| 208 | `system_logs` | clear_dir | %SYSTEMDRIVE%/inetpub/logs/LogFiles | IIS 站点日志 | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 209 | `system_logs` | clear_dir | %USERPROFILE%/Documents/IISExpress/Logs | IIS Express 日志 | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 210 | `system_logs` | glob_dirs | %WINDIR%/Microsoft.NET/Framework64 :: **/Temporary ASP.NET Files | ASP.NET 临时编译文件(64位) | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 211 | `system_logs` | glob_dirs | %WINDIR%/Microsoft.NET/Framework :: **/Temporary ASP.NET Files | ASP.NET 临时编译文件(32位) | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 212 | `system_logs` | clear_dir | %WINDIR%/Logs/WindowsBackup | Windows 备份日志 | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 213 | `system_logs` | clear_dir | %WINDIR%/Logs/MeasuredBoot | 安全启动度量日志 | Windows 自身的诊断日志与更新状态残留：DISM/CBS/waasmedic 服务日志、WMI 与安装日志、USB 安装日志、传递优化缓存、USOShared 更新编排状态、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志。这些内容只记录诊断信息、清空后会自动重建；本分类全部目标都需要管理员权限。⚠ 少数日志目录被正在运行的系统服务占用，会通过 skip_if_in_use 自动跳过；事件日志归… | 占用跳过 |
| 214 | `windows_old` | delete_dir | %SYSTEMDRIVE%/Windows.old | Windows.old 残留（不可恢复，建议优先用 设置→系统→存储） | C:\Windows.old 功能更新残留；删除不可恢复，且会影响“回退到上一版本”。risky、需管理员，优先建议用系统设置中的存储清理。 | — |
| 215 | `dev_purge` | find_dirs | <CWD> :: names=node_modules,dist,build,target,.next,.nuxt,.output,coverage | 散落构建产物 | 当前目录下 node_modules/dist/build/target/.next/.nuxt/.output/coverage；删除后需重新安装或构建，risky。 | — |
| 216 | `browser_privacy` | glob_files | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */Cookies | Edge Cookie | Cookie、History、favicons 等浏览记录；会退出登录或丢失历史，risky，默认隐藏。 | 占用跳过 |
| 217 | `browser_privacy` | glob_files | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */Network/Cookies | Edge Cookie(新版路径) | Cookie、History、favicons 等浏览记录；会退出登录或丢失历史，risky，默认隐藏。 | 占用跳过 |
| 218 | `browser_privacy` | glob_files | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */History | Edge 浏览历史 | Cookie、History、favicons 等浏览记录；会退出登录或丢失历史，risky，默认隐藏。 | 占用跳过 |
| 219 | `browser_privacy` | glob_files | %LOCALAPPDATA%/Google/Chrome/User Data :: */Cookies | Chrome Cookie | Cookie、History、favicons 等浏览记录；会退出登录或丢失历史，risky，默认隐藏。 | 占用跳过 |
| 220 | `browser_privacy` | glob_files | %LOCALAPPDATA%/Google/Chrome/User Data :: */Network/Cookies | Chrome Cookie(新版路径) | Cookie、History、favicons 等浏览记录；会退出登录或丢失历史，risky，默认隐藏。 | 占用跳过 |
| 221 | `browser_privacy` | glob_files | %LOCALAPPDATA%/Google/Chrome/User Data :: */History | Chrome 浏览历史 | Cookie、History、favicons 等浏览记录；会退出登录或丢失历史，risky，默认隐藏。 | 占用跳过 |
| 222 | `browser_privacy` | glob_files | %APPDATA%/Mozilla/Firefox/Profiles :: */cookies.sqlite | Firefox Cookie | Cookie、History、favicons 等浏览记录；会退出登录或丢失历史，risky，默认隐藏。 | 占用跳过 |
| 223 | `browser_privacy` | glob_files | %APPDATA%/Mozilla/Firefox/Profiles :: */places.sqlite | Firefox 浏览历史 | Cookie、History、favicons 等浏览记录；会退出登录或丢失历史，risky，默认隐藏。 | 占用跳过 |
| 224 | `browser_privacy` | glob_files | %APPDATA%/Mozilla/Firefox/Profiles :: */favicons.sqlite | Firefox 历史图标 | Cookie、History、favicons 等浏览记录；会退出登录或丢失历史，risky，默认隐藏。 | 占用跳过 |
| 225 | `browser_data` | glob_dirs | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */Local Storage | Edge DOM/本地存储 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 226 | `browser_data` | glob_dirs | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */Session Storage | Edge 会话存储 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 227 | `browser_data` | glob_dirs | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */Sessions | Edge 会话 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 228 | `browser_data` | clear_dir | %LOCALAPPDATA%/Microsoft/Edge/User Data/Sync Data | Edge 同步数据（清空后需重新登录并全量重新同步） | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | deep / 占用跳过 |
| 229 | `browser_data` | glob_files | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */Web Data | Edge 表单记录/搜索引擎 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 230 | `browser_data` | glob_files | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */Login Data | Edge 登录密码 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 231 | `browser_data` | glob_files | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */Login Data For Account | Edge 账户登录数据 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 232 | `browser_data` | glob_files | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */Preferences | Edge 站点偏好/默认搜索引擎 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 233 | `browser_data` | glob_files | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */Current Session | Edge 当前会话 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 234 | `browser_data` | glob_files | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */Current Tabs | Edge 当前标签页 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 235 | `browser_data` | glob_dirs | %LOCALAPPDATA%/Google/Chrome/User Data :: */Local Storage | Chrome DOM/本地存储 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 236 | `browser_data` | glob_dirs | %LOCALAPPDATA%/Google/Chrome/User Data :: */Session Storage | Chrome 会话存储 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 237 | `browser_data` | glob_dirs | %LOCALAPPDATA%/Google/Chrome/User Data :: */Sessions | Chrome 会话 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 238 | `browser_data` | clear_dir | %LOCALAPPDATA%/Google/Chrome/User Data/Sync Data | Chrome 同步数据（清空后需重新登录并全量重新同步） | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | deep / 占用跳过 |
| 239 | `browser_data` | glob_files | %LOCALAPPDATA%/Google/Chrome/User Data :: */Web Data | Chrome 表单记录/搜索引擎 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 240 | `browser_data` | glob_files | %LOCALAPPDATA%/Google/Chrome/User Data :: */Login Data | Chrome 登录密码 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 241 | `browser_data` | glob_files | %LOCALAPPDATA%/Google/Chrome/User Data :: */Login Data For Account | Chrome 账户登录数据 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 242 | `browser_data` | glob_files | %LOCALAPPDATA%/Google/Chrome/User Data :: */Preferences | Chrome 站点偏好/默认搜索引擎 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 243 | `browser_data` | glob_files | %LOCALAPPDATA%/Google/Chrome/User Data :: */Current Session | Chrome 当前会话 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 244 | `browser_data` | glob_files | %LOCALAPPDATA%/Google/Chrome/User Data :: */Current Tabs | Chrome 当前标签页 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 245 | `browser_data` | glob_files | %APPDATA%/Mozilla/Firefox/Profiles :: */formhistory.sqlite | Firefox 表单历史 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 246 | `browser_data` | glob_files | %APPDATA%/Mozilla/Firefox/Profiles :: */logins.json | Firefox 登录密码 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 247 | `browser_data` | glob_files | %APPDATA%/Mozilla/Firefox/Profiles :: */content-prefs.sqlite | Firefox 站点偏好 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 248 | `browser_data` | glob_files | %APPDATA%/Mozilla/Firefox/Profiles :: */permissions.sqlite | Firefox 站点权限 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 249 | `browser_data` | glob_files | %APPDATA%/Mozilla/Firefox/Profiles :: */search.json.mozlz4 | Firefox 搜索引擎 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 250 | `browser_data` | glob_dirs | %APPDATA%/Mozilla/Firefox/Profiles :: */sessionstore-backups | Firefox 会话备份 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 251 | `browser_data` | glob_files | %APPDATA%/Mozilla/Firefox/Profiles :: */sessionstore.jsonlz4 | Firefox 会话 | 浏览器的 DOM/本地存储、会话、站点偏好、登录/表单数据、搜索引擎与同步数据；会退出登录或丢站点状态，risky，默认隐藏。 | 占用跳过 |
| 252 | `database_compact` | compact_db | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */History | Edge 历史库压缩 | 对 History/Web Data/Login Data/Cookies/places.sqlite 执行 SQLite VACUUM 释放碎片，不删除数据；浏览器运行时可能因独占锁失败，故标 moderate。 | — |
| 253 | `database_compact` | compact_db | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */Web Data | Edge 表单库压缩 | 对 History/Web Data/Login Data/Cookies/places.sqlite 执行 SQLite VACUUM 释放碎片，不删除数据；浏览器运行时可能因独占锁失败，故标 moderate。 | — |
| 254 | `database_compact` | compact_db | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */Login Data | Edge 登录库压缩 | 对 History/Web Data/Login Data/Cookies/places.sqlite 执行 SQLite VACUUM 释放碎片，不删除数据；浏览器运行时可能因独占锁失败，故标 moderate。 | — |
| 255 | `database_compact` | compact_db | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */Cookies | Edge Cookie 库压缩 | 对 History/Web Data/Login Data/Cookies/places.sqlite 执行 SQLite VACUUM 释放碎片，不删除数据；浏览器运行时可能因独占锁失败，故标 moderate。 | — |
| 256 | `database_compact` | compact_db | %LOCALAPPDATA%/Microsoft/Edge/User Data :: */Network/Cookies | Edge Cookie 库压缩(新版) | 对 History/Web Data/Login Data/Cookies/places.sqlite 执行 SQLite VACUUM 释放碎片，不删除数据；浏览器运行时可能因独占锁失败，故标 moderate。 | — |
| 257 | `database_compact` | compact_db | %LOCALAPPDATA%/Google/Chrome/User Data :: */History | Chrome 历史库压缩 | 对 History/Web Data/Login Data/Cookies/places.sqlite 执行 SQLite VACUUM 释放碎片，不删除数据；浏览器运行时可能因独占锁失败，故标 moderate。 | — |
| 258 | `database_compact` | compact_db | %LOCALAPPDATA%/Google/Chrome/User Data :: */Web Data | Chrome 表单库压缩 | 对 History/Web Data/Login Data/Cookies/places.sqlite 执行 SQLite VACUUM 释放碎片，不删除数据；浏览器运行时可能因独占锁失败，故标 moderate。 | — |
| 259 | `database_compact` | compact_db | %LOCALAPPDATA%/Google/Chrome/User Data :: */Login Data | Chrome 登录库压缩 | 对 History/Web Data/Login Data/Cookies/places.sqlite 执行 SQLite VACUUM 释放碎片，不删除数据；浏览器运行时可能因独占锁失败，故标 moderate。 | — |
| 260 | `database_compact` | compact_db | %LOCALAPPDATA%/Google/Chrome/User Data :: */Cookies | Chrome Cookie 库压缩 | 对 History/Web Data/Login Data/Cookies/places.sqlite 执行 SQLite VACUUM 释放碎片，不删除数据；浏览器运行时可能因独占锁失败，故标 moderate。 | — |
| 261 | `database_compact` | compact_db | %LOCALAPPDATA%/Google/Chrome/User Data :: */Network/Cookies | Chrome Cookie 库压缩(新版) | 对 History/Web Data/Login Data/Cookies/places.sqlite 执行 SQLite VACUUM 释放碎片，不删除数据；浏览器运行时可能因独占锁失败，故标 moderate。 | — |
| 262 | `database_compact` | compact_db | %APPDATA%/Mozilla/Firefox/Profiles :: */places.sqlite | Firefox 历史库压缩 | 对 History/Web Data/Login Data/Cookies/places.sqlite 执行 SQLite VACUUM 释放碎片，不删除数据；浏览器运行时可能因独占锁失败，故标 moderate。 | — |
| 263 | `database_compact` | compact_db | %APPDATA%/Mozilla/Firefox/Profiles :: */formhistory.sqlite | Firefox 表单库压缩 | 对 History/Web Data/Login Data/Cookies/places.sqlite 执行 SQLite VACUUM 释放碎片，不删除数据；浏览器运行时可能因独占锁失败，故标 moderate。 | — |
| 264 | `webview2_caches` | glob_dirs | %LOCALAPPDATA%/Packages :: */LocalState/EBWebView/GrShaderCache | WebView2 图形缓存 | UWP/系统应用内嵌 WebView2 的图形、着色器、组件与崩溃转储缓存；可重建，不碰应用数据。 | 占用跳过 |
| 265 | `webview2_caches` | glob_dirs | %LOCALAPPDATA%/Packages :: */LocalState/EBWebView/GPUPersistentCache | WebView2 GPU 持久缓存 | UWP/系统应用内嵌 WebView2 的图形、着色器、组件与崩溃转储缓存；可重建，不碰应用数据。 | 占用跳过 |
| 266 | `webview2_caches` | glob_dirs | %LOCALAPPDATA%/Packages :: */LocalState/EBWebView/ShaderCache | WebView2 着色器缓存 | UWP/系统应用内嵌 WebView2 的图形、着色器、组件与崩溃转储缓存；可重建，不碰应用数据。 | 占用跳过 |
| 267 | `webview2_caches` | glob_dirs | %LOCALAPPDATA%/Packages :: */LocalState/EBWebView/GraphiteDawnCache | WebView2 Dawn 缓存 | UWP/系统应用内嵌 WebView2 的图形、着色器、组件与崩溃转储缓存；可重建，不碰应用数据。 | 占用跳过 |
| 268 | `webview2_caches` | glob_dirs | %LOCALAPPDATA%/Packages :: */LocalState/EBWebView/component_crx_cache | WebView2 组件缓存 | UWP/系统应用内嵌 WebView2 的图形、着色器、组件与崩溃转储缓存；可重建，不碰应用数据。 | 占用跳过 |
| 269 | `webview2_caches` | glob_dirs | %LOCALAPPDATA%/Packages :: */LocalState/EBWebView/extensions_crx_cache | WebView2 扩展缓存 | UWP/系统应用内嵌 WebView2 的图形、着色器、组件与崩溃转储缓存；可重建，不碰应用数据。 | 占用跳过 |
| 270 | `webview2_caches` | clear_dir | %LOCALAPPDATA%/Packages/Microsoft.WindowsStore_8wekyb3d8bbwe/LocalCache | Windows 商店缓存 | UWP/系统应用内嵌 WebView2 的图形、着色器、组件与崩溃转储缓存；可重建，不碰应用数据。 | deep / 占用跳过 |
| 271 | `webview2_caches` | glob_dirs | %LOCALAPPDATA%/Packages :: */LocalState/EBWebView/Crashpad | WebView2 崩溃转储 | UWP/系统应用内嵌 WebView2 的图形、着色器、组件与崩溃转储缓存；可重建，不碰应用数据。 | deep / 占用跳过 |
| 272 | `hidden_installer_backups` | clear_dir | %SYSTEMDRIVE%/$Windows.~BT | Windows 大版本升级残留(Windows.~BT) | $Windows.~BT / $Windows.~WS 升级残留；需管理员，删除后无法用系统回退，建议先确认。 | 占用跳过 |
| 273 | `hidden_installer_backups` | clear_dir | %SYSTEMDRIVE%/$Windows.~WS | Windows 更新服务残留(Windows.~WS) | $Windows.~BT / $Windows.~WS 升级残留；需管理员，删除后无法用系统回退，建议先确认。 | 占用跳过 |
| 274 | `recycle_and_diagnostics` | clear_dir | %PROGRAMDATA%/Microsoft/Diagnosis/ETLLogs | Windows 诊断跟踪日志(ETL) | ETL 诊断跟踪日志、WinSAT 性能评估缓存；需管理员，不碰回收站里的用户文件。 | 占用跳过 |
| 275 | `recycle_and_diagnostics` | glob_files | %WINDIR%/System32/winevt/Logs :: *.etl | 事件追踪日志(ETL文件) | ETL 诊断跟踪日志、WinSAT 性能评估缓存；需管理员，不碰回收站里的用户文件。 | 占用跳过 |
| 276 | `recycle_and_diagnostics` | clear_dir | %WINDIR%/Performance/WinSAT | WinSAT 性能评估缓存 | ETL 诊断跟踪日志、WinSAT 性能评估缓存；需管理员，不碰回收站里的用户文件。 | 占用跳过 |
| 277 | `cloud_app_hidden` | clear_dir | %LOCALAPPDATA%/OneDrive/cache | OneDrive 本地缓存 | OneDrive 本地缓存、Windows Store 应用状态、UWP AC/Temp/INetCache。FileCoAuth 需重新登录，已移至 cloud_reauth。 | 占用跳过 |
| 278 | `cloud_app_hidden` | clear_dir | %LOCALAPPDATA%/Microsoft/Windows/AppRepository/State | Windows Store 应用状态缓存 | OneDrive 本地缓存、Windows Store 应用状态、UWP AC/Temp/INetCache。FileCoAuth 需重新登录，已移至 cloud_reauth。 | deep / 占用跳过 |
| 279 | `cloud_app_hidden` | glob_dirs | %LOCALAPPDATA%/Packages :: */AC/Temp | UWP应用临时文件(AC/Temp) | OneDrive 本地缓存、Windows Store 应用状态、UWP AC/Temp/INetCache。FileCoAuth 需重新登录，已移至 cloud_reauth。 | deep / 占用跳过 |
| 280 | `cloud_app_hidden` | glob_dirs | %LOCALAPPDATA%/Packages :: */AC/INetCache | UWP应用网页缓存(AC/INetCache) | OneDrive 本地缓存、Windows Store 应用状态、UWP AC/Temp/INetCache。FileCoAuth 需重新登录，已移至 cloud_reauth。 | deep / 占用跳过 |
| 281 | `cloud_reauth` | clear_dir | %LOCALAPPDATA%/OneDrive/FileCoAuth | OneDrive 文件授权缓存（清空后需重新登录 OneDrive） | 清空后 OneDrive 需要重新登录，不能当作无感缓存。 | 占用跳过 |
| 282 | `java_rdp_legacy` | clear_dir | %APPDATA%/Sun/Java/Deployment/cache | Java 运行时缓存 | Java 部署缓存、远程桌面位图缓存；可重建，不碰 Java 项目与 RDP 凭据。 | 占用跳过 |
| 283 | `java_rdp_legacy` | clear_dir | %LOCALAPPDATA%/Microsoft/Terminal Server Client/Cache | 远程桌面位图缓存(RDP) | Java 部署缓存、远程桌面位图缓存；可重建，不碰 Java 项目与 RDP 凭据。 | 占用跳过 |
| 284 | `rdp_legacy_cache` | clear_dir | %USERPROFILE%/Documents/Remote Desktop/Cache | 远程桌面旧版缓存(剪贴板/位图) | 文档目录下 Remote Desktop\Cache 的剪贴板/位图缓存；可重建，但位于用户文档内，all_excluded，需显式选择。 | 占用跳过 |
| 285 | `crash_telemetry` | clear_dir | %LOCALAPPDATA%/Microsoft/Windows/WER/ReportArchive | WER 错误报告归档 | 用户级 WER 错误报告、队列与临时转储；只影响错误报告，不影响用户文件。 | 占用跳过 |
| 286 | `crash_telemetry` | clear_dir | %LOCALAPPDATA%/Microsoft/Windows/WER/ReportQueue | WER 错误报告队列 | 用户级 WER 错误报告、队列与临时转储；只影响错误报告，不影响用户文件。 | 占用跳过 |
| 287 | `crash_telemetry` | glob_files | %TEMP% :: WER*.tmp | WER 临时转储片段 | 用户级 WER 错误报告、队列与临时转储；只影响错误报告，不影响用户文件。 | 占用跳过 |
| 288 | `extreme_stealth` | glob_files | %WINDIR%/Logs/CBS :: CbsPersist*.log | CBS组件服务历史日志(可超大) | CBS 历史日志、Steam/Epic 下载中断残留、国内音视频客户端缓存；事件日志已移至 forensic_logs。请先停止进行中的下载。 | 占用跳过 |
| 289 | `extreme_stealth` | clear_dir | %PROGRAMDATA%/Microsoft/Windows/AppRepository/Logs | AppRepository 商店仓库日志 | CBS 历史日志、Steam/Epic 下载中断残留、国内音视频客户端缓存；事件日志已移至 forensic_logs。请先停止进行中的下载。 | 占用跳过 |
| 290 | `extreme_stealth` | glob_dirs | %PROGRAMFILES(X86)%/Steam/steamapps :: downloading | Steam下载中断残留(downloading) | CBS 历史日志、Steam/Epic 下载中断残留、国内音视频客户端缓存；事件日志已移至 forensic_logs。请先停止进行中的下载。 | 占用跳过 |
| 291 | `extreme_stealth` | glob_dirs | D:/Steam/steamapps :: downloading | D盘Steam下载中断残留 | CBS 历史日志、Steam/Epic 下载中断残留、国内音视频客户端缓存；事件日志已移至 forensic_logs。请先停止进行中的下载。 | 占用跳过 |
| 292 | `extreme_stealth` | glob_dirs | E:/Steam/steamapps :: downloading | E盘Steam下载中断残留 | CBS 历史日志、Steam/Epic 下载中断残留、国内音视频客户端缓存；事件日志已移至 forensic_logs。请先停止进行中的下载。 | 占用跳过 |
| 293 | `extreme_stealth` | clear_dir | %APPDATA%/Netease/CloudMusic/Cache | 网易云音乐缓存(Cache) | CBS 历史日志、Steam/Epic 下载中断残留、国内音视频客户端缓存；事件日志已移至 forensic_logs。请先停止进行中的下载。 | 占用跳过 |
| 294 | `extreme_stealth` | clear_dir | %APPDATA%/Netease/CloudMusic/PlayCache | 网易云音乐播放缓存 | CBS 历史日志、Steam/Epic 下载中断残留、国内音视频客户端缓存；事件日志已移至 forensic_logs。请先停止进行中的下载。 | 占用跳过 |
| 295 | `extreme_stealth` | clear_dir | %APPDATA%/QQMusic/Cache | QQ音乐缓存 | CBS 历史日志、Steam/Epic 下载中断残留、国内音视频客户端缓存；事件日志已移至 forensic_logs。请先停止进行中的下载。 | 占用跳过 |
| 296 | `extreme_stealth` | clear_dir | %LOCALAPPDATA%/Tencent/QQ/Temp | QQ临时文件(Temp) | CBS 历史日志、Steam/Epic 下载中断残留、国内音视频客户端缓存；事件日志已移至 forensic_logs。请先停止进行中的下载。 | 占用跳过 |
| 297 | `extreme_stealth` | clear_dir | %APPDATA%/Tencent/WeChat/Logs | 微信日志(Logs) | 与 wechat_cache 重叠；扫描时会去重，保留是为了兼容旧分类选择。 | deep / 占用跳过 / 重叠:wechat_cache 的微信 3.x 日志规则 |
| 298 | `extreme_stealth` | clear_dir | %APPDATA%/Youku/Client/cache | 优酷客户端缓存 | CBS 历史日志、Steam/Epic 下载中断残留、国内音视频客户端缓存；事件日志已移至 forensic_logs。请先停止进行中的下载。 | 占用跳过 |
| 299 | `extreme_stealth` | clear_dir | %APPDATA%/PPStream/cache | PPTV/PPStream缓存 | CBS 历史日志、Steam/Epic 下载中断残留、国内音视频客户端缓存；事件日志已移至 forensic_logs。请先停止进行中的下载。 | 占用跳过 |
| 300 | `extreme_stealth` | glob_dirs | %LOCALAPPDATA%/EpicGamesLauncher/Generated :: */Cache | Epic生成缓存(Generated/Cache) | CBS 历史日志、Steam/Epic 下载中断残留、国内音视频客户端缓存；事件日志已移至 forensic_logs。请先停止进行中的下载。 | 占用跳过 |
| 301 | `broken_shortcuts` | broken_shortcuts | %APPDATA%/Microsoft/Windows/Start Menu/Programs / %PROGRAMDATA%/Microsoft/Windows/Start Menu/Programs :: *.lnk | 开始菜单失效快捷方式 | 开始菜单/桌面/快速启动中目标已不存在的 .lnk；离线盘/移动盘/网络共享/URL/系统命名空间不动，Startup 默认排除。 | — |
| 302 | `broken_shortcuts` | broken_shortcuts | %USERPROFILE%/Desktop / %PUBLIC%/Desktop :: *.lnk | 桌面失效快捷方式 | 开始菜单/桌面/快速启动中目标已不存在的 .lnk；离线盘/移动盘/网络共享/URL/系统命名空间不动，Startup 默认排除。 | — |
| 303 | `broken_shortcuts` | broken_shortcuts | %APPDATA%/Microsoft/Internet Explorer/Quick Launch :: *.lnk | 快速启动栏失效快捷方式 | 开始菜单/桌面/快速启动中目标已不存在的 .lnk；离线盘/移动盘/网络共享/URL/系统命名空间不动，Startup 默认排除。 | — |
| 304 | `usage_traces` | clear_dir | %APPDATA%/Microsoft/Windows/Recent / %LOCALAPPDATA%/Microsoft/Windows/Recent | 最近打开的文档 | 最近文档、跳转列表、PowerShell PSReadLine 历史；清空后系统重建，但属于使用痕迹，all_excluded，需显式选择。 | 占用跳过 |
| 305 | `usage_traces` | clear_dir | %APPDATA%/Microsoft/Windows/Recent/AutomaticDestinations / %APPDATA%/Microsoft/Windows/Recent/CustomDestinations | 跳转列表缓存 | 最近文档、跳转列表、PowerShell PSReadLine 历史；清空后系统重建，但属于使用痕迹，all_excluded，需显式选择。 | 占用跳过 |
| 306 | `usage_traces` | clear_dir | %APPDATA%/Microsoft/Windows/PowerShell/PSReadLine | PowerShell 命令历史 | 最近文档、跳转列表、PowerShell PSReadLine 历史；清空后系统重建，但属于使用痕迹，all_excluded，需显式选择。 | 占用跳过 |
| 307 | `virtualization_caches` | glob_dirs | %TEMP% :: VMware-* | VMware 临时日志目录 | VMware、Docker Desktop、VirtualBox、WSL 的日志与可重建缓存。只清日志/构建缓存，绝不碰 .vmdk/.vmx、快照、Docker 镜像/容器/卷、WSL 的 vhdx；新路径置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 308 | `virtualization_caches` | glob_files | %TEMP% :: vmware-*.log | VMware 临时日志文件 | VMware、Docker Desktop、VirtualBox、WSL 的日志与可重建缓存。只清日志/构建缓存，绝不碰 .vmdk/.vmx、快照、Docker 镜像/容器/卷、WSL 的 vhdx；新路径置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 309 | `virtualization_caches` | clear_dir | %PROGRAMDATA%/VMware/logs | VMware 支持日志 | VMware、Docker Desktop、VirtualBox、WSL 的日志与可重建缓存。只清日志/构建缓存，绝不碰 .vmdk/.vmx、快照、Docker 镜像/容器/卷、WSL 的 vhdx；新路径置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 310 | `virtualization_caches` | clear_dir | %PROGRAMDATA%/VMware/VMware Workstation/logs | VMware Workstation 日志 | VMware、Docker Desktop、VirtualBox、WSL 的日志与可重建缓存。只清日志/构建缓存，绝不碰 .vmdk/.vmx、快照、Docker 镜像/容器/卷、WSL 的 vhdx；新路径置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 311 | `virtualization_caches` | clear_dir | %LOCALAPPDATA%/Docker/log | Docker Desktop 日志 | VMware、Docker Desktop、VirtualBox、WSL 的日志与可重建缓存。只清日志/构建缓存，绝不碰 .vmdk/.vmx、快照、Docker 镜像/容器/卷、WSL 的 vhdx；新路径置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 312 | `virtualization_caches` | clear_dir | %USERPROFILE%/.docker/buildx | Docker buildx 缓存 | VMware、Docker Desktop、VirtualBox、WSL 的日志与可重建缓存。只清日志/构建缓存，绝不碰 .vmdk/.vmx、快照、Docker 镜像/容器/卷、WSL 的 vhdx；新路径置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 313 | `virtualization_caches` | clear_dir | %LOCALAPPDATA%/Docker/installer | Docker Desktop 安装日志 | VMware、Docker Desktop、VirtualBox、WSL 的日志与可重建缓存。只清日志/构建缓存，绝不碰 .vmdk/.vmx、快照、Docker 镜像/容器/卷、WSL 的 vhdx；新路径置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 314 | `virtualization_caches` | clear_dir | %PROGRAMDATA%/Docker/logs | Docker 服务日志 | VMware、Docker Desktop、VirtualBox、WSL 的日志与可重建缓存。只清日志/构建缓存，绝不碰 .vmdk/.vmx、快照、Docker 镜像/容器/卷、WSL 的 vhdx；新路径置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 315 | `virtualization_caches` | glob_files | %USERPROFILE%/.VirtualBox :: VBoxSVC.log* | VirtualBox 服务日志 | VMware、Docker Desktop、VirtualBox、WSL 的日志与可重建缓存。只清日志/构建缓存，绝不碰 .vmdk/.vmx、快照、Docker 镜像/容器/卷、WSL 的 vhdx；新路径置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 316 | `virtualization_caches` | glob_files | %TEMP% :: VBox*.log | VirtualBox 临时日志 | VMware、Docker Desktop、VirtualBox、WSL 的日志与可重建缓存。只清日志/构建缓存，绝不碰 .vmdk/.vmx、快照、Docker 镜像/容器/卷、WSL 的 vhdx；新路径置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 317 | `virtualization_caches` | glob_dirs | %LOCALAPPDATA%/Temp :: wsl-* | WSL 临时目录 | VMware、Docker Desktop、VirtualBox、WSL 的日志与可重建缓存。只清日志/构建缓存，绝不碰 .vmdk/.vmx、快照、Docker 镜像/容器/卷、WSL 的 vhdx；新路径置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 318 | `virtualization_caches` | glob_files | %LOCALAPPDATA%/Temp :: wsl*.log | WSL 临时日志 | VMware、Docker Desktop、VirtualBox、WSL 的日志与可重建缓存。只清日志/构建缓存，绝不碰 .vmdk/.vmx、快照、Docker 镜像/容器/卷、WSL 的 vhdx；新路径置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 319 | `remote_desktop_caches` | clear_dir | %PROGRAMFILES%/ToDesk/Logs | ToDesk 日志(64位) | ToDesk、向日葵、AnyDesk、TeamViewer 的日志与 trace 文件。只清日志，不碰配置、设备 ID、登录凭据、连接记录数据库；默认不随 --all 选中。 | 占用跳过 |
| 320 | `remote_desktop_caches` | clear_dir | %PROGRAMFILES(X86)%/ToDesk/Logs | ToDesk 日志(32位) | ToDesk、向日葵、AnyDesk、TeamViewer 的日志与 trace 文件。只清日志，不碰配置、设备 ID、登录凭据、连接记录数据库；默认不随 --all 选中。 | 占用跳过 |
| 321 | `remote_desktop_caches` | clear_dir | %LOCALAPPDATA%/ToDesk/Logs | ToDesk 用户日志 | ToDesk、向日葵、AnyDesk、TeamViewer 的日志与 trace 文件。只清日志，不碰配置、设备 ID、登录凭据、连接记录数据库；默认不随 --all 选中。 | 占用跳过 |
| 322 | `remote_desktop_caches` | clear_dir | %APPDATA%/ToDesk/Logs | ToDesk Roaming 日志 | ToDesk、向日葵、AnyDesk、TeamViewer 的日志与 trace 文件。只清日志，不碰配置、设备 ID、登录凭据、连接记录数据库；默认不随 --all 选中。 | 占用跳过 |
| 323 | `remote_desktop_caches` | clear_dir | %PROGRAMDATA%/ToDesk/Logs | ToDesk 服务日志 | ToDesk、向日葵、AnyDesk、TeamViewer 的日志与 trace 文件。只清日志，不碰配置、设备 ID、登录凭据、连接记录数据库；默认不随 --all 选中。 | 占用跳过 |
| 324 | `remote_desktop_caches` | clear_dir | %PROGRAMFILES%/Oray/SunLogin/SunloginClient/logs | 向日葵客户端日志 | ToDesk、向日葵、AnyDesk、TeamViewer 的日志与 trace 文件。只清日志，不碰配置、设备 ID、登录凭据、连接记录数据库；默认不随 --all 选中。 | 占用跳过 |
| 325 | `remote_desktop_caches` | clear_dir | %PROGRAMDATA%/Oray/SunloginClient/logs | 向日葵服务日志 | ToDesk、向日葵、AnyDesk、TeamViewer 的日志与 trace 文件。只清日志，不碰配置、设备 ID、登录凭据、连接记录数据库；默认不随 --all 选中。 | 占用跳过 |
| 326 | `remote_desktop_caches` | glob_files | %APPDATA%/AnyDesk :: ad*.trace | AnyDesk 用户 trace | ToDesk、向日葵、AnyDesk、TeamViewer 的日志与 trace 文件。只清日志，不碰配置、设备 ID、登录凭据、连接记录数据库；默认不随 --all 选中。 | 占用跳过 |
| 327 | `remote_desktop_caches` | glob_files | %PROGRAMDATA%/AnyDesk :: ad*.trace | AnyDesk 服务 trace | ToDesk、向日葵、AnyDesk、TeamViewer 的日志与 trace 文件。只清日志，不碰配置、设备 ID、登录凭据、连接记录数据库；默认不随 --all 选中。 | 占用跳过 |
| 328 | `remote_desktop_caches` | glob_files | %PROGRAMFILES%/TeamViewer :: TeamViewer*_Logfile.log | TeamViewer 日志(64位) | ToDesk、向日葵、AnyDesk、TeamViewer 的日志与 trace 文件。只清日志，不碰配置、设备 ID、登录凭据、连接记录数据库；默认不随 --all 选中。 | 占用跳过 |
| 329 | `remote_desktop_caches` | glob_files | %PROGRAMDATA%/TeamViewer :: TeamViewer*_Logfile.log | TeamViewer 服务日志 | ToDesk、向日葵、AnyDesk、TeamViewer 的日志与 trace 文件。只清日志，不碰配置、设备 ID、登录凭据、连接记录数据库；默认不随 --all 选中。 | 占用跳过 |
| 330 | `remote_desktop_caches` | glob_files | %APPDATA%/TeamViewer :: TeamViewer*_Logfile.log | TeamViewer 用户日志 | ToDesk、向日葵、AnyDesk、TeamViewer 的日志与 trace 文件。只清日志，不碰配置、设备 ID、登录凭据、连接记录数据库；默认不随 --all 选中。 | 占用跳过 |
| 331 | `collab_app_caches` | clear_dir | %LOCALAPPDATA%/Packages/Microsoft.WindowsStore_8wekyb3d8bbwe/TempState | Microsoft Store 临时缓存 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 332 | `collab_app_caches` | clear_dir | %LOCALAPPDATA%/Microsoft/OneDrive/logs | OneDrive 同步日志 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 333 | `collab_app_caches` | clear_dir | %LOCALAPPDATA%/Microsoft/OneDrive/setup/logs | OneDrive 安装日志 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 334 | `collab_app_caches` | clear_dir | %APPDATA%/Slack/logs | Slack 日志 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 335 | `collab_app_caches` | clear_dir | %APPDATA%/Slack/Service Worker/CacheStorage | Slack Service Worker 缓存 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 336 | `collab_app_caches` | clear_dir | %APPDATA%/discord/GPUCache | Discord GPU 缓存 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 337 | `collab_app_caches` | clear_dir | %APPDATA%/discord/logs | Discord 日志 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 338 | `collab_app_caches` | clear_dir | %APPDATA%/Microsoft/Teams/logs | Teams 经典版日志 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 339 | `collab_app_caches` | clear_dir | %APPDATA%/Microsoft/Teams/Service Worker/CacheStorage | Teams 经典版 Service Worker 缓存 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 340 | `collab_app_caches` | clear_dir | %APPDATA%/Code/Code Cache | VS Code 代码缓存 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 341 | `collab_app_caches` | clear_dir | %APPDATA%/Code/GPUCache | VS Code GPU 缓存 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 342 | `collab_app_caches` | clear_dir | %APPDATA%/Code/Service Worker/CacheStorage | VS Code Service Worker 缓存 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 343 | `collab_app_caches` | clear_dir | %APPDATA%/Notion/Cache | Notion 缓存 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 344 | `collab_app_caches` | clear_dir | %APPDATA%/Notion/Code Cache | Notion 代码缓存 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 345 | `collab_app_caches` | clear_dir | %APPDATA%/Notion/GPUCache | Notion GPU 缓存 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 346 | `collab_app_caches` | clear_dir | %APPDATA%/obsidian/Cache | Obsidian 缓存 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 347 | `collab_app_caches` | clear_dir | %APPDATA%/obsidian/Code Cache | Obsidian 代码缓存 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 348 | `collab_app_caches` | clear_dir | %APPDATA%/obsidian/GPUCache | Obsidian GPU 缓存 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 349 | `collab_app_caches` | clear_dir | %APPDATA%/Signal/Cache | Signal 缓存 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 350 | `collab_app_caches` | clear_dir | %APPDATA%/Signal/GPUCache | Signal GPU 缓存 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志与 Service Worker、VS Code、Notion/Obsidian/Signal 的缓存。只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；全部 opt-in。Store/OneDrive/VS Code 路径有官方依据，Store TempState 为 UWP 临时目录候选，Notion/Obsidian/Si… | 占用跳过 |
| 351 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/Microsoft/Office/15.0/OfficeFileCache | Office 2013 文档同步缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 352 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/Microsoft/OneNote/16.0/Cache | OneNote 缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 353 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/Microsoft/Office/16.0/Telemetry | Office 遥测日志 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 354 | `app_caches_extra` | clear_dir | %APPDATA%/Kingsoft/office6/cache | WPS office6 缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 355 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/Kingsoft/office6/cache | WPS 本地缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 356 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/Adobe/CameraRaw/Cache | Adobe Camera Raw 缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 357 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/Adobe/Bridge/Cache | Adobe Bridge 缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 358 | `app_caches_extra` | glob_dirs | %LOCALAPPDATA%/Adobe/Photoshop :: */Cache | Photoshop 版本缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 359 | `app_caches_extra` | glob_dirs | %LOCALAPPDATA%/Adobe/Illustrator :: */Cache | Illustrator 版本缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 360 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/Blackmagic Design/DaVinci Resolve/Cache | DaVinci Resolve 缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 361 | `app_caches_extra` | glob_dirs | %LOCALAPPDATA%/Blender Foundation/Blender :: */cache | Blender 版本缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 362 | `app_caches_extra` | glob_dirs | %LOCALAPPDATA%/Autodesk :: */Cache | Autodesk 版本缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 363 | `app_caches_extra` | glob_dirs | %LOCALAPPDATA%/Adobe/Premiere Pro :: */Cache | Premiere Pro 版本缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 364 | `app_caches_extra` | glob_dirs | %LOCALAPPDATA%/Adobe/Media Encoder :: */Cache | Media Encoder 版本缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 365 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/DingTalk/cache | 钉钉本地缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 366 | `app_caches_extra` | clear_dir | %APPDATA%/DingTalk/cache | 钉钉 Roaming 缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 367 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/Tencent/QQ/Cache | QQ 本地缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 368 | `app_caches_extra` | clear_dir | %APPDATA%/Tencent/QQ/Cache | QQ Roaming 缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 369 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/NetEase/CloudMusic/Cache | 网易云音乐缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 370 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/NetEase/CloudMusic/Logs | 网易云音乐日志 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 371 | `app_caches_extra` | clear_dir | %APPDATA%/Tencent/WXWork/Cache | 企业微信缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 372 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/Tencent/WXWork/Cache | 企业微信本地缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 373 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/Electronic Arts/EA Desktop/Cache | EA Desktop 缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 374 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/Ubisoft Game Launcher/cache | Ubisoft Connect 缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 375 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/Ubisoft Game Launcher/logs | Ubisoft Connect 日志 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 376 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/Rockstar Games/Social Club/Cache | Rockstar Social Club 缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 377 | `app_caches_extra` | clear_dir | %APPDATA%/.minecraft/logs | Minecraft 日志 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 378 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/Roblox/logs | Roblox 日志 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 379 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/EpicGamesLauncher/Saved/Logs | Epic 启动器日志 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 380 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/Battle.net/Logs | Battle.net 日志 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 381 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/GOG.com/Galaxy/Logs | GOG Galaxy 日志 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 382 | `app_caches_extra` | clear_dir | %LOCALAPPDATA%/Riot Games/Riot Client/Logs | Riot 客户端日志 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 383 | `app_caches_extra` | glob_dirs | %LOCALAPPDATA%/Chromium/User Data :: */Cache | Chromium 缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 384 | `app_caches_extra` | glob_dirs | %LOCALAPPDATA%/Chromium/User Data :: */Code Cache | Chromium 代码缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 385 | `app_caches_extra` | glob_dirs | %LOCALAPPDATA%/Microsoft/Edge Beta/User Data :: */Cache | Edge Beta 缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 386 | `app_caches_extra` | glob_dirs | %LOCALAPPDATA%/Microsoft/Edge Dev/User Data :: */Cache | Edge Dev 缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 387 | `app_caches_extra` | glob_dirs | %LOCALAPPDATA%/Microsoft/Edge SxS/User Data :: */Cache | Edge Canary 缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 388 | `app_caches_extra` | glob_dirs | %LOCALAPPDATA%/Google/Chrome Beta/User Data :: */Cache | Chrome Beta 缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 389 | `app_caches_extra` | glob_dirs | %LOCALAPPDATA%/Google/Chrome Dev/User Data :: */Cache | Chrome Dev 缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |
| 390 | `app_caches_extra` | glob_dirs | %LOCALAPPDATA%/Google/Chrome SxS/User Data :: */Cache | Chrome Canary 缓存 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge/Chrome 测试版缓存。只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；路径为候选，置信度 low，待 Windows 实机复核。 | 占用跳过 |

合计 **390** 条目标。
