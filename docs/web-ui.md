# 网页版设计（v0.12.1）· 本地 Web 控制台

> 目标：让 PC Cleaner 不止是"命令行 + 菜单"，而是打开浏览器就能用的本地清理控制台。
> 设计关键词：**Aurora Glass（现代通透）、可信、先预览后执行、默认可恢复**。
> 本文档同时是启动方式说明、交互设计规范、视觉规范与 API 契约。

---

## 1. 设计原则

| 原则 | 落到界面上的做法 |
| --- | --- |
| **本地且私有** | 仅监听 `127.0.0.1`；每次启动生成访问令牌；无 CDN、无外链字体、无遥测，离线可用。 |
| **先预览，再确认** | 勾选只是"打算"；点击「预览并清理」后弹窗列出分类、目标、体积与清理方式，确认才开始。 |
| **默认可恢复** | 默认「移入回收站」；结果显示"已移入回收站 X"而不是"已释放 X"；可一键撤销。 |
| **危险操作必须显式确认** | 高风险分类 / 永久删除 / 清空回收站必须在弹窗里**手动输入「确认清理」**，服务端二次校验。 |
| **一屏看懂** | 顶部一句话说清价值与当前空间；每个分类一张卡：名称、说明、风险、体积、目标数。 |
| **渐进披露** | 分类卡默认收起；需要时展开逐项目标勾选；路径与明细放在可折叠区域。 |
| **与 CLI / MCP 同一套安全闸门** | 网页版只做展示与调度，扫描/删除/危险判定/历史/审计全部复用现有模块，不另起删除逻辑。 |

---

## 2. 网页版启动方式

### 2.1 三种入口（等价）

```powershell
# ① 最直接：启动本地服务并自动打开默认浏览器
python -m pc_cleaner --web

# ② 不自动开浏览器（适合远程桌面 / 只想复制地址）
python -m pc_cleaner --web --no-browser

# ③ 指定端口（默认 8765；被占用时自动顺延到下一个空闲端口，0=系统分配）
python -m pc_cleaner --web --web-port 9000

# ④ 启动即启用深度扫描（等同 --deep：更深遍历 + deep_only 规则）
python -m pc_cleaner --web --deep
```

**双击启动**：项目根目录的 `pc_cleaner_web.bat`（等价于 `python _launcher.py --web`）。
它会先做 Python 版本 / Windows 平台门禁，再启动网页版；关闭窗口或按 `Ctrl+C` 即停止服务。

**终端输出**（示例）：

```
  PC Cleaner 网页版 v0.12.1 已启动
  访问地址: http://127.0.0.1:8765/?token=6xQ...（每次启动都不同）
  仅监听本机 127.0.0.1 · 关闭此窗口或按 Ctrl+C 停止服务
  （访问令牌与本次运行绑定；重启后请使用新地址）
```

打开地址后，服务端校验令牌并 303 跳转到 `/#token=…`；同源 JS 把令牌读入 `sessionStorage`
（按 scheme + host + port 隔离），立即 `history.replaceState` 清掉地址栏 fragment。之后所有
API 请求由 JS 带 `X-PC-Token` 请求头；**不下发 Cookie**。刷新页面仍有效；重启服务后旧地址失效。
（v0.10.1 起正式改为纯请求头认证，不再使用 Cookie——见 §3。）

### 2.2 为什么这样设计

- **不用选目录 / 不用装依赖**：Python 标准库 `http.server` 实现，零新增第三方依赖，和 CLI 一起装好即可。
- **端口被占用不报错**：显式端口冲突时自动向后尝试最多 20 个端口，仍失败回退系统分配——用户只需点击一次。
- **自动打开、可用 `--no-browser` 关闭**：普通用户双击 bat 最顺；自动化/无桌面环境用 `--no-browser` 拿 URL。
- **不引入 Electron / 本地网页套壳**：浏览器就是渲染器，升级只改 Python 包；手机在同一台机器上也能访问
  （但默认不监听局域网，安全优先）。

### 2.3 启动参数一览

| 参数 | 说明 |
| --- | --- |
| `--web` | 启动本地网页版控制台（仅监听 127.0.0.1），处理优先级高于其他扫描/清理参数 |
| `--web-port N` | 监听端口，默认 `8765`；`0` 表示由系统分配；被占用时自动顺延 |
| `--no-browser` | 不调用 `webbrowser.open`，只打印访问地址 |
| `--deep` | 网页版首次扫描使用深度模式（界面上的「深度扫描」开关可随时切换并重扫）；与 CLI `--deep` 同语义，遍历深度至少 50 |
| `--admin` | 配合 `--web`：未提权时先走 UAC 提权重启，再以管理员身份启动网页版（v0.10.1） |

> 网页版不改变 `--json`、`--mcp`、交互菜单等已有入口的行为。`--web` 优先于扫描/清理参数；
> 与 `--json` / `--mcp` 同时使用会报用法错误（退出码 2），`--web --version` 仍输出版本。
> `pc_cleaner_web.bat` 启动前会用 `py -3 -c "..."` 验证解释器版本 ≥ 3.12，不满足时回退 `python`。

---

## 3. 安全模型

