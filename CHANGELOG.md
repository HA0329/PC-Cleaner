# Changelog

> 本文件维护最近版本（0.9.12–0.12.1）。更早的 0.2.0–0.9.11 见
> [docs/changelog-archive.md](docs/changelog-archive.md)。

## 0.12.1 (2027-01)

> 主题：**复核 2027-01-01 新装应用（豆包 / DSH）的 AppData 落盘，补齐 `ai_app_caches` 规则**。
> 只增可重建的叶缓存 / 日志目录；不扩到用户数据、会话、数据库或任务环境。规则 41 分类 / 441 目标 / 37 deep。

### 本轮实测发现

- DSH 桌面壳 `%APPDATA%/@deepseek-ai/dsh-desktop`（Electron/Chromium）实际写有 `Cache` 6.25 MB、`Code Cache` 0.42 MB、
  `GPUCache` 1.57 MB、`GrShaderCache` 5.64 MB、`DawnGraphiteCache` / `DawnWebGPUCache` / `ShaderCache` 各 0.53 MB、
  `GPUPersistentCache` 与 `logs`；此前只覆盖了 `%LOCALAPPDATA%/@deepseek-aidsh-desktop-updater` 的 `installer.exe`（约 299 MB）。
- 豆包 2.40.20 还写 `User Data/gecko_cache`（17.88 MB）、`Default/Service Worker/ScriptCache`（2.08 MB）、
  `sdk_storage/log`（约 14.4 MB，仅日志；同级仍是 settings / messages / im / cookie 数据库）、`repair/cache`（约 4.9 MB）、
  `sandbox_runtime/.cache/python`（pyc 缓存）。
- 同日 AppData 其他条目复核：NVIDIA `DXCache`、`D3DSCache`、`node-gyp/Cache`、`npm-cache` 的 `_npx` / `_cacache` / `_logs`、
  `perfectworldarena` 的网页缓存 / 分区已有规则；`Temp` 由 `system_temp` 整体覆盖（含 `dsh-*` 临时目录）；
  `IconCache.db` 与 LocalLow `CryptnetUrlCache` 属 Windows 系统缓存；`pc_cleaner` 自身配置 / 历史、`DoubaoLinkRouter`、
  MCP 状态（`chrome-devtools-mcp`、`JianyingHubMCP`、`dreamina_novel_cli`、`mongodb`）、`mssdk` / `jimeng-novel` / `ShareConfig`
  的遥测与配置、`aha_doctor` 诊断日志保持不动（不纳入自动清理）。另：用户目录 `C:\Users\<用户>\Doubao` 仅有一个空的
  `skills` 子目录（0 文件），属豆包技能 / 用户数据容器，不是可清缓存，未纳入规则。

### 规则更新

- `rules.json` 的 `ai_app_caches` 从 13 条扩到 **27 条**：新增 5 条豆包（`gecko_cache`、`Default/Service Worker/ScriptCache`、
  `sdk_storage/log`、`repair/cache`、`sandbox_runtime/.cache/python`）与 9 条 DSH 桌面壳（`Cache`、`Code Cache`、`GPUCache`、
  `GrShaderCache`、`DawnGraphiteCache`、`DawnWebGPUCache`、`ShaderCache`、`GPUPersistentCache`、`logs`）；
  全部 `clear_dir` + `skip_if_in_use`，仍为 low confidence / moderate / `all_excluded`，不进入推荐或 `--all`。
- 更新 `rules.py` 的 `CATEGORY_META["ai_app_caches"]` 描述，以及 `rules.json` 的 `note` / `trust.scope` / `trust.rationale`
  与顶层 description；明确写上 `Default/.doubao`（agent_mode 工作区）、`sdk_storage` 数据库、`sandbox_runtime/bases`、
  `sandbox_envs_dir`、`@deepseek-ai/dsh-desktop` 整目录与 `~/.dsh` 不在清理范围；`sdk_storage` 仅放行 `log` 叶目录。
- 新增 `tests/test_v0121_ai_app_cache_expansion.py`（5 条）：新 14 条叶目录均 `clear_dir` + `skip_if_in_use`；
  DSH 只允许 9 个缓存 / 日志子目录；豆包只允许明确日志 / 缓存叶目录；同日其他 AppData 条目不误伤；
  规则计数 41 分类 / 441 目标 + trust 校验。
- 既有计数回归测试 427 → 441；全量收集 **725** 条（723 passed / 2 skipped / 0 failed，管理员环境）。
  同步 README、`docs/rules-audit.md`、版本号 0.12.1 与目录名 `PC-Cleaner-v0.12.1`。
- 交付包审查修复：清理交付包内的 `.mypy_cache/.pytest_cache/.ruff_cache/__pycache__`；恢复变更文件的仓库既有 CRLF 行尾；
  恢复 `pc_cleaner/commands.py` 的跨平台 mypy 类型标注修复；恢复 `pc_cleaner.bat` 找不到 Python 3.12+ 时的错误提示与
  `pause` 及回归测试 `test_cli_bat_keeps_missing_python_error`（测试总数 724→725）。

## 0.12.0 (2026-12)

> 主题：**持续打磨 · 动效系统 / 信息可视化 / 全流程补全**。在 v0.11.0 Aurora Glass 上继续精修；
> 不改变扫描 / 删除 / 安全闸门逻辑；规则库后续补充至 41 分类 / 427 目标 / 37 deep。

### 规则库补充（2027-01-01）

- 新增 `ai_app_caches`（13 条，moderate + all_excluded + low）：豆包桌面版 Chromium 的网页/代码/GPU 缓存、任务沙箱 npm `_cacache`/`_npx`/`_logs` 与运行时下载缓存，以及 DSH 桌面版更新包缓存（`%LOCALAPPDATA%/@deepseek-aidsh-desktop-updater`，本机约 299 MB）。仅清可重建叶目录并全部 `skip_if_in_use`；不把 Doubao 用户数据整体、`sdk_storage`、`sandbox_runtime/bases`、`sandbox_envs_dir`、`~/.dsh` 或桌面壳数据目录列为目标；`JianyingHubMCP`、`chrome-devtools-mcp`、`dreamina_novel_cli` 与 `DoubaoLinkRouter` 等运行/状态目录保留。
- `dev_caches` 新增 node-gyp 头文件缓存（`%LOCALAPPDATA%/node-gyp/Cache`，本机约 59 MB），清后编译原生模块时按需重新下载。
- 证据：新增 `dsh-desktop-docs`（官方卸载清理文档）与 `node-gyp-docs`（官方 README）；豆包路径为本机实测、保持 low confidence。`Temp` 与 `D3DSCache` 已有 `system_temp` / `gpu_caches` 规则覆盖，无需重复添加。
- 规则数 40 分类 / 413 目标 → **41 分类 / 427 目标**，deep_only 仍为 37；同步更新 README、`docs/rules-audit.md` 与计数回归测试，新增 `tests/test_v0120_ai_app_caches.py`（5 条）；全量收集 719 条用例。

### 动效

- 主题切换新增 **View Transitions 圆形扩散**（以 ☀/☾ 按钮为圆心，560ms；不支持 `startViewTransition`
  或 `prefers-reduced-motion` 时直接切换）；配套 `::view-transition-*` 规则。
- **Hero 中心数字滚动**：在「可清理总量 ⇄ 已选体积」间用 rAF 插值（460ms easeOutCubic）；扫描中 / 减弱动效时直接写值。
- 扫描完成后分类卡按 40ms 错峰入场（只播一次）；目标明细展开渐现；勾选框 tick-pop；结果图标 pop + 主数字 rise；
  首次进入时顶栏下落、Hero 卡上浮。
- 扫描中：进度条流光（scan-flow）、环形弧呼吸光晕、状态标签闪烁；toast 离场改为滑出淡出（`is-leaving`）。
- `prefers-reduced-motion` 下同时清零 `animation-delay`，避免错峰动画在减弱动效时仍有延迟。

### 信息展示

- `/api/state` 新增只读 **`disk`** 快照（Windows 取 `%SystemDrive%`，通常 C:）：total/used/free bytes、
  格式化值、`percent_used`；统计失败为 `null`，不阻断页面。Hero 左侧新增
  「C: 系统盘 · 110.78 GB 可用 · 共 150 GB · 已用 26.1%」+ 进度条（≥90% 警示色）。
- 概览卡新增**风险分布堆叠条**（安全 / 谨慎 / 高风险宽度 = 体积占比），与带体积图例联动；空扫描自动隐藏。
- 历史抽屉顶部新增**汇总**：清理次数 / 处理目标 / 已释放 / 进回收站（按列出的最多 60 条记录汇总，total 取服务端）。
- 目标明细标题补上「N 个文件」；常用分类换用**分类级图标**（日志、临时文件、GPU、微信、浏览器、隐私、开发、
  数据库、使用痕迹、Windows.old 等），未单独设计的分类回退分组图标。
