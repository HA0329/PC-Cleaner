# 🧹 PC Junk Cleaner

> **Windows-only** 的个人电脑安全垃圾清理工具：先扫描、再确认，默认进回收站，可撤销。
> 当前版本 **0.12.1**（版本记录见 [CHANGELOG.md](CHANGELOG.md)）；内置 **41 个分类、441 条内置规则**
> （41 分类 441 目标），其中 37 条深度规则。

```powershell
python -m pc_cleaner --web       # 网页版：本地控制台，自动打开浏览器（v0.10.0 新增）
python -m pc_cleaner --list      # 只扫描，不删任何东西
python -m pc_cleaner             # 交互式菜单
```

第一次使用（命令行）：双击 `pc_cleaner.bat` → 输入 `p`（一键推荐）→ 核对分类和合计 → 确认。
网页版：双击 `pc_cleaner_web.bat` 或运行 `python -m pc_cleaner --web`。
推荐流程只清可重建的缓存/临时文件，不碰个人文件、聊天记录和登录数据。

---

## 🚀 快速开始

要求：**Windows + Python 3.12+**。本工具只适配 Windows；源码使用 Python 3.12 的
f-string 语法，3.10/3.11 会直接在解析阶段报错。

```powershell
pip install -e .                          # 安装（send2trash + psutil 为必需依赖）
python -m pc_cleaner --list               # 扫描，不删除
python -m pc_cleaner                      # 菜单；输入 p 一键推荐
python -m pc_cleaner --health             # 只读体检（16 项）
python -m pc_cleaner --checkup            # 清理前准备情况 + 环境探测
python -m pc_cleaner --clean system_temp  # 清理指定分类（先预览再确认）
```

便携运行：设置 `PC_CLEANER_HOME` 可把配置/历史/审计放到其它目录，不写用户目录。

---

## 🌐 网页版（本地 Web 控制台 · v0.12.1 Aurora Glass 界面）

```powershell
python -m pc_cleaner --web               # 启动本地网页版并自动打开默认浏览器
python -m pc_cleaner --web --no-browser  # 不自动打开浏览器，只在终端显示访问地址
python -m pc_cleaner --web --web-port 9000   # 指定端口（默认 8765，被占用自动顺延）
python -m pc_cleaner --web --admin           # 未提权时先 UAC 提权，再以管理员身份启动网页版
```

或直接双击根目录的 **`pc_cleaner_web.bat`**。

- 仅监听 `127.0.0.1`；每次启动生成一次性访问令牌（终端里打印带 `?token=` 的地址），打开后跳转到 `/#token=…`，
  同源 JS 把令牌存入 `sessionStorage` 并立即清掉地址栏 fragment，之后所有 API 走 `X-PC-Token` 请求头
  （**不下发 Cookie**：Cookie 不按端口隔离，会被同机其它本地 Web 服务收到）；重启服务后旧地址失效。
- 界面：自动扫描 + 分组卡片、一键推荐、逐项目标勾选、搜索/筛选/排序、风险开关（默认隐藏高风险）、
  预览确认弹窗（移入回收站 / 永久删除）、实时清理进度、结果统计、清理历史与一键撤销、清空回收站。
- 外观：**Aurora Glass** 视觉——极光漫射背景、悬浮玻璃顶栏/操作坞、环形仪表（扫描进度 → 推荐占比 → 已选占比）、
  按分组着色的图标、现代复选框/开关/弹窗；浅色 / 深色双主题右上角一键切换（`theme.js` 在首帧前读入
  `localStorage` 或跟随系统，避免闪烁）；`Ctrl+K` 聚焦搜索、`Esc` 退出搜索；320px 起响应式无横向滚动。
- v0.12.0 持续打磨：主题切换圆形扩散（View Transitions）、Hero 数字滚动、扫描完成卡片错峰入场、扫描流光 / 环呼吸；
  新增**系统盘可用条**、**风险分布堆叠条**、**历史汇总**与目标文件数；空结果可一键开启深度扫描，搜索 / 筛选无结果也有出口。
- v0.12.1 规则库：`ai_app_caches` 扩到 27 条——新增 DSH 桌面壳（`%APPDATA%/@deepseek-ai/dsh-desktop`）的网页/代码/GPU/着色器缓存与日志，以及豆包 `gecko_cache`、`sdk_storage/log`、Service Worker 脚本缓存、修复缓存、沙箱 Python 缓存；仍只清可重建叶目录。
- 安全：与 CLI / MCP 共用同一套 `dangerous_reasons` 闸门与 `delete_targets` 引擎；高风险分类 / 永久删除 /
  清空回收站必须在弹窗里输入「确认清理」；预览令牌一次性、300 秒有效；POST 需 `X-PC-CSRF: 1` 且校验 Host/Origin；
  页面无外链资源、无内联脚本（CSP `default-src 'self'`）。