| 层级 | 机制 |
| --- | --- |
| **监听面** | 仅绑定 `127.0.0.1`；`create_server(host≠127.0.0.1)` 直接 `ValueError`。不提供局域网/公网模式。 |
| **访问令牌** | 每次启动 `secrets.token_urlsafe(24)`；`?token=` 校验后 303 到 `/#token=…`；同源 JS 存入 `sessionStorage`；**所有 `/api/*` 必须带 `X-PC-Token` 请求头**；`secrets.compare_digest` 比较 bytes（非 ASCII 返回 401/403 而非 500）；重启即失效。 |
| **不使用 Cookie** | v0.10.1 起**不下发任何 Cookie**。Cookie 不按端口隔离，会被同机 `127.0.0.1:<其它端口>` 的本地 Web 服务收到并可重放；`sessionStorage` 按源隔离，令牌不会随前往其它端口的请求泄露。静态外壳（HTML/CSS/JS/图标）公开可取且不含数据。 |
| **CSRF** | 所有 `POST` 一律需要 `X-PC-CSRF: 1` 自定义头（即使带有效 `X-PC-Token`）；配合仅请求头的鉴权，跨站表单无法携带。 |
| **Host / Origin** | `Host` 必须等于 `127.0.0.1:<port>` 或 `localhost:<port>`（防 DNS rebinding；80 端口允许无端口形式）；带 `Origin` 的请求必须同源（80 端口接受无端口 Origin）。 |
| **CSP / 头** | `Content-Security-Policy: default-src 'self'; style-src 'self'; script-src 'self'; ...`；`X-Frame-Options: DENY`、`X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`。无内联脚本/样式，无外链资源。 |
| **静态资源** | 只允许 `static/` 下白名单文件名（正则 `^[A-Za-z0-9_.-]+$`），解析后校验父目录，阻止路径穿越。 |
| **两阶段清理** | `POST /api/preview` 依据**最近一次扫描快照**校验所选目标（不在快照内的路径、未知分类、管理员分类、同一路径动作冲突一律 400），签发一次性 `preview_id`（300 秒 TTL）。`POST /api/clean` 必须带该 id；同一 `preview_id` 重复提交**幂等**返回原 `job_id`（`already_started:true`），网络抖动重试不会重复执行。仅清空回收站不需要扫描快照。 |
| **危险确认** | 预览调用 `service.dangerous_reasons`：高风险分类 / 永久删除 / 清空回收站任一命中 → `needs_acknowledge=true`。`clean` 必须带 `acknowledge="确认清理"`；确认错误 409 且**不消耗令牌**。 |
| **不做静默永久删除** | 网页版强制 `recycle_fallback=False`（不读取 `config.recycle_error_fallback`）：选「移入回收站」后若 `send2trash` 失败就保留原文件并计入 failed，绝不无确认回退永久删除。 |
| **并发限制** | 同时最多 2 个扫描、1 个清理、1 个撤销任务（超出 429）；同一会话撤销中/已撤销则 409/400；运行中任务不会被任务上限淘汰；待执行预览上限 64、清理请求映射上限 256；HTTP 连接 30 秒读取超时。 |
| **服务端兜底** | 清理仍走 `engine.delete_targets` 的二次防御（`_guard_path`、受保护路径、重解析点、占用检测等）；网页层不绕过、不扩大范围。 |
| **XSS 防护** | 前端所有服务端字符串（文件名、分类说明、路径等）用 `textContent` 写入 DOM；不使用 `innerHTML` 渲染数据。 |
| **审计留痕** | 清理写 `history.json`（`note="web"`）与 `audit.log`；`audit.log` 记录每个终态（成功/失败/跳过/占用/消失），`history.targets`（可撤销清单）只收录实际产生删除效果的目标。`append_session` 后读回确认落盘成功，才向界面宣称 `history_recorded` / `undoable`。 |

> 设计取舍：**不做多用户 / 远程访问 / 账户体系**。这是本机个人工具，令牌 + 回环地址已覆盖威胁模型；
> 若需要远程使用，请通过 SSH 隧道或系统远程桌面，而不是放开监听地址。

---

## 4. 信息架构

```
┌───────────────────────────────────────────────────────────────────────────┐
│ 悬浮玻璃顶栏（sticky） [Brand v0.12.1]          [权限] [☀/☾] [清理历史 N] │
├───────────────────────────────────────────────────────────────────────────┤
│ Hero（左）                                              概览卡（右）       │
│  · 本地安全清理 / 默认移入回收站                        存储概览 · 状态     │
│  · 大标题：让电脑，轻一点。                              ◯ 环形仪表（192px）│
│  · 说明两行                                              中心：可清理总量   │
│  · [应用推荐方案 · 2.28 GB] [重新扫描] [深度扫描开关]      或已选体积 / 占比  │
│                                                          分类数 · 目标数    │
│                                                         ┌ 推荐可清理 / 用时 / 模式 ┐
│                                                         └ 安全/谨慎/高风险 体积 ─┘
│  扫描进度条（扫描中显示：当前分类 · n/N · 实时发现目标与体积）                   │
├──────────────┬────────────────────────────────────────────────────────────┤
│ 侧栏（sticky）│ 工具栏：[搜索… Ctrl K] [全部|可清理|已选] [排序▾] [□ 显示高风险] │
│ · 分类浏览     │ 分组标题（彩色图标 + 系统 / 软件 / 开发 / …）                   │
│   全部、各组   │ ┌ 分类卡（玻璃层）─────────────────────────────────────────┐ │
│ · 回收站占用   │ │ ☑ [图标] 系统临时文件 [安全][推荐]           167.35 MB  ⌄  │ │
│   + 清空按钮   │ │          说明文字（≤2 行）                       32 个目标  │ │
│ · 安全提示     │ │ ── 展开后：全选/全不选 + 逐项目标（自绘复选框、路径、大小）│ │
│               │ └─────────────────────────────────────────────────────────┘ │
│               │  ……                                                        │
├──────────────┴────────────────────────────────────────────────────────────┤
│ 悬浮操作坞（玻璃、悬浮底部 18px）：已选 [7 分类][68 目标] · 2.24 GB [清空选择] │
│                                  默认：移入回收站 · 可恢复   [核对并清理 →] │
└───────────────────────────────────────────────────────────────────────────┘
```

### 4.1 组件职责