- 空结果状态可直接「开启深度扫描并重新扫描」；搜索无结果提供「清空搜索」；「已选」筛选空态提供「回到全部」。

### 流程与修复

- 修复空状态 0% 环形仪表因圆头 linecap 出现的蓝色“幽灵点”（`pct=0` 时隐藏填充弧）。
- 关闭弹窗时同步移除上一次移到 `#modal` 下的 footer；重新渲染前同样先清理。
- 空态 / 错误态 / 预览失败等继续可恢复；本轮用注入 mock 的隔离流程验证：零结果 → 深度扫描 CTA、扫描失败 → 重试、
  预览失败 → 重试预览、永久删除二次确认、运行中 → 部分成功结果 → 撤销 → 恢复结果、清空回收站、历史汇总。

### 测试与文档

- 新增 `tests/test_v112_ui_polish.py`（15 条）：disk 快照 / 异常 / SystemDrive / state 接线、磁盘行、风险条、
  历史汇总、文件数、分类级图标、空态动作、View Transition、数字滚动、错峰入场、微动效与 toast 退场、弹窗 footer 清理。
- 全量收集 **714** 条（712 passed / 2 skipped / 0 failed，管理员环境）。
- 更新 `README.md`、`docs/web-ui.md`、`docs/json-contract.md`（`/api/state.disk`）、`docs/rules-audit.md`、
  `docs/screenshots/*` 为 v0.12.0；版本 / 目录名同步。

## 0.11.0 (2026-12)

> 主题：**网页版 UI 重设计 · Aurora Glass**——从「安静纸面」升级为现代、通透、有层次的本地清理控制台，
> 交互体验同步重做。扫描 / 删除 / 安全闸门逻辑不变；规则数量不变（40 分类 / 413 目标 / 37 deep）。

### 视觉

- 全新 Aurora Glass 视觉：极光漫射背景（径向渐变 + 点阵 + 缓慢漂移）、玻璃悬浮顶栏与底部操作坞、
  环形仪表（扫描中 = 扫描进度；完成后未选 = 推荐占比；已选 = 已选占比，SVG 弧线平滑过渡）、三列概览统计
  （推荐可清理 / 扫描用时 / 扫描模式）。
- 分类卡新增按分组着色的图标块（系统 / 软件 / 开发 / 下载 / 痕迹 / 快捷方式 / 高级 + 未知分组兜底），
  分组标题与侧栏导航同步；风险徽标、选中态、悬停抬升、自定义圆角复选框与拨动开关统一重绘。
- 弹窗 / 运行中 / 结果 / 撤销 / 历史抽屉 / Toast / 空态 / 骨架屏全部重做；清理方式卡片带图标，
  危险模式选中态改为危险红；结果 tile 随数量自适应（2 个 tile 不再空出第三格），仅清空回收站单 tile 占满。
- 品牌 mark / favicon 升级为薄荷→青→蓝渐变；`docs/screenshots/*.png` 全部更新为 v0.11.0 新界面并补充深色截图。

### 双主题

- 新增 `static/theme.js`：在 CSS 之前同步设置 `<html data-theme>`（localStorage 记忆；未选过跟随
  `prefers-color-scheme`），首帧不闪；顶栏新增 ☀/☾ 主题切换按钮（aria-label 随状态更新），并更新
  `meta[name=theme-color]`。完整浅色 / 深色令牌（背景、玻璃层、文字、主色渐变、语义色、阴影、自绘对勾图标）。
- 深色主按钮为薄荷→青渐变 + 深色文字；浅色主按钮为深青渐变 + 白字；正文/小字对比度保持 ≥ WCAG AA。

### 交互

- `Ctrl+K` / `⌘K` 聚焦搜索并全选；搜索框内 `Esc` 失焦退出。
- 推荐按钮直接显示推荐体积（`应用推荐方案 · 2.28 GB`）；按钮文案放入独立 span，切到“扫描中…”不再抹掉图标；
  套用后变为「已应用推荐 · 2.28 GB」；主按钮改叫「核对并清理」，与弹窗标题一致（它只套用勾选，不执行清理）。
- 打开弹窗时清除 toast；同一时刻只保留最新一条 toast（不再堆叠遮住确认按钮）；toast 改为 surface 玻璃样式。
- 弹窗/抽屉焦点治理、`inert`、Tab 陷阱、Esc 关闭与焦点还原保持；`prefers-reduced-motion` 关闭全部动画。
- 工具条：搜索框带快捷键提示、隐藏 WebKit 原生搜索清除按钮以统一视觉；滚动时玻璃顶栏加渐变遮罩。

### 设计评审后的语义与细节修订

- **环形仪表口径统一**：未勾选时中心是可清理总量、弧长是推荐方案占比（`推荐方案 60%`）；勾选后中心改为**已选体积**、
  弧长与说明同为已选占比（`已选 60% · 共 3.71 GB`），不再需要心算换算；文案由「可释放空间」改为「可清理空间」。
  底部图例补上安全 / 谨慎 / 高风险各自的体积汇总，不再只是无数据的装饰点。
- **部分成功不再伪装成庆祝**：结果弹窗顶部状态由「已完成」改为「部分完成 / 需要注意」（琥珀色），主数字同步改为
  警示琥珀色，并新增一行「未处理：1 项正被占用…」说明；撤销成功也补上 `6 项已恢复` 大数字，两个结果页量级一致。
- **长弹窗主按钮始终可见**：弹窗改为「头部固定 + 正文内部滚动 + footer 独立在滚动区外」，1440 与 390/844 实测确认按钮
  都在首屏内；≤760 清理方式卡保持两列（≤440 隐藏装饰图标），分类行不换行、目标数右对齐不折行。
- **清空回收站弹窗收敛**：占用 tile 占满整行；去掉重复的“不可恢复”第二条红框；禁用态确认按钮改为中性灰底可读文字，
  匹配确认文字后才切回实心危险红；主按钮文案与边框统一。
- 历史抽屉的分类标签映射为中文分类名（`title` 里保留内部 key，`recycle_bin` 显示为“清空回收站”）；「已撤销」改为中性灰徽标。
- 正文辅助字号/对比度微调：卡片说明 13px、路径 11.5px、tile 说明 11.5px、模式说明 12.2px；暗色 `--muted/#98aea3`、
  `--faint/#859b90`；浅色极光强度略增；提示“可恢复；清空回收站后才会真正释放空间。”避免孤字折行。
- 手机端（≤440）操作坞压成单行：只保留「已选 + 体积 + 清空选择」+ 主按钮；≤360 隐藏主按钮箭头以保持一行。

### 响应式（1440 / 768 / 390 / 320 实测）

- ≤360px 顶栏隐藏版本 chip 与“清理历史”文字（保留图标 + 计数），不再换行；≤560px 隐藏副标题与权限 chip。
- 卡片标题与图标保持同行（`flex-basis: calc(100% - 80px)`）；≤440px 摘要仍为 3 列（不再单列堆叠），
  结果 tile 自适应；≤1120px 单列时概览卡居中限宽 640px。

### 测试与文档

- 新增 `tests/test_v110_web_ui_design.py`（18 条）：首帧主题脚本顺序、双主题令牌完整、主题切换接线与持久化、
  环形仪表标记与 JS 驱动、按钮图标不被文案覆盖、分组图标覆盖与兜底、导航/卡片/分组标题带图标、
  Ctrl+K/Esc、单条 toast 与弹窗清理、清理方式图标/危险态、自定义复选框、响应式断点、离线无外链、新资源打包、
  a11y 守卫、深浅色对勾差异；设计评审后补 6 条语义/交互契约（应用推荐文案、风险图例、
  部分成功警示态、弹窗滚动结构、历史中文化、清空回收站单提示与可读禁用按钮）。全量收集 **699** 条
  （697 passed / 2 skipped / 0 failed，管理员环境）。
- `README.md`、`docs/web-ui.md`（§4 信息架构、§5.7 键盘、§6 视觉规范重写、§8 结构、§9 验证、§9.1 截图）、
  `docs/json-contract.md`、`rules.json` / `pyproject.toml` / `__init__.py` 同步 0.11.0；
  `docs/rules-audit.md` 重新生成。`pc_cleaner_web.bat` / `pc_cleaner.bat` 版本注释同步（CRLF 不变）。

## 0.10.1 (2026-12)

> 主题：**网页版 BUG 全面修复 + 启动器/认证加固**。
> 修复「`pc_cleaner_web.bat` 双击闪退」根因；管理员权限环境下全量测试通过；
> 规则数量不变（40 分类 / 413 目标 / 37 deep）。

### 启动器（双击闪退根因）