- 完整设计（启动方式、交互流程、视觉规范、HTTP API 契约、已知边界）见 [docs/web-ui.md](docs/web-ui.md)。

![网页版界面](docs/screenshots/web-home.png)

![网页版深色主题](docs/screenshots/web-dark-home.png)

---

## ✨ 主要能力

- **一键推荐（p）**：安全分类 + 游戏/直播/WebView2 缓存；不选高风险、下载、开发缓存和使用痕迹，不碰回收站。
- **风险分级**：🟢 安全 / 🟡 一般 / 🔴 高风险；高风险默认隐藏，`--all` 不选中。
- **默认可恢复**：删除进回收站；`--undo-last` 或菜单 `u` 恢复最近一次。
- **占用保护**：`skip_if_in_use` 目标被占用时跳过；安全缓存支持 `partial_if_in_use`，只清未锁定子项。
- **二次防御**：受保护路径黑名单、删除前再检查、符号链接/junction 跳过、回收站失败默认保留原文件。
- **只读体检**：`--health` 16 项系统健康信号；`--checkup` 清理前准备检查；均不改系统设置。
- **自动化友好**：固定退出码 + JSON 信封；`--mcp` 默认只读，写能力需显式开启。
- **规则可信度**：41 分类 / 441 目标带来源、置信度与风险理由；`--validate-rules` 输出摘要，完整清单见 [docs/rules-audit.md](docs/rules-audit.md)。
- **应用内清理指南**：覆盖飞书、WPS、微信、QQ、企业微信、钉钉、网盘与影音客户端；没有稳定纯缓存路径的应用只提供入口/风险说明，不猜测目录自动删除；见 [docs/manual-app-cleanup.md](docs/manual-app-cleanup.md)。
- **分组视图**：汇总表按系统/软件/开发/下载/痕迹/快捷方式/高级折叠 41 个分类，窄终端不折行。
- **逐项目标选择**：`o` 进入跨分类勾选表，支持 `1.2,3.4` 直接表达式，也可多次进入分类累计；`o <分类编号>` 保留单分类快捷方式。
- **工程质量**：`ruff` + `mypy` 进入 CI；测试见下方。

> 注册表只做 `--registry-scan` 只读报告，**不提供删除入口**：删注册表不释放磁盘空间，误删风险高。
> WinSxS / DriverStore / Windows Installer / 卷影副本只报告体积，不删除。

---

## 🗂 内置清理分类（41 个）