| 组件 | 职责 |
| --- | --- |
| **顶栏（悬浮玻璃）** | 品牌 + 版本 chip、权限状态、☀/☾ 主题切换（`aria-label` 随主题更新）、清理历史入口与条数。滚动时保持 sticky，并用渐变遮罩防止内容从顶部“穿帮”。 |
| **Hero** | 一屏给出价值说明与三个主动作：**应用推荐方案**（只套用推荐勾选，按钮显示推荐体积 / 已应用状态）、重新扫描、深度扫描开关。左侧另有**系统盘可用条**（来自 `/api/state.disk`：C: 可用 / 总量 / 已用 %）。 |
| **概览卡** | 环形仪表（SVG，`pathLength=100`）：扫描中 = 扫描进度；完成后未选 = 推荐占比；已选 = 已选占比。中心数字随之切换（总量 / 已选体积），下方三列统计（推荐可清理 / 扫描用时 / 扫描模式）、风险体积图例与**风险分布堆叠条**。 |
| **扫描进度条** | 扫描期间出现：当前分类名、n/总分类、渐变进度条、已发现目标数与体积（来自 `on_category_done` 实时回调）；完成自动收起。 |
| **侧栏** | 带彩色分组图标的锚点导航（显示每组分类数）、回收站占用与「清空回收站」入口、安全提示。`sticky` 吸顶。 |
| **工具栏** | 搜索（分类名/说明/文件名/路径，120ms 防抖；`Ctrl+K`/`⌘K` 聚焦并全选，`Esc` 失焦）、筛选、排序、显示高风险。 |
| **分类卡** | 自绘复选框（整类全选 / 部分 indeterminate）、**分类级彩色图标**（未设计的分类回退分组图标）、名称 + 风险徽标 + 推荐/需单独选择/需管理员标签、说明（≤2 行）、体积、目标数、展开按钮；选中态整卡主色描边 + 3px 光环 + 淡色底。 |
| **目标列表** | 展开后按体积降序（最多 150 行，超出提示），标题显示「共 N 项 · M 个文件」；每行：自绘复选框、动作类型（清空/删除/文件/压缩）、标签、完整路径（省略号 + title）、大小、目标级风险徽标。 |
| **悬浮操作坞** | 固定在视口底部（玻璃 + 模糊）：已选分类/目标/体积、清空选择、默认清理方式提示、主按钮「核对并清理」。≤440px 压缩为单行（只留「已选 + 体积 + 清空选择」+ 主按钮）。 |
| **确认弹窗** | 三块摘要 → 清理方式两卡（图标 + 单选；永久删除卡为危险色）→ 危险提示 → 确认文字输入 → 将清理的分类与明细（可折叠）→ 取消/确认。**头部固定、正文内部滚动、footer 在滚动区外**，矮屏下主按钮也始终可见。 |
| **执行弹窗** | 弹窗原地切到进度视图：n/N、渐变进度条、当前目标、实时计数、最近 10 条事件流（深色控制台风）、保持窗口打开提示。 |
| **结果弹窗** | 图标 + 标题 + 主数字（已移入回收站 X / 已释放 X / 已压缩…）；部分成功时顶部标签变琥珀「部分完成」、主数字变琥珀、补一行「未处理：…」；tiles 随数量自适应（2 个即两等分）；撤销/历史/完成。 |
| **撤销结果** | 大数字 `N 项已恢复` + 标题 + 跳过列表。 |
| **历史抽屉** | 右侧滑出玻璃抽屉：顶部**汇总条**（清理次数 / 处理目标 / 已释放 / 进回收站）+ 时间、方式、来源、统计、分类中文标签 chips；`已撤销` 为中性灰徽标；可撤销会话有「撤销此清理」。 |
| **Toast** | 右下角单条轻提示（同时只保留最新一条；打开弹窗时自动清除），3.8 秒后滑出淡出。 |
| **主题** | 右上角 ☀/☾ 切换浅色/深色；首帧由 `theme.js` 同步设置 `html[data-theme]`（避免闪烁）；选择写入 `localStorage('pc_cleaner_theme')`，未选过时跟随 `prefers-color-scheme`。 |

---


## 5. 关键交互流程

### 5.1 首次打开（自动扫描）

1. `GET /api/state` → 读取版本、管理员状态、回收站是否可用、默认清理方式、分组标签、回收站占用。
2. 自动 `POST /api/scan {deep: false}` → 后台线程执行 `scan_all`；页面显示扫描进度条与骨架屏。
3. 完成后 `POST /api/scan` 返回的 job.result 里含 `scan_id` 与完整序列化分类/目标；页面切到分类列表。
4. 空结果：显示"很干净，没有发现可清理的内容"引导开启深度扫描。

### 5.2 选内容

- **应用推荐方案**（原“一键推荐”，等价 CLI 的 `p` / `recommended_categories`）：safe 分类 + 白名单 moderate，跳过 risky/需管理员/需单独选择/空分类。**只选中，不执行**；按钮显示推荐体积，套用后变为「已应用推荐」；真正开始清理的是主按钮「核对并清理」。
- **整类勾选**：点分类复选框；全选 → 取消；部分选中时显示 indeterminate。
- **逐项勾选**：展开分类 → 单个目标复选框变化 → 分类变为部分选中/全选。
- **筛选**：全部 / 可清理（有目标）/ 已选；搜索；排序。
- **显示高风险**：默认关闭（与 CLI 默认一致）；打开后高风险分类以红色左边线与「高风险」徽标展示，可被选中，但进入确认时需输入「确认清理」。
- **需单独选择**（`all_excluded`）与**需管理员**（`admin_blocked`）分类都有明确标签；管理员分类当前不可勾选，说明"请以管理员身份重新启动网页版"。
- **清空选择**：底部「清空选择」。
- 选择状态：`Map<分类key, Set<目标path>>`；底部实时显示 `分类数 · 目标数 · 体积` 与已选占比。

### 5.3 预览与确认（核心闸门）

1. 点击「核对并清理」→ `POST /api/preview {scan_id, selection, mode, recycle_bin}`。
2. 服务端按扫描快照校验选择、计算 `dangerous`（高风险/永久/清空回收站）、返回 `preview_id`（300s、一次性）、摘要与最多 300 项明细。
3. 弹窗显示：
   - **摘要三格**：分类 / 目标 / 预计空间；
   - **清理方式**：移入回收站（推荐；回收站不可用时禁用）/ 永久删除（不可恢复）；
   - 若含危险项：红色提示区列出原因（分类名已汉化）；
   - 若 `needs_acknowledge`：输入框要求完整输入「确认清理」，未输入正确时确认按钮禁用且为危险红；输入正确后变为可点；
   - 「将清理的内容」分类汇总行 + 「查看目标明细」折叠列表。
4. **切换清理方式**会重新调用 `/api/preview` 更新 `dangerous`/`needs_acknowledge`/令牌（慢一点但保证确认内容与执行一致）。
5. 点击确认 → `POST /api/clean {preview_id, acknowledge}` → 成功返回 `job_id`。
6. 清理方式只对本次弹窗有效：取消/关闭后回到默认清理方式（避免下次意外沿用试过的「永久删除」）。
7. **预览失败**（冲突、快照失效、网络错误）不会永久转圈：弹窗给出「重试预览 / 重新扫描 / 取消」。
8. **确认可安全重试**：同一 `preview_id` 的 `/api/clean` 提交是幂等的；网络中断后再次点确认会接上原任务或真正启动，
   不会开始第二个清理（客户端不会在未知状态下退回可确认的预览重新要新令牌）。