- **根因**：`pc_cleaner_web.bat` 以 LF 换行 + UTF-8 中文保存，cmd.exe 把中文/命令行拆错行
  （`'口或按' is not recognized`、`&& was unexpected`），进程直接退出、窗口一闪而过。
  改为 **UTF-8 无 BOM + CRLF** 重写并实测 `cmd /c pc_cleaner_web.bat --no-browser` 正常启动；
  新增回归测试锁死两个 .bat 必须为 CRLF、不得出现裸 LF。
- 两个 .bat 的 Python 选择从「只判断命令存在」改为**验证 `py -3` 真为 Python 3.12+**，
  否则回退 `python`；都不可用时仍给出清晰错误并 pause。

### 网页版认证与安全（设计级修复）

- **去掉 Cookie bearer**：此前 `?token=` 换取 `HttpOnly; SameSite=Strict` Cookie。Cookie 不按端口隔离，
  同机任意 `127.0.0.1:<其它端口>` 的本地 Web 服务都会收到它，可重放访问 API。
  现改为：`/?token=` 校验后 303 到 `/#token=…`，同源 JS 读入 **sessionStorage**（按源隔离）并
  `history.replaceState` 清掉地址栏 fragment；所有 `/api/*` 必须带 **`X-PC-Token`** 请求头；
  不再下发任何 Cookie；静态外壳（HTML/CSS/JS）公开可取且不含数据；空令牌时页面给出清晰指引。
- 所有 POST 一律要求 `X-PC-CSRF: 1`（即使带有效 X-PC-Token）；`X-PC-Token` 必须带有效值才通过鉴权
  （修正此前「任意非空 X-PC-Token 就跳过 CSRF」的校验不符声明问题）。
- 令牌比较按 bytes 进行，非 ASCII/孤立代理输入返回 403/401 而不是 500；`_authed` 不再让旧 Cookie 遮蔽有效请求头。
- JSON 编码对 Windows 文件名中的孤立代理码元使用 backslashreplace（输出合法 `\udXXX` 转义），不再 500。

### 清理正确性与一致性

- **回收站回退静默永久删除**：网页版强制 `recycle_fallback=False`（不再读取配置里的
  `recycle_error_fallback`）——「移入回收站」若失败就保留原文件计失败，绝不无确认永久删除。
- **同秒 session_id 冲突**：`_new_session_id` 增加 64 位随机后缀；同进程同秒多次清理/撤销不再命中错误旧会话。
- **同时选目标 + 清空回收站**：此类会话的 `undoable` / `can_undo` 为 false；`/api/undo`、`--undo-last`、
  MCP `undo` 都明确拒绝（刚移入的文件已被销毁，无法恢复）；历史「已撤销」状态落盘后不再显示撤销入口。
- **撤销幂等/去重**：撤销成功后写回 `undone_at` / `undone_count`，`can_undo=false`；同一 session 正在撤销或
  已有撤销任务运行时拒绝重复请求（409/429）。
- **历史落盘假成功**：`append_session` 写入后读回确认 session 存在，才设置 `session_id` /
  `history_recorded` / `undoable`；否则结果与事件如实说明「历史落盘未确认」。
- **仅压缩数据库口径**：`database_compact` 批次（按请求 targets 动作判定，而非成功数）结果与历史 mode 记为
  `compact`，新增 `compacted`、`compact_only`、`bin_only`、`requested_mode` 字段；仅清空回收站不再显示
  「已移入回收站 0 B」；混合批次中压缩计入压缩数，失败/跳过/消失如实显示。
- **同路径动作冲突**：同一文件同时被 `database_compact`（压缩）与浏览器数据删除等不同动作选中时，预览返回 400
  并提示二选一（此前按 selection 顺序静默取先到者，可能漏掉危险确认）。
- **预览/清理令牌**：同一 `preview_id` 重复 `POST /api/clean` 幂等返回已启动的 `job_id`（`already_started`），
  网络抖动重试不会重复清理；预览未成功不消耗令牌；一次只允许一个清理任务（429）；扫描并发上限 2；撤销并发上限 1；
  仅清空回收站不依赖扫描快照，也不依赖 `send2trash`（首次扫描中/扫描失败后/回收站不可用时也能清空）。
- 运行中的任务不再被任务表淘汰（此前满 40 个会挤掉正在执行的清理导致轮询 404）；待执行预览上限 64 并淘汰最旧；
  HTTP 连接设置 30 秒读取超时；Ctrl+C 退出前等待进行中的清理/撤销完成（再按一次 Ctrl+C 强制退出并警告）。
- `--web --admin` 未提权时先 UAC 提权（此前 `--admin` 被静默忽略）；`--web --json` / `--web --mcp` 明确报错(2)；
  `--web --version` 仍输出版本；`--deep` 的网页版扫描现在与 CLI 一致把遍历深度提升到至少 50（此前只开了 deep_only）。

### 前端交互与可访问性

- **轮询失败不再把已提交的清理退回可确认预览**：GET /api/jobs 有限重试（退避），仍失败进入「清理状态待确认」
  （可继续查询）；任务失败显示独立失败页，不再引导重复确认；撤销轮询同样重试并可重新查询。
- **预览失败不再永久转圈**：错误态提供「重试预览 / 重新扫描 / 取消」出口。
- **全跳过/全消失不再显示绿勾成功**：`skipped_in_use`、`vanished` 计入未处理；`deleted=0` 时显示
  「没有清理任何目标」与警示图标；回收站清空失败标题为「清空回收站失败」。
- 焦点管理：弹窗/抽屉打开时背景 `inert`、Tab 焦点陷阱、Esc/关闭后焦点还原到触发按钮；关闭后重置为默认清理方式。
- 扫描并发保护：启动完成前/扫描中禁用「重新扫描」「深度扫描」；`init` 只首次自动扫描；`startScan` 防重入；
  扫描完成后刷新 `/api/state`（回收站占用/管理员状态）。
- 暗色主题对比度：按钮/危险按钮/Toast 改用 `--on-primary` / `--on-danger`（暗色下深色文字，≥7:1）；
  `--muted` / `--faint` 提亮/加深到达标对比度；窄屏（≤520px）顶栏换行、隐藏副标题，320px 不再横向溢出。
- 「显示高风险」隐藏提示只统计真正有内容的高风险分类；历史来源标签汉化（网页版/命令行/MCP/粉碎）与
  「已撤销」徽标；回收站清空与压缩路径只显示相关字段；侧栏导航不再重建按钮以保留键盘焦点。
- 弹窗/列表去除高频 `aria-live` 刷屏；保留进度条 `aria-progressbar` 语义与用户操作触发的 `aria-live` 摘要。

### 测试与文档

- 新增 `tests/test_v103_web_ui.py` 中 v0.10.1 回归（共 75 条，含 bat CRLF、无 Cookie/请求头鉴权、幂等 clean、
  回退关闭、session 唯一、回收站组合不可撤销、已撤销状态、并发上限、端口 80 Origin、孤立代理 JSON 等）；
  全量测试 638 → 675。管理员权限下全量 673 passed / 2 skipped（此前 4 条 symlink 用例因缺权限失败现已通过）。
- 同步 `docs/web-ui.md`（安全模型、API 契约新字段、流程、已知边界、界面预览）、README、JSON 契约版本
  与 `docs/rules-audit.md`（版本 0.10.1）。

## 0.10.0 (2026-12)

> 主题：**网页版（本地 Web 控制台）** —— 把精力放到 UI 设计与交互体验上。
> 零新增第三方依赖（标准库 `http.server`）；不改变 CLI / MCP / 菜单的既有行为与删除范围。

### 启动方式

- 新增 `--web`：启动本地网页版控制台并自动打开默认浏览器；`--web-port N`（默认 8765，被占用自动顺延，0=系统分配）、
  `--no-browser`（只打印地址）、`--deep`（首次扫描用深度模式）。
- 新增根目录 `pc_cleaner_web.bat`：双击启动（等价 `python _launcher.py --web`），先过版本/平台门禁。
- 仅监听 `127.0.0.1`；每次启动生成 `secrets.token_urlsafe(24)` 访问令牌，URL `?token=` 换取
  `HttpOnly; SameSite=Strict` Cookie 并 303 跳转到 `/`；重启后旧地址失效。

### 界面与交互（`pc_cleaner/web/static/`）

- 单页控制台：顶栏权限/历史 → Hero（可释放空间大数字 + 一键推荐/重新扫描/深度扫描开关）→ 自动扫描进度条 →
  左侧分组导航/回收站 → 搜索/筛选/排序/显示高风险 → 分组卡片（风险徽标、推荐/需单独选择/需管理员标签、
  体积、目标数、展开逐项目标勾选）→ 底部已选摘要与「预览并清理」。
- 预览确认弹窗：三格摘要、清理方式二选一（移入回收站 / 永久删除）、危险原因（已汉化的分类名）、
  必须输入「确认清理」的二次确认、分类汇总 + 可折叠目标明细。