| 分类 | 风险 | 清理内容 |
| --- | --- | --- |
| `system_temp` | 🟢 | 用户 Temp、CrashDumps、缩略图/图标、WebCache、WER、字体缓存；最近文档已移至 `usage_traces` |
| `gpu_caches` | 🟢 | NVIDIA/AMD/Intel 着色器缓存、D3DSCache（可重建） |
| `nvidia_app_cache` | 🟢 | NVIDIA App / Overlay 界面与组件缓存 |
| `web_cache` | 🟢 | Edge/Chrome/Firefox/Brave/Vivaldi/Opera 等浏览器缓存（Firefox/Opera 已按 Local 路径修正） |
| `wechat_cache` | 🟢 | 微信 4.x 运行缓存、插件、小程序容器、日志（不碰聊天数据） |
| `office_caches` | 🟢 | Office 同步/智能查找缓存、WPS 缓存 |
| `media_caches` | 🟢 | Adobe Premiere / After Effects 媒体缓存 |
| `comm_caches` | 🟢 | Zoom、Discord、Telegram、Slack、Teams、飞书 |
| `game_caches` | 🟡 | Steam/Epic/Battle.net/GOG/Riot 缓存与日志 |
| `game_runtime_cache` | 🟡 | 无畏契约、三角洲行动、Unreal、CS:GO 运行时缓存 |
| `live_stream_cache` | 🟡 | 抖音直播伴侣、完美世界竞技平台 |
| `dev_caches` | 🟡 | pnpm/npm/node-gyp/pip/uv/yarn/Go/cargo/NuGet/Gradle/Maven、`__pycache__`、IDE 日志；不随 `--all` |
| `virtualization_caches` | 🟡 | VMware/Docker Desktop/VirtualBox/WSL 日志与构建缓存；不碰 VM 磁盘、镜像/卷、vhdx；不随 `--all` |
| `remote_desktop_caches` | 🟡 | ToDesk/向日葵/AnyDesk/TeamViewer 日志与 trace；不碰配置、设备 ID、凭据；不随 `--all` |
| `app_caches_extra` | 🟡 | Office/WPS、Adobe/设计软件、钉钉/QQ/网易云/企业微信、游戏启动器日志、测试版浏览器缓存；不随 `--all` |
| `collab_app_caches` | 🟡 | Microsoft Store、OneDrive、Slack/Discord/Teams 日志、VS Code、Notion/Obsidian/Signal 缓存；不随 `--all` |
| `ai_app_caches` | 🟡 | 豆包桌面版 Chromium/Gecko 缓存、Service Worker 脚本缓存、SDK 日志、修复缓存与任务沙箱 npm/Python/下载缓存；DSH 桌面版 Chromium 缓存/日志与更新包缓存；只清可重建叶目录，不碰豆包用户数据/运行时/任务环境、DSH 会话与凭据、MCP 状态目录；不随 `--all` |
| `downloads_temp` | 🟡 | Downloads 根目录 30 天未修改的未完成下载残片（随 `--all`） |
| `downloads_installers` | 🟡 | Downloads 根目录 90/180 天未修改的安装包/镜像/压缩包（需单独选） |
| `downloads_extracted` | 🟡 | 仅当 `foo.zip` 旁存在 `foo/` 时清压缩包（需单独选） |
| `downloads` | 🔴 | Downloads **根目录** 100MB+ 且 180 天未修改的大/旧文件（不递归、不碰子目录；默认隐藏） |
| `system_admin` | 🟡 | Windows 更新缓存、Prefetch、SystemTemp、chkdsk 残留、更新/组件日志、搜索索引、WinRE 残留等（需管理员） |
| `forensic_logs` | 🔴 | Windows 事件日志 `.evtx`（归档/30 天以上/超大）；删除会破坏审计证据，默认不选 |
| `system_wer` | 🟡 | ProgramData WER 归档/队列/Temp（需管理员） |
| `system_logs` | 🟡 | DISM/CBS/waasmedic、IIS/ASP.NET、WindowsBackup/MeasuredBoot 日志、`System32\LogFiles`、传递优化缓存（需管理员） |
| `windows_old` | 🔴 | `C:\Windows.old`（默认隐藏，需管理员） |
| `dev_purge` | 🔴 | 散落 node_modules / dist / build / target / .next（默认隐藏） |
| `browser_privacy` | 🔴 | Cookie 与浏览历史（默认隐藏，会退出登录） |
| `browser_data` | 🔴 | 本地存储、会话、表单、登录密码、站点偏好（默认隐藏，会退出登录） |
| `database_compact` | 🟡 | 浏览器 SQLite `VACUUM`（不删数据；浏览器运行时可能失败） |
| `webview2_caches` | 🟡 | UWP/系统应用内嵌 WebView2 的图形/着色器/组件缓存 |
| `hidden_installer_backups` | 🟡 | `$Windows.~BT` / `~WS` 升级残留（需管理员） |
| `recycle_and_diagnostics` | 🟡 | ETL 诊断日志、WinSAT 缓存（需管理员） |
| `cloud_app_hidden` | 🟢 | OneDrive 本地缓存、Windows Store 应用状态、UWP 临时文件 |
| `cloud_reauth` | 🟡 | OneDrive `FileCoAuth` 授权缓存；清空后需重新登录，不随 `--all` |
| `java_rdp_legacy` | 🟢 | Java 部署缓存、远程桌面位图缓存 |
| `rdp_legacy_cache` | 🟡 | 文档目录下远程桌面旧版剪贴板/位图缓存（不随 `--all`） |
| `crash_telemetry` | 🟢 | 用户级 WER 错误报告、临时转储（系统级见 `system_wer` / `system_admin`） |
| `extreme_stealth` | 🟡 | CBS 历史日志、Steam/Epic 下载残留、音视频缓存（需管理员） |
| `broken_shortcuts` | 🔴 | 开始菜单/桌面/快速启动中的失效快捷方式（离线盘、网络共享、URL 不动） |
| `usage_traces` | 🟡 | 最近文档、跳转列表、PowerShell 命令历史（不随 `--all`） |

`recycle_bin` 不在 `rules.json` 中，是引擎特殊项：用 `--clean recycle_bin`、菜单 `r`，
或配置 `all_includes_recycle_bin` 让 `--all` 带上它。完整证据、置信度与 441 条目标明细见
[docs/rules-audit.md](docs/rules-audit.md)。