### 5.4 执行与结果

- 弹窗进入运行视图：轮询 `/api/jobs/<id>`（240ms），显示 progress、事件流、实时计数。
- 轮询失败会有限重试 + 退避；仍失败进入「清理状态待确认」页，只能「继续查询」同一 `job_id` 或关闭，
  **不会退回可确认的预览**。任务 `status="error"` 显示独立失败页（不再引导重复确认）。
- 运行中关闭按钮禁用、Esc 无效、`beforeunload` 拦截（防误关）；确认前可随时取消。
- 结果视图按三种口径分别展示：
  - **普通清理**：大号「已移入回收站 2.05 GB」或「已释放 512 MB」；有失败/部分清理/占用跳过/已消失时警示图标 +
    「清理完成，部分项目未处理」；**没有任何目标被处理时**显示「没有清理任何目标」与「未清理任何目标」。
  - **仅压缩数据库**（`compact_only`）：大号「已压缩数据库 X」，说明 VACUUM 不删数据；全部失败时「数据库压缩未完成」。
  - **仅清空回收站**（`bin_only`）：「已清空回收站 X」/「回收站清空失败」/「回收站本来就是空的」，不再显示
    「已移入回收站 0 B」。
  - 统计：成功处理 / 压缩数据库 / 部分清理 / 占用跳过 / 失败 / 已消失 / 实际释放（有值才显示）。
  - 回收站清空结果单独说明（失败/成功/本来就是空）；混合清理中压缩的释放量也会计入「实际释放」。
  - 按钮：**撤销本次清理**（仅回收站模式、有成功目标、有历史会话且未清空回收站）、查看清理历史、完成。
- 关闭结果弹窗且确有内容变化 → 自动重新扫描刷新列表（toast 提示）。

### 5.5 撤销

- 结果弹窗「撤销本次清理」或历史抽屉「撤销此清理」→ `POST /api/undo {session_id}` → 任务轮询 → 恢复结果
  （已全部恢复 / 部分恢复成功 / 未能恢复，列出 skipped 原因）。
- 仅回收站模式可撤销；永久删除、仅压缩、同时清空过回收站的会话没有撤销按钮/接口返回 400。
- 恢复成功后服务端把 `undone_at` / `undone_count` 写回该会话：历史显示「已撤销」徽标、`can_undo=false`，再点撤销被拒绝；
  同一会话正在撤销中 409，已有撤销任务运行 429。
- 撤销轮询失败同样有限重试；失败页提供「重新查询」（重查同一 `undo` job）与「完成」。

### 5.6 清空回收站

- 侧栏「清空回收站」（占用 > 0 可点）→ `POST /api/preview {selection: [], recycle_bin: true}` → 弹窗只显示
  "回收站占用 + 不可恢复提示 + 确认文字输入 + 清空回收站 · X"（**不显示清理方式二选一**，因为清空回收站与删除方式无关）。
- **不依赖扫描快照**：首次扫描进行中、扫描失败后、甚至没有 scan_id 都能清空（`scan_id` 可省略）。
  **不依赖 send2trash**：`recycle_available=false` 时清空回收站仍可用（仅在把文件移入回收站时才校验该依赖）。
- 同样需要输入「确认清理」。结果并入清理历史（`categories` 含 `recycle_bin`，`targets` 为空，不可撤销）。
- 与其它目标同批提交时（API 允许、界面不提供）：刚移入回收站的文件也会被清空，`undoable` / `can_undo` 一律为 false，
  撤销接口与 `--undo-last` / MCP `undo` 都会明确拒绝。

### 5.7 键盘与无障碍

- `Ctrl+K` / `⌘K` 聚焦搜索框并全选；搜索框内 `Esc` 失焦退出（不误关其它东西）；弹窗 / 抽屉打开时不抢焦点。
- `Esc` 关闭抽屉或弹窗（运行中不关闭）；打开期间背景 `inert`（不可聚焦/读屏），Tab 在弹窗内首尾循环（焦点陷阱）；
  关闭后焦点还原到打开它的按钮。
- 弹窗 `role="dialog" aria-modal="true"`；按钮/复选框均有可读标签，原生 checkbox/radio 提供键盘操作，`:focus-visible` 高亮。
- 进度仅用 `role="progressbar"` 的 `aria-valuenow` 表达（不再对高频更新的扫描条使用 `aria-live` 刷屏）；
  `aria-live` 只用于用户操作触发的选择摘要与 toast。
- 支持 `prefers-reduced-motion`（关闭动画）。主题：右上角 ☀/☾ 手动切换；首帧 `theme.js` 读
  `localStorage('pc_cleaner_theme')`，未选择过时跟随 `prefers-color-scheme`；两套主题对比度均 ≥ AA。

---

## 6. 视觉规范（v0.12.0 · Aurora Glass 持续打磨）

### 6.1 设计语言与 token

- **Aurora Glass**：底层是 `--bg` 上的四团径向极光（绿 / 蓝 / 紫 / 暖橙）+ 26px 点阵；`.ambient::before` 26s 缓慢漂移（`prefers-reduced-motion` 关闭）。上层是半透明 surface 卡片与带 `backdrop-filter: blur()` 的玻璃顶栏 / 操作坞 / 弹窗遮罩。
- 字体：`Segoe UI Variable Display / Text → Segoe UI → Microsoft YaHei UI → PingFang SC → Noto Sans SC`，无外链字体；路径与事件流用 `Cascadia Code / Consolas`；数字 `font-variant-numeric: tabular-nums`。
- 字阶：Hero `clamp(40px, 4.4vw, 58px) / 720`；弹窗标题 25px；分类名 15.5px；正文 13–14px；辅助 12–12.5px；路径 11.5px 等宽。
- 圆角：卡片 20px、Hero / 弹窗 26–28px、弹窗内 tile 16px、按钮 14–16px、徽标 / 胶囊全圆。
- 动效：`--ease: cubic-bezier(.22,.9,.24,1)`；环形弧线 0.75s；弹窗 / 抽屉 0.28s；进度条 0.28–0.32s；卡片 hover 抬升 1px；全部在 `prefers-reduced-motion` 下关闭。