- 清理执行：弹窗内实时进度（n/N、进度条、当前目标、事件流、实时计数），运行中禁止关闭并拦截 beforeunload。
- 结果弹窗：已移入回收站 / 已释放主数字、统计网格（成功处理/部分清理/占用跳过/失败/已消失/实际释放）、
  「撤销本次清理」、回收站清空结果；完成后关闭自动刷新扫描。
- 历史抽屉：时间/方式/来源/统计/分类 chips，可撤销回收站会话；撤销结果弹窗如实显示 restored/skipped。
- 清空回收站：独立确认弹窗（只显示占用 + 不可恢复 + 确认文字，不再出现无关的清理方式二选一）。
- 视觉：玉绿主色 + 纸面浅底、明/暗主题 token、`prefers-reduced-motion`、响应式（1440 / 1040 / 720 / 440）、
  原生控件与 focus-visible、无外链字体/CDN、无内联脚本/样式（CSP `default-src 'self'`）。
- 所有服务端字符串用 `textContent` 渲染，避免文件名/标签导致的 XSS。

### 本地 HTTP 服务与安全（`pc_cleaner/web/server.py`）

- `WebState` 管理内存态：后台任务（最多 40，先进先出）、最近 6 次扫描快照（`scan_id`）、待执行预览清单
  （一次性、300s TTL）；扫描/清理/撤销在后台线程执行，前端轮询 `/api/jobs/<id>` 获取进度、事件与结果。
- API：`GET /api/state`、`POST /api/scan`、`GET /api/jobs/<id>`、`POST /api/preview`、`POST /api/clean`、
  `GET /api/history`、`POST /api/undo`。
- 校验：预览只接受扫描快照中存在的分类/目标（伪造路径、未知分类、管理员分类、空选择均 400）；
  危险操作（高风险分类 / 永久删除 / 清空回收站）要求 `acknowledge="确认清理"`（错误 409 且不消耗令牌）；
  全部 POST 需 `X-PC-CSRF: 1`（或 `X-PC-Token`），并校验 Host（防 DNS rebinding）与 Origin（同源）。
- 复用既有引擎与闸门：`scan_all`、`delete_targets`、`empty_recycle_bin`、`restore_paths`、`dangerous_reasons`、
  `make_deletion_audit_callback`、`make_session`/`append_session`——网页版不另起删除逻辑。
- 清理写入 `history.json`（`note="web"`）与 `audit.log`，历史/撤销按 `session_id` 精确匹配；回收站清空释放量如实计入。

### 文档与测试

- 新增 `docs/web-ui.md`：设计原则、启动方式、安全模型、信息架构、交互流程、视觉 token、HTTP API 契约、
  实现结构、测试与已知边界；README 增加「网页版」章节与启动命令。
- 新增 `tests/test_v103_web_ui.py`（40 条）：鉴权/Cookie/CSRF/Host/Origin/路径穿越/安全头、状态与扫描序列化、
  预览校验、危险确认、一次性令牌、清理与历史落盘、撤销、端口回退、仅回环绑定、CLI 参数、静态资源打包。
- 测试总数 598 → 638。

## [Unreleased] - 交付包 v0.9.30.2

> 主题：**安全收紧、审计一致性、开发缓存规则扩展与国产应用清理指南**。
> 项目内部版本保持 **0.9.29**；0.9.30.2 仅是本轮交付包标识，不代表正式版本升级。
> 不扩大高风险删除范围：新增规则仅为可重建的开发/浏览器缓存，并保持占用跳过或显式选择。

### 规则覆盖与开发缓存

- 修正 JetBrains IDE 日志目录：Windows 日志位于 `%LOCALAPPDATA%\JetBrains\<product><version>\log`，不再错误地从 `%APPDATA%` 查找。
- 新增 Android Studio Stable/Preview 版本化日志目录；仅匹配 `log` 子目录，不触碰配置、插件或项目。
- 新增 Unity Package Manager 默认全局缓存 `%LOCALAPPDATA%\Unity\cache`，标记为深度清理、占用跳过和显式选择；注明 `UPM_CACHE_ROOT` / `cacheRoot` 可改变实际位置。
- 不新增微信/QQ/企业微信/钉钉/WPS 等应用的猜测路径：厂商文档仅提供应用内清理入口或包含消息/草稿/设置的整体数据目录时，不把它们当作纯缓存直接删除。
- 本轮规则总量为 413（40 分类不变；相对 v0.9.29 的 390 条净增 23 条，新增 26 项、移除/替换 3 项）。

### 安全、审计与规则边界

- MCP 删除前重新扫描时，若已预览目标的类型、动作、分类、目标级安全策略或分类级风险等级发生变化，立即返回 `needs_repreview`，不再使用新扫描结果悄悄改变已确认的删除动作。
- MCP 清单摘要纳入目标类型、动作、分类、风险及占用处理策略等授权语义字段。
- 新增 MCP 动作漂移及分类/风险漂移回归测试。
- `--shred` 任一文件覆写或目录枚举失败时立即中止永久删除；单文件保留原文件，目录不进入递归删除。
- `os.write` 短写会循环补齐；`fsync` 失败不再被吞掉，避免将不完整覆写当作成功。
- 新增 shred 失败保留文件/目录、fsync 失败及短写重试回归测试。
- 进程占用检测新增三态结果：发现占用、确认未占用、无法确认；进程快照后端整体失败或单进程信息无法读取时，不再伪装成“未发现占用”。
- 清理引擎对 `skip_if_in_use` 目标在检测失败/不可用时采取失败关闭策略；即使配置 `partial_if_in_use`，检测状态未知也不会继续部分清理。
- 保留 `any_process_uses()` 旧接口以兼容现有调用方，安全删除路径改用 `check_process_use()`；新增回归测试覆盖后端失败、成功空快照及部分清理保护。
- 修复目录整体永久删除后的释放量测量：删除成功后目录已不存在属于预期结果，不再被误报为 `vanished`；若后置体积测量失败，仅将释放量保守记为 0，不反向污染删除结果。
- 清理引擎为失败、空目录跳过、部分清理等终态补齐审计事件；审计/进度回调异常不再把已经完成的删除误报为失败。
- CLI `--json --clean ... --yes` 现在与交互菜单/MCP 一样写入审计日志和会话历史；历史会话新增部分完成、占用跳过、消失、回收站体积及中断标记字段。
- CLI JSON 在清空回收站后再写入最终历史，回收站释放量/失败数不再漏记；菜单与 CLI 还会为回收站清空、失败或无操作写入独立审计事件。
- `partial` 状态统一覆盖硬失败和目录部分清理；单纯的进程占用安全跳过或目标在扫描后已消失仍单独报告，不伪装成执行失败。
- 新增目录删除后置测量、失败审计、审计回调故障隔离、CLI JSON 留痕及 MCP 部分清理状态回归测试。
- glob 扫描强制候选目标位于声明的 base 内；含 `..` 越界模式在规则校验阶段报错，运行时也会二次阻断。
- 扫描入口逐级检查 base 与候选路径的每个父组件，避免 glob 命中 `base/junction/Cache` 时只检查最终 Cache 而漏过中间 junction/symlink。
- 自定义规则校验对非字符串风险/type、错误路径字段、错误布尔值及负数/非整数阈值做类型校验；畸形 `targets` 不再被深度过滤静默吞掉，扫描器遇到非对象目标也安全跳过。
- 新增 glob 越界、glob 中间目录链接、畸形自定义规则与类型错误回归测试。
- 规则覆盖扩展：开发缓存新增 Poetry 官方缓存目录；Bun 全局 store 因可能被启用 globalStore 的项目通过链接引用，明确不加入直接删除规则。开发缓存仍为 moderate + all_excluded，不参与 `--all`。
- Edge/Chrome Beta、Dev、Canary 新增 Code Cache 与 GPUCache；Brave/Vivaldi/Opera 补充代码缓存与 Service Worker CacheStorage，Firefox 补充启动/着色器/缩略图缓存。这些路径差异较大，归入 low-confidence `app_caches_extra`，保持 all_excluded，仅供显式选择。
- 修正 Windows Delivery Optimization 缓存路径：从不准确的 ProgramData 候选改为 Microsoft Learn 记录的 NetworkService 默认 Cache 路径，保留管理员 + deep_only + 占用跳过闸门。
- 新增规则只覆盖可重建缓存，不新增用户文档、登录凭据、聊天记录、游戏存档或系统恢复数据目标。
- 新增规则扩展、风险闸门、官方来源与 Delivery Optimization 路径回归测试。

### 国产应用与影音软件清理指南