---

## 🔒 安全边界

1. **不确认不删**：默认先预览再确认；`--yes` 仅用于自动化，危险操作仍需显式授权。
2. **回收站优先**：`send2trash` 和 `psutil` 是必需依赖；进回收站失败默认保留原文件，不会静默转永久删除。
3. **高风险闸门**：永久删除、清空回收站、高风险分类在非交互环境必须带 `--risky`；
   否则返回 `needs_confirmation` + 退出码 4，什么都不删。
4. **黑名单 + 二次防御**：`System32`、`WinSxS`、`DriverStore`、`Windows\Installer`、
   `$Recycle.Bin`、微信聊天数据、`.git` / `.venv` 等受保护；引擎删除前会再查一遍。
5. **不碰链接**：不跟随符号链接/junction，也拒绝删除链接自身。
6. **如实上报**：回收站字节只算 `recycled`，不冒充 `freed`；失败、部分清理、占用跳过、扫描后消失分别计数。
7. **审计留痕**：交互菜单、CLI JSON 和 MCP 清理统一写入 `history.json` 与 `audit.log`；交互清理被 Ctrl+C 中断时，也会保存已处理目标。
8. **事件日志不混入普通清理**：`.evtx` 只在 `forensic_logs`（risky + 管理员 + 不随 `--all`）中提供，默认绝不选中。
9. **虚拟化/容器不碰数据**：VMware 只清日志，不碰 `.vmdk/.vmx`/快照；Docker 只清日志与 buildx 缓存，不碰镜像/容器/卷；WSL 不碰 vhdx。
10. **远控不碰身份**：ToDesk/向日葵/AnyDesk/TeamViewer 只清 Logs/trace，不碰配置、设备 ID、登录凭据。

微信聊天数据在数据目录（如 `D:\WeixinShuju`），本工具只清 `%APPDATA%\Tencent\xwechat`
下的运行缓存；数据目录很大时请用微信「设置 → 存储空间」。

---

## 🖥 常用命令

| 命令 | 说明 |
| --- | --- |
| `--list` / `-l` | 只扫描，列出分类占用、磁盘可用、回收站占用 |
| `--deep` / `-D` | 深度扫描：启用 `deep_only` 规则，遍历深度至少 50（除非显式 `--max-depth`） |
| `--clean 分类` | 清理指定分类，逗号分隔；拼错返回退出码 1 |
| `--all` / `--exclude` | 全部非高风险分类（`all_excluded` 分类除外）/ 排除指定分类 |
| `--dry-run` | 只预览，不删除 |
| `--recycle` / `--permanent` | 回收站（默认）/ 永久删除（危险，需授权） |
| `--risky` | 显示高风险分类，并授权危险操作 |
| `--yes` / `-y` | 跳过确认（谨慎；危险操作仍需 `--risky`） |
| `--ext` / `--min-size-mb` / `--older-than-days` | 按扩展名 / 体积 / 修改时间过滤 |
| `--shred` | 永久删除前随机覆写（必须配合 `--permanent`；`--shred-passes N`） |
| `--health` / `--checkup` | 只读体检 / 清理前准备检查 |
| `--registry-scan` | 注册表垃圾只读扫描，绝不删除 |
| `--history` / `--undo-last` | 查看历史 / 从回收站恢复最近一次 |
| `--json` / `--json-schema` | JSON 输出 / JSON Schema |
| `--mcp` / `--mcp-allow-delete` | MCP 服务端（默认只读）/ 放开写能力 |
| `--show-config` / `--export-config` / `--import-config` | 配置查看与导入导出 |
| `--show-rules` / `--validate-rules` / `--audit-rules` | 展示规则 / 校验（含可信度摘要）/ 本机存活性审计 |
| `--admin` | UAC 提权重启（系统分类需要） |

**菜单键**：`p` 推荐 · 编号（支持 `1,3-5`）· `o` 跨分类逐项目标（支持 `1.2,3.4`）· `all` · `r` 回收站 · `d` 详情 · `t` 树形 ·
`s` 排序 · `x` 高风险 · `D` 深度 · `e` 提权 · `f` 重扫 · `u` 撤销 · `h` 帮助 · `q` 退出。

常见用法：