| 语义 token | 浅色 | 深色 |
| --- | --- | --- |
| 背景 `--bg` / 极光 | `#eef4f0` + 绿/蓝/紫/橙 radial | `#060b0e` + 更亮的同色极光 |
| 文字 `--ink` / `--ink-2` / `--muted` / `--faint` | `#0b1a14` / `#2b4036` / `#4b6056` / `#5b6f65` | `#e9f4ef` / `#b8ccc2` / `#98aea3` / `#859b90` |
| 卡片 `--surface` / `--surface-2` / `--surface-soft` | 白 78% / 92% / 50% | 深色 72% / 90% / 白 3.5% |
| 玻璃 `--glass` / 边 `--glass-border` / 高光 | 白 62% / 深绿 9% / inset 白 70% | 深色 60% / 白 9% / inset 白 7% |
| 主色 `--accent` → `--accent-2` → `--accent-3` | `#12a37c` → `#0894b6` → `#7b68ee` | `#2fd6a8` → `#3cc8f5` → `#a78bfa` |
| 主按钮渐变 `--btn-from` → `--btn-to` / 其上文字 | `#0a7d5f` → `#0a6e8a` / 白 | `#62eacb` → `#3cc8f5` / `#03231b`（深色字） |
| 危险 `--danger` / soft / 其上文字 | `#b93a2b` / 9% / 白 | `#ff9b8f` / 12% / `#2a0b07` |
| 谨慎 `--amber` / 信息 `--info` | `#93600c` / `#22639f`（各配浅底） | `#f2c163` / `#8bc8ff` |
| 描边 `--line` / `--line-strong`；`--ring-track` | 深绿 9% / 17% / 10% | 白 7.5% / 15% / 9% |

- 勾选框：`appearance: none` 自绘圆角方块；选中 = `--check-mark`（data: SVG 对勾）+ 主色渐变；indeterminate = 横杠；对勾颜色随主题反色（浅色白勾 / 深色深勾，`--check-mark` 每个主题一份）。
- 风险色只用于徽标 / 边线 / 危险提示：安全 = accent 浅底、谨慎 = amber、高风险 = danger 浅底 + 卡片危险描边。
- 分组图标色（仅装饰，旁边始终有文字）：`g-system` 蓝、`g-apps` 紫、`g-dev` 青绿、`g-downloads` 琥珀、`g-traces` 玫红、`g-shortcuts` 青蓝、`g-advanced` 橙红、`g-all` 主色；未知分组使用 `ICON.group.default` 文件夹图标兜底。
- 对比度：正文 / 小字对所在表面 ≥ WCAG AA（4.5:1）；深色下主按钮用深色字（`--on-accent`）避免浅底白字；危险按钮同理。禁用态统一用中性 `--surface-tint` + `--faint`，不使用低对比度的半透明色。

### 6.2 视觉层次

- **Hero 大标题**（58px / 720）+ 绿→青→紫渐变强调词，是全页唯一“营销语气”的位置；eyebrow 为玻璃胶囊 + 呼吸光点。
- **环形仪表优先**：192px 渐变弧（可清理 / 已选 / 扫描进度三态同构），中心大数字 38px，下方三列小统计；数值切换有 0.75s 弧线过渡。
- **数字优先**：分类右上体积 18px 粗体（tabular），目标数小字；结果页大数字 34px 渐变文字（警示态为琥珀）。
- **玻璃只用在结构层**：顶栏、操作坞、Hero 概览卡、modal / drawer / 遮罩；普通卡片用 78% 不透明 surface（避免满屏 blur 拖慢性能）。
- **选中态**：整卡主色描边 + 3px 光环 + `--surface-selected` 底色 + 渐变勾选框；环形仪表与操作坞数字同步。
- **危险语义**：永久删除模式选中卡用 danger 描边 / 底色；部分成功结果用 amber 标签 + amber 主数字 + 未处理说明。
- **一致性**：主标题与仪表弧同为“绿 → 青 → 紫”走向；清空回收站与确认弹窗共用同一套卡片、圆角与内高光。

### 6.3 响应式

| 断点 | 变化 |
| --- | --- |
| `≤1120px` | 侧栏变横向卡片网格；Hero 单列，概览卡限宽 640px 居中。 |
| `≤760px` | 顶栏内边距收紧；Hero 标题 `clamp(34px,9.4vw,46px)`；分类卡换行、`cat-main` 让位图标、`cat-side` 另起一行右对齐；弹窗 `max-height: calc(100dvh - 42px)`、正文内滚、footer 留在外面；清理方式卡保持两列（≤440 隐藏装饰图标）；操作坞主按钮整行。 |
| `≤560px` | 隐藏品牌副标题、版本 chip、权限 chip；主题按钮 36px；隐藏 `Ctrl K` 提示。 |
| `≤440px` | 工具栏搜索独占一行；操作坞压缩成单行（隐藏分类 / 目标小胶囊，保留已选 + 体积 + 清空选择）；`review-group` 名称省略不折行；tile 字号收紧。 |
| `≤360px` | 隐藏「清理历史」文字（保留图标 + 计数）；隐藏主按钮箭头并缩小内边距；320px 实测 `scrollWidth == innerWidth`，无横向滚动。 |

- 触控目标：按钮 / 复选框 / 展开按钮 ≥ 20px（图标按钮 38px、主题按钮 36px、主按钮高度 ≥ 44px）。
- 焦点可见：统一 `:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }`；弹窗内 Tab 首尾循环，关闭后焦点还原到触发按钮；打开期间背景 `inert`。
- 深色 `--on-accent: #03231b` / `--on-danger: #2a0b07`；toast 使用 surface 玻璃样式 + 语义色圆点。

### 6.4 动效系统（v0.12.0）