- 扩充 `docs/manual-app-cleanup.md`，覆盖微信、QQ、企业微信、钉钉、腾讯会议、百度网盘、夸克、阿里云盘、迅雷、哔哩哔哩、爱奇艺、腾讯视频、网易云音乐和 QQ 音乐的清理边界与手动处理建议。
- 对微信/QQ/企业微信等聊天应用明确区分缓存、聊天数据库、接收附件、离线文件与用户自定义存储目录，禁止将整个 `WeChat Files` / `Tencent Files` / `WXWork` 目录视作垃圾。
- 百度网盘与夸克仅记录厂商帮助中实际描述的本地/云端空间管理能力；未从 UI 文案臆测固定 Windows 缓存路径。
- 爱奇艺帮助中心指出客户端重装可能清除已下载影片；Bilibili 技术文章确认 PC 客户端具备本地存储与离线缓存，因此两者均不加入宽泛目录删除规则。
- 对现有 DingTalk/QQ/网易云音乐/企业微信精确 Cache/Logs 候选增加目标级风险说明；保持 low confidence、moderate、all_excluded 与 skip_if_in_use。规则总量仍为 413（40 分类），本轮不新增未经证实的自动删除路径。

## 0.9.29 (2026-12)

> 主题：**健壮性与持久化**（全面审查迭代 2：批次 A~G）。
> 不扩大删除范围、不放松闸门；规则数量不变（40 分类 / 390 目标 / 35 deep）。
> 四处行为变化均为收紧/如实方向，见各节标注。

### 持久化与配置（批次 A）

- **坏编码不再炸启动/落盘**：`load_history` / `load_config` 改捕 `(OSError, ValueError)`
  （`UnicodeDecodeError` 是 ValueError 子类，此前穿透），坏编码文件统一走
  `.corrupt-*` 备份 + 回退默认值。
- `save_history` 补 `flush + fsync`（与 config 同口径），断电不再留空文件。
- 跨进程锁抽为通用 `config.file_lock`：竞争时**短重试**（10×50ms），仍拿不到
  才无锁继续并向 stderr 告警（此前静默放弃互斥）；`update_config` 读-改-写
  全程持 `config.lock`（此前无锁，菜单与 MCP 并发会互相覆盖）。
- `audit.log` 超 5MB 轮转为 `audit.log.1`（保留一代），不再无限增长。
- `save_config` 改捕 `(OSError, TypeError, ValueError)`，不可序列化配置不再残留 tmp。
- `requirements.txt` 补齐遗漏的 `psutil>=5.9`，新增与 pyproject 依赖一致性测试。

### 规则信任边界（批次 B，行为变化①）

- 自定义规则合并前强制校验：非法分类/目标打 `_invalid` 标记，**扫描器一律跳过**
  （运行时安全），`--validate-rules` 仍列出错误（v0.9.18 契约保持），stderr 告警一次。
- **自定义分类缺省 risk 从 safe 改为 moderate，且默认 `all_excluded`（opt-in）**：
  裸写的自定义规则不再被 `--all` 和 `p` 推荐静默选中；显式声明尊重原值。
- 白名单清空根不再短路用户绝对保护：`protected_paths` 里位于 %TEMP% 等白名单根
  之下的显式保护路径，扫描器与引擎现在都尊重（此前被白名单放行分支绕过）。

### 系统探测正确性（批次 C，行为变化②③）

- **幽灵设备计数语义修正**：改为"全部设备 − 在线设备"差集（此前把全部设备数
  当幽灵数报告）；测不出如实 unknown，移除同样数全部设备的 pnputil 回退。
- **Get-Tpm 并入 PowerShell bundle**：TPM 从快项移入慢项组，不再单独冷启动
  PowerShell 挤占 11s 慢项预算；fast 模式 TPM 如实标"已跳过"（行为变化③）。
  体检输出按 16 项固定契约顺序排序，与快/慢执行分组解耦。
- **TPM 无 bundle 数据时返回 unknown**：仅注册表服务键存在不足以证明芯片状态；
  PowerShell 失败或 fast 模式不再误报 `ok`。
- 检查函数异常时兜底项保留**真实 key/label**（此前变成函数名或 unknown，
  破坏 16 项 key 契约）；健康契约测试降级下限相应调整为 11（10 快项 + slow_skipped）。
- **网络盘/断开共享不再 exists 探测**：lnk 卷判定、lnk 目标判定、registry 卷/文件
  判定统一改用 `GetDriveTypeW`（env.remote_or_missing_drive），DRIVE_REMOTE/
  DRIVE_NO_ROOT_DIR 一律按不可用处理，消除 SMB 超时卡顿。**行为变化②：指向
  网络盘的快捷方式/注册表候选永不判"失效/残留"**（收紧，与"网络位置不动"一致）。
- lnk ANSI 解码统一为**系统代码页优先**（`_decode_ansi`）：`_read_cstr` 此前先试
  UTF-8，部分 cp936 字节恰为合法 UTF-8 时解出错误路径 → 有效快捷方式被误判死链。

### 占用检测增强（批次 D）

- `process_snapshot` / `any_process_uses` 支持 `max_age`；**引擎删除期检查传 5s**，
  不再沿用扫描期 60s 旧快照漏检新起进程。
- 快照生成时一次性预解析 cmdline token / exe 规范化，匹配不再逐目标重复 split。
- 8.3 短名最佳努力折叠（`GetLongPathNameW`，带 memo，同盘符候选才展开），
  修复"进程短名 vs 目标长名"互匹配不上的漏报。
- 明确不做：Restart Manager / DLL / cwd / 内存映射检测（复杂度与开销不划算，
  引擎"回收站失败保留原文件"兜底；列为 v0.10 候选）。

### 终端 / MCP / 入口（批次 E，行为变化④）

- 终端宽度缓存加 1s TTL，菜单每轮主动 reset：窗口缩放后表格不再错位。
- `_supports_unicode` 改按真实控制台能力判断（VT / Windows Terminal / 代码页 65001）：
  强制 UTF-8 reconfigure 后 encoding 恒真，老控制台 ASCII 回退此前永不触发。
- **MCP `scan` 遵守 `enabled_categories`**（行为变化④：被禁用分类不再泄露体积，
  与 preview_delete 同口径）；清单上限 64（超限淘汰最旧）；`jsonrpc` 字段存在
  但 ≠"2.0" 拒绝（缺失暂容忍）。
- `--show-config` 纯只读（此前首次运行即写盘）；console-script 入口改经
  `__main__` 的版本/平台门禁（此前旧解释器上装完直接崩栈）。

### 菜单反馈（批次 F）

- `all` 帮助文案如实描述：x 显示高风险时 all 含高风险、需完整 yes 确认（行为不变）。
- 非法 token / 越界编号 / 越界区间不再静默丢弃：回显"已忽略/已按 1-n 展开"。
- 取消扫描改用 `ScanProgressDisplay.abort()` 清行，不再打印"扫描完成：找到 0 个目标"
  与"已取消"自相矛盾（menu + cli 两处取消路径）。

### 小边界（批次 G）

- sqlite 只读估算 URI 转义 `#`/空格/`%`（此前文件名含这些字符时 compact 目标静默漏报）。
- `is_reparse_point` 异常语义统一：`FileNotFoundError` → False（交给 vanished 语义，
  不误报"拒绝删除链接"），其它 OSError → True（保守视为链接）。