```powershell
python -m pc_cleaner --deep --list
python -m pc_cleaner --clean gpu_caches,wechat_cache --recycle
python -m pc_cleaner --all --exclude downloads --recycle
python -m pc_cleaner --clean recycle_bin
python -m pc_cleaner --clean database_compact
python -m pc_cleaner --clean broken_shortcuts --risky --recycle
python -m pc_cleaner --json --dry-run
```

---

## 🔢 退出码与 JSON

| 退出码 | 含义 |
| --- | --- |
| `0` | 成功 |
| `1` | 参数/配置/分类名错误 |
| `2` | argparse 用法错误 |
| `3` | 执行中有目标失败 |
| `4` | 需要确认或已取消，什么都没删 |
| `130` | 用户中断（Ctrl+C） |

`--json` 顶层固定为 `{schema_version, ok, status, exit_code, categories, action}`。
`action` 区分 `freed_bytes` 与 `recycled_bytes`；未执行时 `action.not_executed: true`。
完整字段与 `status` 见 [docs/json-contract.md](docs/json-contract.md)。

---

## 🤖 MCP

```powershell
python -m pc_cleaner --mcp                       # 默认只读
python -m pc_cleaner --mcp --mcp-allow-delete    # 额外暴露 delete/undo
```

默认只读；`preview_delete` 返回清单 + 一次性 `confirm_token`；`delete` 重扫比对，
只删预览过的路径；高风险/永久删除/清空回收站需 `acknowledge_danger=true`。
客户端配置见 [docs/mcp.md](docs/mcp.md)。

---

## ⚙️ 配置

配置在 `pc_cleaner/config.json`（`PC_CLEANER_HOME` 可重定向），`--show-config` 查看。
常用字段：`recycle_by_default`（true）、`recycle_error_fallback`（false）、
`protected_paths`、`custom_rules`、`enabled_categories`、`preview_lines`（12）、
`show_risky`（false）、`enable_history`（true）、`scan_depth`（20）、`scan_workers`（4）、
`all_includes_recycle_bin`（false）、`language`。

自定义规则支持 `clear_dir`、`delete_dir`、`glob_dirs`、`glob_files`、`files_by_rule`、
`find_dirs`、`compact_db`、`empty_dirs`、`zero_byte_files`；常用字段
`pattern`、`ext`、`min_size_mb`、`older_than_days`、`max_depth`、`action`、`deep_only`、
`skip_if_in_use`、`partial_if_in_use`、`all_excluded`、`label`、`recursive`
（`files_by_rule`/`broken_shortcuts` 是否递归子目录，默认 true）。
多候选路径可用 `paths` / `bases` 兼容软件不同版本的目录布局；改完用 `--validate-rules` 校验。
自定义分类未显式声明 `risk` 时默认 **moderate** 且不随 `--all`（v0.9.29 起，显式声明优先）；
未通过校验的自定义规则会被标记跳过（绝不扫描），错误仍由 `--validate-rules` 列出。

---

## 🗃 项目结构

```
pc_cleaner/        # cli、menu、scanner、engine、rules、lnk、registry、health、mcp、history...
pc_cleaner/web/    # 网页版：server.py + static/{index.html,app.css,app.js,theme.js,favicon.svg}
docs/              # json-contract.md、mcp.md、web-ui.md、changelog-archive.md
tests/                     # 725 个单元测试
```

---

## 🧪 测试与质量

```bash
pip install -e ".[dev]"
python -m ruff check pc_cleaner tests   # 未使用导入 / 导入顺序 / 常见 bug
python -m mypy                         # win32 平台，含未注解函数
pytest        # 725 passed；Windows 专属用例需在 Windows 环境执行
pytest --cov=pc_cleaner --cov-report=term-missing   # 覆盖率（Windows CI 会上传 coverage.xml）
```

CI 在 Windows × Python 3.12 上运行 pytest（含覆盖率）、`ruff`、`mypy`、版本/规则校验和 JSON 健康检查；版本或规则校验失败也会让任务变红。
Linux 只用于静态检查和平台无关测试；Windows 专属用例在非 Windows 平台自动 skip，因此本地 `pytest` 不会出现失败。

UI 输出全部走 stderr 的进度组件，避免污染 `--json` / MCP stdout；历史与审计使用原子写 +
跨进程锁。

---

## 💖 支持作者

<p align="center">
  <img src="docs/donate.jpg" alt="赞赏码" width="220" />
</p>

## 📄 License

本项目采用 [PolyForm Noncommercial License 1.0.0](LICENSE)：**仅允许非商业用途**，禁止任何形式的商业使用（包括但不限于出售、商业分发、付费服务或集成到商业产品中）。

商业授权请联系仓库作者。