| 触发 | 动画 | 实现 / 约束 |
| --- | --- | --- |
| 切换主题 | 以 ☀/☾ 为圆心的圆形扩散 560ms | `document.startViewTransition` + `clip-path`；不支持或 reduced-motion → 直接切换 |
| 选择 / 取消分类或推荐 | 环形弧 0.75s；中心数字 460ms 滚动 | SVG `stroke-dashoffset` 过渡 + rAF 插值；`heroNumber.last` 只在数值变化时动画 |
| 扫描完成 | 分类卡按 40ms 错峰上浮（只播一次）；Hero 卡 / 顶栏进入 | `S.freshList` 一次性标记 + `.is-enter` / `--i`；`animation-fill-mode: backwards` 不压 hover |
| 扫描中 | 进度条流光 1.5s、环形弧呼吸 1.8s、状态点 blink、骨架 shimmer | 仅 `is-scanning` 时启用的装饰动画 |
| 展开目标 | 明细从 -4px 渐现 0.26s | `.targets { animation: targets-in ... }` |
| 勾选 / 结果 | 复选框 tick-pop 0.2s；结果图标 pop 0.5s；主数字 rise 0.4s | 状态反馈，不改变布局 |
| Toast | 进入 0.24s；3.8s 后 `.is-leaving` 滑出淡出 | 同时只保留一条；打开弹窗时清除 |
| 减弱动效 | 动画 / 过渡时长压到 0.001ms，并清零 `animation-delay` | `@media (prefers-reduced-motion: reduce)` |

- 动效只用于**状态变化**：不自动循环播放内容级动画；`is-enter` 在扫描完成时消费一次。
- `pct=0` 时隐藏仪表填充弧（0.25s opacity），消除圆头 `linecap` 在 0% 处的蓝色“幽灵点”。
- 新信息块：**系统盘可用条**（`/api/state.disk`）、**风险分布堆叠条**（安全/谨慎/高风险宽度 = 体积占比）、
  **历史汇总**（清理次数/处理目标/已释放/进回收站）、目标标题「N 个文件」、分类级图标（未设计的回退分组图标）；
  空态提供「开启深度扫描并重新扫描」「清空搜索」「回到全部」等出口。

---


## 7. HTTP API 契约（本地，仅 127.0.0.1）

**认证（v0.10.1）**：静态外壳（`/`、`/static/*`）公开可取、不含数据；所有 `/api/*` 必须带有效的
`X-PC-Token: <启动令牌>` 请求头（同源 JS 从 `sessionStorage` 取出）。**不使用 Cookie**。所有 `POST` 一律还需
`X-PC-CSRF: 1`。`Host`/`Origin` 校验同 §3。
响应均为 JSON：成功 `{ok:true, ...}`；错误 `{ok:false, error:"中文说明"}` + 对应 HTTP 状态码（400/401/403/404/409/413/429/500）。

| 方法 | 路径 | 请求 | 响应要点 |
| --- | --- | --- | --- |
| GET | `/` | 无 token → 静态外壳；`?token=` → 校验后 303 到 `/#token=…` | HTML 外壳或 303/403；**不设 Set-Cookie** |
| GET | `/static/<file>` | — | `index.html` / `app.css` / `app.js` / `theme.js` / `favicon.svg`（无需鉴权） |
| GET | `/api/state` | 需令牌头 | `version, admin, elevated, recycle_available, default_mode, deep_default, show_risky_default, scan_depth, scan_workers, group_labels, group_order, recycle_bin{size_bytes,size}, disk{drive,total_bytes,used_bytes,free_bytes,total,used,free,percent_used}\|null, preview_ttl_seconds, acknowledge_text` |
| POST | `/api/scan` | `{deep?: bool}` | `{ok, job_id}`；任务结果 `result = {scan_id, deep, created, duration, categories[], totals{size_bytes,target_count,categories_with_content,recommended_categories,recommended_size_bytes}}`；`deep=true` 时遍历深度 ≥50，同时最多 2 个运行中扫描（超出 429） |
| GET | `/api/jobs/<id>` | 需令牌头 | `{ok, job:{id,kind,status("running"\|"done"\|"error"),progress{current,total,label},events[],partial[],stats,result,error}}` |
| POST | `/api/preview` | `{scan_id?, selection:[{category, paths[]}], mode?: "recycle"\|"permanent", recycle_bin?:bool}` | `{ok, preview_id, expires_in_seconds, mode, categories[{key,label,risk,target_count,size_bytes,size}], target_count, total_bytes, total_size, recycle_bin, recycle_bin_size_bytes, recycle_bin_size, dangerous[], needs_acknowledge, acknowledge_text, items[{category,category_label,path,label,action,action_label,size_bytes,size,risk}], items_truncated, item_count}`；仅清空回收站（`selection:[]`+`recycle_bin:true`）可省略 `scan_id`；`mode` 非字符串/非法 → 400 |
| POST | `/api/clean` | `{preview_id, acknowledge?:"确认清理"}` | `{ok, job_id, already_started?}`；同一 `preview_id` 重复提交幂等返回同一 `job_id`；运行中已有清理任务 → 429（不消耗令牌）。任务结果 `result = {session_id, mode("recycle"\|"permanent"\|"compact"), requested_mode, compacted, compact_only, bin_only, categories[], deleted, failed, skipped, skipped_in_use, vanished, freed_bytes, recycled_bytes, freed, recycled, processed_count, history_recorded, undoable, recycle_bin}` |
| GET | `/api/history` | 需令牌头 | `{ok, total, sessions:[{session_id,ts,mode("recycle"\|"permanent"\|"compact"),note,deleted,failed,skipped,skipped_in_use,vanished,freed_bytes,recycled_bytes,freed,recycled,categories[],target_count,can_undo,undone,undone_at,interrupted}]}`（最新在前） |
| POST | `/api/undo` | `{session_id}` | `{ok, job_id}`；任务结果 `result = {session_id, restored[], skipped[], restored_count, skipped_count, ok}`；同一会话撤销中 409、已撤销 400、已有撤销任务 429 |

**分类对象**（scan job 的 `categories[]`）除上面字段外还含 `note, group, group_label, requires_admin, admin_blocked, all_excluded, scanned, file_count, recommended, targets[]`；
**目标对象**（`targets[]`）含 `path, name, kind("file"|"dir"), action("clear"|"delete"|"compact"), action_label, label, size_bytes, size, file_count, risk, skip_if_in_use`。
**系统盘快照（v0.12.0）**：`/api/state.disk` 为只读的 `shutil.disk_usage(%SystemDrive%)` 结果（bytes + 格式化值 +
`percent_used`，失败为 `null`），仅用于 Hero 左侧容量条；不参与任何扫描/清理判定，也不缓存历史。
**结果口径字段**（v0.10.1）：`compact_only=true` 当且仅当本次请求的 targets 全是 `compact` 且没有 `recycle_bin`（无论成功数）；
`bin_only=true` 表示只清空回收站（请求中没有普通 targets）；`requested_mode` 是用户选择的删除方式（`recycle`/`permanent`），
`mode` 在 `compact_only` 时为 `compact`。`undoable=true` 需满足：回收站模式 + 有实际成功目标 + 历史会话确认落盘 + 未清空回收站。