- 缓议至迭代 3：_walk_dir 深度语义、`\\?\` 长路径支持（与扫描器性能重构同批设计）。

### 测试

- 新增 `tests/test_v0929_robustness.py`（49 条，先红后绿）；健康契约测试降级下限
  12→11（TPM 移组）。测试总数 505→554。
- Windows-only 用例补齐 `skipif` 门禁；lnk/registry 的存在性探测改为模块内薄包装，
  测试不再替换全局 `os.path.exists`（避免 pytest 自身被污染）。

## 0.9.28 (2026-12)

> 主题：**安全承诺与统计真实性**（全面审查迭代 1：7 项 P0 修复）。
> 本版不扩大删除范围、不放松任何闸门；规则数量不变（40 分类 / 390 目标）。

### 删除引擎

- 修复**回收站模式 CLEAR 部分成功被误报为整目标失败**：旧实现用 `freed == 0`
  判"一个都没删掉"，而回收站模式 freed 恒为 0，"N 个子项进回收站、1 个被锁"
  被计为 failed（退出码 3、历史/审计口径矛盾）。现按"成功处理子项数 == 0"判定，
  部分成功计入 `skipped`，与永久删除模式同一口径。
- 一个子项都没删掉的 CLEAR，审计 mode 不再谎报 recycle/permanent，
  改记 `failed` / `skipped_in_use`。
- `empty_recycle_bin()` 的 `freed` 不再恒为 0：清空前后实测回收站体积、按差值
  如实上报；菜单侧复用引擎实测值，不再重复枚举回收站。

### 扫描器与规则

- `files_by_rule` 支持 `recursive`（默认 true，与 `broken_shortcuts` 同语义）；
  `downloads` 显式声明 `recursive: false`，落实"不递归、不碰子目录"的规则承诺
  （此前全树遍历，子目录里的大/旧文件也会被选中，与文案矛盾）。
- 统一根入口检查 `_base_scannable`：`glob_files` / `files_by_rule` /
  `zero_byte_files` / `compact_db` / `empty_dirs` / `broken_shortcuts` /
  `glob_dirs` 的 base 为 junction/符号链接或受保护路径时一律不扫
  （此前只有 clear_dir/delete_dir/find_dirs 有这道防御，其余会跟随根链接）。
- `validate_rules` 校验 `recursive` 的类型与适用类型。

### 交互与历史

- `o <分类编号>` 的单分类目标选择抽出为 `_select_targets_for_category`，
  补上 EOF/Ctrl+C 捕获（此前管道输入耗尽或中断时 input() 直接 traceback）。
- 历史会话只记录**实际删除/回收成功**的目标（经 audit 回调收集），不再写入
  全部计划目标：中断/失败/占用跳过/扫描后消失的目标从未被删，旧写法会让
  `--undo-last` 对从未删除的文件报"回收站无记录"。菜单与 MCP delete 同步修复。

### MCP

- 漂移检测收紧：已有目标**体积增长合计**超过 max(1MB, 5% 清单总量) → 拒绝执行
  （`needs_repreview`，返回 `grown_targets` / `grown_targets_bytes`）；此前任何
  体积变化都容忍，预览后暴涨的文件仍会被删。缩小/消失仍容忍；永远只删预览过的路径。
- `docs/mcp.md` 漂移检测表述与实现对齐（不再宣称"比对清单指纹、目标变化即拒绝"）。

### 测试

- 新增 `tests/test_v0928_fixes.py`（27 条）：回收站部分成功/全锁/占用/审计口径、
  非递归与校验器、7 类 handler 的 junction 根防御、`o <n>` EOF、历史真实性
  （menu + MCP）、MCP 暴涨闸门、清空回收站 freed。测试总数 478→505。

## 0.9.27 (2026-12)

> 主题：**跨分类目标表达式**。

### 交互

- `o` 总表支持直接输入 `1.2,3.4`（分类.目标），无需反复进入分类；支持 `1.2-4`、`2.all`、`1.2+3`。
- 表达式采用原子校验：任一分类/目标编号无效，整条表达式不生效，并显示错误，避免部分选中。
- 目标编号按当前排序（默认体积降序）计算，与详情页编号一致；规则数和安全闸门不变。

### 测试

- 新增表达式跨分类、区间、原子失败、选择循环集成测试；测试总数 475→478。

## 0.9.26 (2026-12)

> 主题：**跨分类逐项目标勾选**。

### 交互

- `o` 无参数进入跨分类目标选择表：显示每个分类的“已选/目标”和已选可释放空间，
  可多次进入不同分类累计选择，回车/`done` 完成，`0` 清空。
- `o <分类编号>` 保留单分类快捷方式；分类编号与汇总表一致。
- 选择循环只构造 `CategoryResult` 子集，不删除；高风险/永久删除/回收站确认仍由原有清理流程负责。
- 目标表保留 `[谨慎]`/`[高风险]` 风险标记与 `[单独]` 标记，避免把 opt-in 分类误当默认项。

### 测试

- 新增 `tests/test_v0926_multi_target.py`：跨分类合并、空目标过滤、选择循环累计。
- 测试总数 472→475；README 菜单键与测试数同步。

## 0.9.25 (2026-12)

> 主题：**高置信协作/商店应用缓存（+20 条）**。

### 规则扩展

- 新增 `collab_app_caches`（20 条，moderate + `all_excluded`，置信度 medium）：
  Microsoft Store 临时缓存、OneDrive 同步/安装日志、Slack/Discord/Teams 的日志与 Service Worker、
  VS Code 代码/GPU/Service Worker 缓存、Notion/Obsidian/Signal 的 Electron 缓存。
- 只清可重建缓存与日志，不碰聊天记录、登录态、云文件、扩展和设置；目标数 370→390，分类数 39→40。
- 新增 8 个来源：Slack、Discord、Microsoft Store、OneDrive、Microsoft Teams、Notion、Obsidian、Signal。

### 测试

- `tests/test_v0922_expansion.py` 增加 `collab_app_caches` 的 opt-in/路径边界断言。
- 测试总数 471→472；README 分类表与审计文档同步。

## 0.9.24 (2026-12)

> 主题：**目标级选择与“已选/总量”反馈**。

### 交互

- 菜单新增 `o <分类编号>`：先看该分类的目标列表，再输入编号/区间/`all`，只清理选中的目标；`0` 或回车取消。
- 普通选择后显示“已选 X 个分类 / Y 个目标 / 可释放 Z”，对应火绒的“已选中/共发现”反馈。
- 目标行按分类风险显示 `[谨慎]` / `[高风险]`，目标级 `risk` 可覆盖分类风险；`0` 清空选择，`p` 恢复推荐。
- 不改变风险闸门：高风险分类、永久删除、清空回收站仍按原确认流程执行。

### 测试

- 新增 `tests/test_v0924_target_selection.py`（3 条）：子集选择保留元数据、`all`/取消、风险提示。
- 测试总数 468→471；规则数量不变（39 分类 / 370 目标）。

## 0.9.23 (2026-12)

> 主题：**广度扩展第二批：应用/游戏缓存（+40 条）**。

### 规则扩展

- 新增 `app_caches_extra`（40 条，moderate + `all_excluded`，置信度 low）：
  Office 2013/WPS/OneNote、Adobe Camera Raw/Bridge/Photoshop/Illustrator/Premiere/Media Encoder、
  DaVinci Resolve/Blender/Autodesk、钉钉/QQ/网易云/企业微信、EA/Ubisoft/Rockstar/Minecraft/
  Roblox/Epic/Battle.net/GOG/Riot 日志，以及 Chromium/Edge Beta/Dev/Canary、Chrome Beta/Dev/Canary 缓存。
- 只清 Cache/Logs，不碰文档、聊天记录、游戏存档、配置；新路径先标 low，待 Windows 实机复核。
- 目标数 330→370，分类数 38→39；deep_only 保持 35。
- 新增 2 条测试：应用缓存批次计数/opt-in/路径边界，以及 39 个分类的界面分组覆盖。
- 测试总数 466→468；审计文档与 README 分类表同步。

### 交互

- 汇总表按 `system / apps / dev / downloads / traces / shortcuts / advanced` 插入分组标题，
  把 39 个分类折叠成火绒式的大类视图；分组来自 `rules.category_group()`。
- 模型预留目标级 `risk` / `default_selected` 字段，供下一批逐项风险与默认勾选使用。

## 0.9.22 (2026-12)

> 主题：**广度扩展第一批：虚拟化 / 远控 / 系统日志（+30 条）**。

### 规则扩展

- 新增 `virtualization_caches`（12 条，moderate + 管理员 + `all_excluded`）：
  VMware 临时/支持日志、Docker Desktop 日志与 buildx 缓存、VirtualBox 服务/临时日志、
  WSL 临时目录与日志；只清日志/缓存，不碰 VM 磁盘、快照、Docker 镜像/卷、WSL vhdx。
- 新增 `remote_desktop_caches`（12 条，moderate + 管理员 + `all_excluded`）：
  ToDesk / 向日葵 / AnyDesk / TeamViewer 的 Logs 与 trace；不碰配置、设备 ID、凭据。
- `system_logs` 补 6 条：IIS 站点日志、IIS Express、ASP.NET 临时编译文件（32/64 位）、
  WindowsBackup、MeasuredBoot；`.evtx` 仍在 `forensic_logs`。
- 目标数 300→330，分类数 36→38；deep_only 保持 35。
- 新增 7 个证据来源：VMware KB、Docker Docs、ToDesk、向日葵、AnyDesk、TeamViewer、
  Microsoft IIS；新增分类置信度先标 `low`，明确尚未在 Windows 实机逐项复验。

### 测试

- 新增 `tests/test_v0922_expansion.py`（5 条）：扩展计数、新分类 opt-in、禁止 VM 磁盘/
  凭据路径、IIS/ASP.NET 目标、分类说明完整性。
- 测试总数 461→466；README 分类表、审计文档与安全边界同步。

## 0.9.21 (2026-12)

> 主题：**300 条规则的可信度工程（Windows-only 静态审计）**。

### 证据链与可信度

- `rules.json` 新增顶层 `sources` 证据目录（厂商文档 / BleachBit、Dism++ 上游规则 /
  本机观察），36 个分类全部补 `trust`：confidence、sources、reviewed_at、
  verification、scope、rationale；每条目标都有 `label`，并可通过自身 `why`
  或分类 `note` 追溯。
- 新增 `validate_rule_trust()` 与 `trust_summary()`；`--validate-rules` 在原有
  格式校验后输出可信度摘要（低置信度只提示、不拦截）。
- 新增 `tools/audit_rules.py`，从 `rules.json` 生成 `docs/rules-audit.md`
  （36 分类总表 + 300 条目标明细），并支持 `--check` 校验文档是否过期。

### 路径与风险闸门

- 修正 3 条已确认路径：Firefox `cache2` 改用 `%LOCALAPPDATA%`；Opera
  `Cache/GPUCache` 改用 `%LOCALAPPDATA%` 并支持 `Default/Cache`；Zoom 增加
  官方建议的 `%APPDATA%\Zoom\data`。
- 新增 `forensic_logs`（risky + 需管理员 + `all_excluded`）：把 `system_admin`
  与 `extreme_stealth` 中的 `.evtx` 事件日志集中隔离；事件日志不是缓存，默认不选。
- 新增 `cloud_reauth`（moderate + `all_excluded`）：OneDrive `FileCoAuth`
  清空后需重新登录，移出 safe 分类。
- `dev_caches`、`usage_traces` 改为 `all_excluded`，避免 `--all` 隐式清理开发缓存
  与使用痕迹；重复目标显式登记 `overlap`，不再静默重复。
- 分类数 34→36，目标数保持 300；deep_only 36→35（FileCoAuth 不再要求深度扫描）。

### 文档与测试

- README 分类表扩到 36 个，修正 `system_temp` 仍写“最近文档”的旧文案；
  安全边界新增“事件日志不混入普通清理”。
- 新增 `tests/test_v0921_trust.py`（9 条）静态校验来源解析、300 条说明、
  风险闸门、错路径、重复登记与审计文档同步；测试总数 452→461。

## 0.9.20 (2026-12)

> 主题：**测试与覆盖率工程化（Windows-only 基线）**。

### 测试工程

- 给 39 个 Windows 专属用例补上平台门禁：CLI 契约测试、Windows 字面路径、
  快捷方式卷判定、`%WINDIR%` 保护等在非 Windows 平台自动 skip，不再以失败形式
  出现；Windows CI 仍执行全部 452 条。
- 新增 `tests/test_v0920_quality.py`（23 条）：覆盖回收站回退统计、CLEAR 目标
  消失/空目录、嵌套 `.git` 保护、shred 不跟随符号链接、目录体积排除链接目标、
  `skip_if_in_use` / `partial_if_in_use`、COMPACT 统计、配置导入导出与规则校验命令。

### 覆盖率

- dev 依赖加入 `pytest-cov`，新增 `[tool.coverage.*]` 配置；CI 运行
  `--cov=pc_cleaner --cov-report=term-missing --cov-report=xml` 并上传
  `coverage.xml`。覆盖率阈值按 Windows 实测基线设置，避免用 Linux 数字拍板。

### 契约与文案

- JSON 契约测试改为只判定 JSON 字符串**之外**的旁白；`rules.json` 的
  `label` / `note` 是数据，不再被当成 stdout 污染。恢复两处被旧测试倒逼改写的
  自然文案（「请确认」「确认不再需要」）。

## 0.9.19 (2026-11)

> 主题：**上一轮审查中仍成立的 P2/P3 收尾**。

### 占用检测与 shred

- `psutil` 改为必需依赖：`skip_if_in_use` 现在默认能读取进程 exe / cmdline /
  `open_files()`；导入失败仍回退 PowerShell，但不再把“自动跳过”建立在可选依赖上。
- `--shred` 与回收站模式互斥：默认回收站下不再静默忽略，而是返回
  `needs_confirmation` 并提示改用 `--permanent`；JSON 路径同样拒绝执行。

### 配置与保护边界

- `save_config` 改为临时文件 + `fsync` + `os.replace` 原子替换，失败抛 `OSError`，
  不再静默返回“保存成功”；损坏的 `config.json` 会先备份为
  `config.json.corrupt-*` 再回退默认值。
- `is_clear_under_protected` 不再死代码：受保护清空白名单（`System32\LogFiles`、
  `winevt\Logs`）下的 DELETE 目标默认拒绝；只有 CLEAR 的子项显式放行。
- 校验器拒绝把整个 `%USERPROFILE%` / `~` 作为清理目标，避免自定义规则覆盖
  文档、桌面和用户注册表配置单元。

### 分类与文档

- `database_compact` 从 `safe` 改为 `moderate`，不再进入 `p` 推荐。
- `java_rdp_legacy` / `crash_telemetry` 的系统字体缓存、遥测 ServiceStore 移入
  `system_admin`（需管理员）；规则 34 分类 / 300 目标 / 36 条 deep。
- CI 最终闸门纳入 `--version` 与 `--validate-rules`；MCP 文档删除“清空回收站”的
  不实声明。
- 新增 `tests/test_v0919_audit.py`（11 条）；测试总数 429。

## 0.9.18 (2026-11)

> 主题：**上一版审查遗留的 P0/P1 与统计真实性**。

### 删除安全

- `_rmtree` / `_delete_path` 在递归删除前对整棵树做预检：每一层都执行
  `_guard_path` 与 `is_protected`，缓存目录中嵌套的 `.git`、微信数据目录等
  受保护子树不再被普通项目目录“掩护”着整体删除。
- 直接拒绝包含重解析点的目录树；预检在删除任何文件之前完成，避免半清空。

### 分类边界

- `system_logs` 从 `safe` 改为 `moderate` + `require_admin`：未提权时不扫描、
  不进入 `p` 推荐；移除 `%WINDIR%/security/logs`、事件日志归档
  `winevt/Logs/Archive-*.evtx`、`ProgramData/.../SystemData` 三个高风险目标。
- 规则总数从 304 变为 301，深度规则从 38 变为 36。

### 选择与统计

- `scan_all` 新增 `claim_keys`：先确定选中分类再跨分类去重；未选中分类
  （尤其 `downloads_installers` 等 `all_excluded`）不再抢走 `downloads` 的目标。
- `delete_dir` 支持 `paths` 多候选写法，扫描器与校验器一致。
- `_delete_path` 返回实际执行模式：回收站失败回退永久删除时计入 `freed`，
  审计记 `permanent`，不再虚报 `recycled`。
- CLEAR 目标在删除前消失时计入 `vanished`；空目录/无子项可清时不再算 `deleted`。

### 其他

- `--validate-rules` 改为校验内置 + `custom_rules`；`paths` 必须是合法字符串列表。
- MCP `older_than_days` 只作用于文件目标，与 CLI 一致。
- 危险操作 `--yes` 的二次确认要求完整输入 `yes`。
- 系统关键文件名单加入用户注册表配置单元 `NTUSER.DAT` / `UsrClass.dat`。
- 串行扫描同样捕获单分类异常，不再让一个分类拖垮整次扫描。
- 新增 `tests/test_v0918_audit.py`（8 条）；测试总数 418。

## 0.9.17 (2026-11)

> 主题：**安全修复**（外部代码审查确认的 P0/P1）。

### 快捷方式

- 解析 `CommonNetworkRelativeLink`（NetName + CommonPathSuffix），不再把
  LinkInfo 的 Unicode 偏移字段当作路径；网络共享快捷方式一律 `UNKNOWN`，
  不参与失效判定，避免把有效的共享快捷方式当死链删除。

### 删除引擎

- 用自带的安全遍历替换 `shutil.rmtree`：遇到符号链接 / junction 立即中止，
  不递归、不删除链接本身；`--shred` 的预覆写也显式跳过重解析点，
  防止覆写链接指向的数据。

### MCP 与提权

- `acknowledge_danger` 改为严格布尔判定：字符串 `"false"` 不再被当作授权。
- 提权命令行对 `&|<>^()` 等 cmd 元字符强制加引号，路径中的 `&` 不再被
  解释为命令分隔符。

### 保护名单

- 显式加入 `Windows\Installer` 与 `Windows\System32\DriverStore`，
  与 SECURITY.md 的系统组件承诺一致。

### 验证

- 新增 `tests/test_v0917_security.py`（8 条）；测试总数 410；
- Linux 上 ruff / mypy 全绿；Windows CI 待本次推送验证。

## 0.9.16 (2026-11)

> 主题：**精简文档**（五项改进中的第五项）。本版不改变任何清理规则、交互或删除行为。

### README

- 从 410 行压到 233 行：删除逐版本功能考古、重复的安全说明和冗长命令表；
  保留“快速开始 / 能力 / 34 个分类 / 安全边界 / 常用命令 / JSON / MCP / 配置 / 测试”。
- 修正旧文档里“Windows 之外平台可运行”的错误表述：本工具只适配 Windows。
- 分类表仍覆盖 `rules.json` 的全部 34 个 key；保留 `--deep` / `--max-depth` / 50 层的说明。

### CHANGELOG

- 主文件只保留最近 5 个版本（0.9.12–0.9.16），从 1250 行压到约 150 行；
- 0.2.0–0.9.11 的完整历史移到 [docs/changelog-archive.md](docs/changelog-archive.md)，不丢信息。

### 文档一致性

- `TestDocsMatchImplementation` 9 条继续通过：版本号、测试数 402、分类表、规则数量互相一致；
- `docs/json-contract.md` 版本同步到 0.9.16，`schema_version` 仍为 1；
- 规则仍是 34 分类 / 304 目标 / 38 条 deep，`validate_rules()` 0 error / 0 warning。

### 边界

- 本版只改文档，未在 Windows 实机运行，未打包；
- 文档精简不删除历史：旧版本记录在 archive 中可查。

## 0.9.15 (2026-11)

> 主题：**增强工程质量**（五项改进中的第四项）。本版不改变清理规则与删除范围。

### 质量闸门

- `pyproject.toml` 新增 `ruff`（E4/E7/E9/F/I/B）与 `mypy`（`platform = "win32"`、
  `check_untyped_defs = true`）配置；`dev` extra 同步加入 `ruff` / `mypy`。
- GitHub Actions 在 Windows × Python 3.12 上新增 `ruff check` 与 `mypy` 两个硬闸门，
  与 pytest、规则校验、健康检查一起构成发布前检查。
- 清理 21 处未使用导入、14 处导入顺序、2 处空 f-string；测试代码同步整理。
- 修复类型检查暴露的局部变量复用与异常链问题：`menu` 的删除结果改名
  `delete_result`，`engine` 的回收站条目循环变量改名 `entry`，`raise ... from ...`
  明确链路上文；`rules` 的存活性审计补齐 5 元组类型。

### 健壮性

- `console._reconfigure_utf8_stream` 改为先 `getattr` 再调用：StringIO、已关闭流、
  不支持 `reconfigure` 的嵌入流不再依赖 `AttributeError` 兜底。
- MCP stdio 复用同一个助手，协议流与普通 UI 流的 UTF-8 处理不再两套实现。
- `engine` 中路径解析 / 数据库压缩失败时的 `PermissionError` 补充 `from None` /
  `from exc`，异常链不再含糊。

### 仓库卫生

- 删除被误跟踪的 `pc_junk_cleaner.egg-info/` 构建产物（`.gitignore` 早已忽略该目录）；
- 新增 v0.9.15 质量回归测试：质量闸门配置、UTF-8 流助手、egg-info 跟踪状态。

### 工程

- 新增 3 条测试，测试总数 399 → 402；`validate_rules()` 保持 0 error / 0 warning。
- 版本号同步到 `0.9.15`（`__init__.py`、`pyproject.toml`、`rules.json`、README、JSON 契约）。

### 边界

- 本版只做工程质量与仓库卫生，不新增/删除任何清理规则，不改变用户可见的清理行为。
- 未在 Windows 实机运行验收；未打包 exe（第四项默认不打包，打包留到最终交付）。
- Linux 上只能验证 lint / mypy / 平台无关测试；Windows 路径语义用例仍以 Windows CI 为准。

## 0.9.14 (2026-11)

> 主题：**优化使用体验**（五项改进中的第三项；按要求先不打包）。

### 一键推荐

- 菜单新增 `p`：自动选中所有 safe 分类，以及 `game_caches`、`game_runtime_cache`、`live_stream_cache`、`webview2_caches` 四个可重建的 moderate 缓存。
- 推荐流程先展示分类、目标数、合计空间和排除范围，再走一次确认；不再把 30 个分类编号和 12 行路径一次性铺在屏幕上。
- 推荐列表刻意不包含：高风险分类、Downloads 个人文件、开发缓存、使用痕迹、系统升级残留和需管理员分类；不会顺带清空回收站。

### 菜单

- `D`（大写）在菜单内开/关深度模式并重新扫描；不再需要退出程序后自己拼 `--deep`。
- `e` 在菜单内直接发起 UAC 提权重启，并把当前深度状态和原参数转发给新进程。
- 清理完成文案改为“已移入回收站 X（可恢复；清空回收站后才会释放）”或“已释放 X”，不再把两种口径混成一句“释放约 X”。
- 失败、部分完成、占用跳过分开显示，并给出关闭占用程序、重扫、清空回收站等下一步。
- 启动首屏直接提示“输入 p 一键推荐清理”；删除方式、管理员状态和快捷键更醒目。
- `pc_cleaner.bat` 的 Python 提示从 3.10+ 修正为 3.12+。

### 信息设计

- `CategoryResult` 新增 `note`；`rules.json` 的分类说明进入 `d` 详情页、`--detail` 报告、扫描导出 JSON、`--json` 信封和 MCP 扫描结果。
- 推荐页脚与推荐概览会显示“推荐多少、清什么、为什么不包含下载/开发缓存”，不再让用户自己猜。

### 安全边界

- 本版只改交互与文案，不扩大删除范围；`p` 的推荐白名单是显式代码常量，新增 moderate 分类不会自动进入推荐。
- 高风险分类仍需 `x` / `--risky` 显式开启；回收站清空仍需单独 `r` 或 `--clean recycle_bin`；管理员分类仍需 `e` 或 `--admin`。
- 未打包、未在 Windows 实机验收；Linux 上只做静态校验和平台无关测试。`tests/test_v0911_fixes.py` 的 Windows 路径语义用例仍不适用于 Linux。

### 工程

- 新增 8 条 UX 回归测试，测试总数 391 → 399；`validate_rules()` 保持 0 error / 0 warning。
- 版本号同步到 `0.9.14`（`__init__.py`、`pyproject.toml`、`rules.json`、README）。

## 0.9.13 (2026-11)

> 主题：**改革清理收益**（五项改进中的第二项）。

### 默认收益

- `office_caches` 3 条、`media_caches` 2 条与 `wechat_cache` 7 条从 `deep_only` 提升为默认扫描：Office/WPS 缓存、Adobe 媒体缓存、微信小程序/插件/内置浏览器缓存不再需要 `--deep`。
- 默认分类的 deep 规则从 50 条降到 38 条；规则总数仍为 34 分类 / 304 目标。

### 占用时部分清理

- `Target` 新增 `partial_if_in_use`；分类级 `partial_if_in_use` 让 CLEAR 缓存/临时目录在程序运行时只清未锁定子项，而不是整目标跳过。
- 覆盖 `web_cache`、`office_caches`、`media_caches`、`gpu_caches`、`comm_caches`、`system_temp` 等 12 个缓存/临时分类；`wechat_cache` 仍保持整类跳过，避免微信运行时删除正在使用的小程序包。
- `dev_caches`（npm `_npx`）、`system_admin`（Windows 更新缓存）等危险目标仍保持整目标跳过。
- 全部子项都锁定/失败时计入 `skipped_in_use`，不会假装成功。

### 工程

- 新增 7 条收益回归测试；测试总数 391；`validate_rules` 保持 0 error / 0 warning。

## 0.9.12 (2026-11)

> 主题：**完善清理覆盖**（五项改进中的第一项）。

### 清理覆盖

- 新增 `downloads_temp`：Downloads 根目录的 `.crdownload` / `.part` / `.partial` / `.opdownload` / `.download` 未完成下载残片，要求 30 天未修改。
- 新增 `downloads_installers`：Downloads 根目录的 exe/msi/msix/appx/iso/zip/7z/rar/cab，按体积与 90/180 天阈值筛选；`all_excluded`，不随 `--all` 选中。
- 新增 `downloads_extracted`：仅当压缩包旁存在同名解压目录（`foo.zip` 与 `foo/` 并存）时才清理压缩包，避免误删尚未解压的下载。
- 新增 `system_wer`（需管理员）：ProgramData 下的 WER `ReportArchive` / `ReportQueue` / `Temp`，与用户级 `crash_telemetry` 分开。
- 扩展 `system_admin`：`$WinREAgent`、设备元数据缓存、服务账户字体缓存。
- 扩展 `gpu_caches`：Intel ShaderCache、NVIDIA ComputeCache。
- 扩展 `comm_caches`：Slack、Microsoft Teams、飞书/Lark。
- 扩展 `web_cache`：QQ 浏览器、搜狗浏览器。

### 安全与工程

- `CategoryResult` 新增 `all_excluded`；`--all` 与菜单 `all` 不再选中下载安装包/已解压压缩包/RDP 旧缓存，但仍可单独选择。
- `glob_files` 新增 `require_extracted_sibling`，并在 `validate_rules` 中校验类型与适用范围。
- `downloads` 不再重复安装包规则（拆到 `downloads_installers`），避免跨分类重复计数。
- 新增 6 条覆盖回归测试；规则总数 34 分类 / 304 目标，`validate_rules` 保持 0 error / 0 warning。