错误语义示例：
- 缺/错令牌 → `401`；缺 CSRF、跨站 Origin、非法 Host → `403`；路径穿越/未知静态文件/未知路由 → `404`；
- 预览选择不在扫描快照中 / 未知分类 / 管理员分类 / 空选择 / 同路径不同动作冲突 / 坏类型 → `400`；
- `clean` 危险操作未正确输入确认 → `409`（令牌仍可用）；预览过期或已使用 → `400`；已有清理任务运行 → `429`；
- `undo` 找不到会话 → `404`；非回收站会话 / 同时清空回收站的会话 / 已撤销 → `400`；正在恢复 → `409`；已有恢复任务 → `429`；
- 同时运行的扫描任务超过 2 个 → 429；请求体 > 2MB → 413；参数冲突（`--web --json` / `--web --mcp`） → 退出码 2。

---

## 8. 实现结构

```
pc_cleaner/web/
  __init__.py          # 对外导出 serve_web / create_server / WebState
  server.py            # ThreadingHTTPServer + 路由 + 鉴权 + 内存态（任务/快照/预览）+ 后台线程
  static/index.html    # 单页骨架（无内联脚本/样式、无外链）
  static/app.css       # Aurora Glass 设计 token、明暗主题、组件、响应式、动效（约 1400 行）
  static/theme.js      # 首帧主题初始化（localStorage / prefers-color-scheme → html[data-theme]）
  static/app.js        # 原生 JS 状态机与渲染（约 2080 行；含 sessionStorage 令牌读取 / X-PC-Token 请求头）
  static/favicon.svg
pc_cleaner_web.bat     # Windows 双击启动器（UTF-8 无 BOM + CRLF；验证 py -3 ≥3.12 否则回退 python）
pc_cleaner.bat         # 命令行交互菜单启动器（同样验证解释器版本）
docs/web-ui.md         # 本文档
tests/test_v103_web_ui.py       # 接口/安全回归（75 个测试函数，参数化后 78 项）
tests/test_v110_web_ui_design.py  # 24 条视觉重设计契约
tests/test_v112_ui_polish.py      # 15 条 v0.12.0 动效/信息/流程契约
```

**服务端内存态（`WebState`）**：`token`、`jobs`（上限 40；只淘汰非运行中的最旧任务，运行中永不淘汰）、`scans`（最近 6 次扫描快照，普通预览只认快照；仅清空回收站不需要）、`previews`（待执行清单，上限 64、TTL 300s，淘汰最旧）、`clean_requests`（`preview_id → job_id` 幂等映射，上限 256）、`undoing`（正在撤销的 session 集合）。
**后台任务**：`threading.Thread` 运行 `_run_scan_job` / `_run_clean_job` / `_run_undo_job`；异常捕获为 `status="error"` + `error` 文案；心跳/事件/结果都在 `state.lock` 保护下读写。并发上限：扫描 2 / 清理 1 / 撤销 1；HTTP 连接 timeout 30s。
**与现有模块的关系**：`scan_all`（scanner）、`delete_targets`/`empty_recycle_bin`/`restore_paths`（engine）、`dangerous_reasons`（service）、`make_deletion_audit_callback`/`make_session`/`append_session`/`update_session`/`record_recycle_bin_audit`（history）、`load_config`/`resolve_workers`（config）、`recommended_categories`（menu）——全部直接复用。

---

## 9. 测试与验证

- `tests/test_v103_web_ui.py`（75 个测试函数，参数化后 78 项）：令牌头鉴权（无 Cookie）、fragment 跳转、CSRF/Host/Origin（含 80 端口）、路径穿越/安全头、
  状态与扫描序列化、预览校验（未知分类、伪造路径、管理员分类、空选择、坏类型、同路径动作冲突）、危险确认（高风险/永久/回收站）、
  clean 幂等、清理与历史落盘读回确认、无历史不可撤销、回收站组合不可撤销、撤销已撤销状态与并发上限、仅压缩口径、
  deep=50、端口校验/端口 80、bat CRLF 与解释器验证、`--web --admin` 提权、`--web --json/--mcp` 报错、静态资源打包。
- `tests/test_v110_web_ui_design.py`（24 条）：首帧主题脚本顺序、双主题令牌完整、主题切换接线与持久化、环形仪表标记与 JS 驱动、
  「应用推荐方案 / 核对并清理」文案与已应用状态、风险图例体积、按钮图标不被文案覆盖、分组图标覆盖与兜底、
  导航/卡片/分组标题带图标、Ctrl+K/Esc、单条 toast 与弹窗清理、清理方式图标/危险态、部分成功警示态、
  弹窗内滚与 footer 独立、历史中文化、自定义复选框、响应式断点、离线无外链、新资源打包、a11y 守卫、深浅色对勾差异。
- `tests/test_v112_ui_polish.py`（15 条）：`disk` 快照形状 / 异常为 null / `%SystemDrive%` / state 接线、磁盘行、
  风险分布条、历史汇总、目标文件数、分类级图标与回退、空态深度扫描 / 清空搜索 / 回到全部、View Transition 与回退、
  Hero 数字滚动、错峰入场只消费一次、tick-pop / result-pop / scan-flow / ring-breathe / toast is-leaving、
  reduced-motion 清零 delay、关闭弹窗清理移出的 footer。
- 手动/自动化浏览器验证（无头 Edge + CDP）：真实扫描（41 分类）→ 推荐 → 展开目标 → 确认弹窗 → 清理进度 → 结果 → 高风险确认 →
  历史 → 撤销 → 回收站弹窗；v0.10.1 另验证：URL hash 自动清除、`document.cookie` 为空、刷新后 sessionStorage 令牌仍有效、
  Esc 关闭后焦点还原、320px 无横向溢出。v0.11.0 用同一套 CDP 流程验证：1440 / 768 / 390 / 320 宽度、浅色 + 深色、
  扫描中 / 完成 / 已选 / 已应用推荐 / 核对 / 永久删除确认 / 清空回收站 / 运行中 / 结果（含部分跳过）/ 撤销结果 / 历史；
  另用注入 mock 数据的隔离流程覆盖结果与撤销态，不触碰真实文件。实测：无横向溢出、390 宽模态框 802px 高且主按钮在首屏内、
  控制台零错误。
- v0.12.0 验证（同一 CDP 流程 + 注入 mock 的隔离流程）：主题切换圆形扩散、Hero 数字滚动中途值、扫描完成错峰入场、
  C: 系统盘容量条、风险堆叠条、历史汇总、目标文件数、分类级图标；零结果 → 深度扫描 CTA、扫描失败 → 重试、
  预览失败 → 重试预览、永久删除 ack、运行中 → 部分成功结果 → 撤销 → 恢复结果、清空回收站、历史汇总；
  1440 / 390 / 320 无横向溢出、控制台零错误（mock 不触碰真实文件）。
- 全量质量门：`pytest`（管理员环境 723 passed / 2 skipped / 0 failed，收集 725）、`ruff`、`mypy`、`--validate-rules`、`tools/audit_rules.py --check`。

---

## 9.1 界面预览

> 截图由无头 Edge 本地实际运行页面后采集（v0.12.0 Aurora Glass：系统盘容量条、风险分布堆叠条、分类级图标、历史汇总）。
> `web-home / web-recommended / web-mobile`
> 为真实扫描（仅展示分类标签与体积；不含真实文件路径）；`web-review / web-running / web-result / web-risky-ack /
> web-history / web-recycle-bin` 来自注入 mock 的隔离流程（假路径 + 模拟删除 / 撤销，不触碰真实文件）。
> 深色主题：`web-dark-home / web-dark-review / web-dark-result`。

| 首页（自动扫描完成，浅色） | 已应用推荐（浅色） |
| --- | --- |
| ![首页](screenshots/web-home.png) | ![应用推荐方案](screenshots/web-recommended.png) |

| 首页（深色） | 核对清理内容（深色） |
| --- | --- |
| ![深色首页](screenshots/web-dark-home.png) | ![深色核对](screenshots/web-dark-review.png) |

| 核对清理内容（浅色） | 清理进度（实时事件流） |
| --- | --- |
| ![预览确认](screenshots/web-review.png) | ![清理进度](screenshots/web-running.png) |

| 清理结果 · 部分完成（浅色） | 清理结果（深色） |
| --- | --- |
| ![清理结果](screenshots/web-result.png) | ![深色结果](screenshots/web-dark-result.png) |

| 危险操作二次确认（输入「确认清理」） | 清理历史抽屉（可撤销） |
| --- | --- |
| ![危险确认](screenshots/web-risky-ack.png) | ![清理历史](screenshots/web-history.png) |

| 清空回收站确认 | 窄屏 / 移动端 390×844 | 320px 首屏 |
| --- | --- | --- |
| ![清空回收站](screenshots/web-recycle-bin.png) | ![移动端](screenshots/web-mobile.png) | ![320px](screenshots/web-320.png) |

| 空结果 → 一键深度扫描 | 扫描失败 → 重试 | 预览失败 → 重试预览 |
| --- | --- | --- |
| ![空结果](screenshots/web-empty.png) | ![扫描失败](screenshots/web-scan-error.png) | ![预览失败](screenshots/web-preview-error.png) |

---

## 10. 已知边界与后续方向

| 边界 | 说明 |
| --- | --- |
| 无"取消正在执行的清理" | 清理不可中途撤回已处理的文件；UI 运行中禁用关闭按钮并拦截 `beforeunload`；终端 Ctrl+C 会等待进行中的清理/撤销完成（再按一次强制退出并警告）。扫描中可刷新页面（后台任务继续，但页面状态重置）。 |
| 单页面单会话 | 服务端只保留最近 6 次扫描快照；旧页面/旧标签页的扫描快照可能失效，需要重新扫描。 |
| 令牌与刷新 | 令牌存在 `sessionStorage`：刷新/同标签页导航保留；关闭浏览器后需重新从启动窗口地址进入；**同一浏览器的多个标签页**不共享（从已打开页面复制链接 `/` 不带令牌时要回终端重新复制带 `#token=` 的地址）。服务器重启后旧令牌失效。 |
| 清理目录（CLEAR）的撤销范围 | 历史只记录被清空目录的路径；撤销时 `restore_paths` 会恢复回收站中**该目录下**的条目。若之后其它会话/手动删除又把同目录的新文件放进回收站，也会一并被恢复。这是 engine/history 继承语义，CLI `--undo-last` 与 MCP `undo` 同样存在；按会话精确恢复需要对 CLEAR 子项逐条记录，列入后续。 |
| 同时清空回收站的会话 | 永不可撤销；结果 `undoable=false`、历史 `can_undo=false`、撤销接口 400 / `--undo-last` 与 MCP undo 明确拒绝。 |
| 仅压缩数据库（VACUUM） | 不删除数据、不产生可撤销目标；`mode="compact"`，无撤销入口。浏览器运行时 VACUUM 可能失败并计入 failed。 |
| 语言 | 网页界面中文；不接入 CLI 的 `--lang` / i18n（后者目前也只覆盖 `--health`）。 |
| 浏览器要求 | 近两年的 Edge / Chrome / Firefox / Safari：使用 `color-mix()`、`backdrop-filter`、`inert`、`100dvh`；过旧浏览器可能失去玻璃/模糊效果，但布局与安全流程不受影响。无外链字体与资源，离线可用。 |
| 仅本机 | 不提供远程访问 / 多用户 / 账号体系；如需远程请用 SSH 隧道或远程桌面。 |
| 健康体检 / 注册表扫描 | 未放入网页版（仍用 `--health` / `--registry-scan`）；后续可加"体检"页签。 |
| 管理员分类 | v0.10.1 起可用 `--web --admin`（自动 UAC 提权）或以管理员身份运行 `pc_cleaner_web.bat`；未提权时 `admin_blocked` 分类标记为需管理员并禁用。 |
| 回收站清空 | 复用 `engine.empty_recycle_bin`，清空前后测体积差；不显示方式二选一；不依赖扫描快照与 send2trash。 |
| 系统盘容量条 | `/api/state.disk` 是取样瞬间的只读 `shutil.disk_usage(%SystemDrive%)` 快照（通常 C:），不对分区/多盘/历史趋势建模；清理后由 `refreshBootLight()` 重新读取。统计失败时整行隐藏。 |
