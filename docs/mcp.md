# MCP 服务端（Model Context Protocol）

让 AI Agent（Claude Desktop / DSH / 自研 Agent）以**受控的两阶段流程**使用 PC-Cleaner。

```bash
python -m pc_cleaner --mcp                       # 只读：scan / health / history / registry_scan / preview_delete
python -m pc_cleaner --mcp --mcp-allow-delete    # 额外暴露 delete / undo
```

传输：**stdio**，逐行 JSON-RPC 2.0（`\n` 分隔）。stdout 只承载协议，
所有日志走 stderr；协议版本支持 `2024-11-05` / `2025-03-26` / `2025-06-18`
（回显客户端请求的版本）。

## 安全模型

| 机制 | 说明 |
|---|---|
| **默认只读** | 未加 `--mcp-allow-delete` 时，`tools/list` 里**没有** `delete` / `undo`，直接调用也会被拒绝 |
| **两阶段确认** | `preview_delete` 只返回清单 + `confirm_token`（默认 600 秒有效）；执行必须再调 `delete(confirm_token)` |
| **漂移检测（防 TOCTOU）** | `delete` 会重新扫描并按路径集合比对：目标**消失/缩小**容忍；**新增目标**或**已有目标体积增长合计**超过 max(1MB, 5% 清单总量) → `status="needs_repreview"`，**不执行**；永远只删预览过的路径（v0.9.28 收紧增长闸门） |
| **危险操作二次授权** | 清单含高风险分类 / 永久删除时，`delete` 必须带 `acknowledge_danger=true` |
| **token 一次性** | 用过即失效；token 与清单一一绑定（服务端保存），不能跨清单复用；`manifest_digest` 是预览清单指纹，供调用方记录核对 |
| **无删除的预览** | `preview_delete` 永远不会调用删除引擎（有单元测试断言） |
| **留痕可撤销** | v0.9.9：`delete` 写 `history.json` + `audit.log`，删掉的东西可用 `undo` 找回（此前 Agent 删除不留痕，撤销永远落空） |
| **遵守本机配置** | v0.9.10：`enabled_categories` 里被用户关掉的分类，`preview_delete` 直接报错、不返回清单；v0.9.29 起 `scan` 同样遵守（此前 scan 仍泄露被禁用分类的体积） |
| **如实上报恢复结果** | v0.9.10：`undo` 一条都没恢复 → `ok:false / status:"failed"`；部分恢复 → `status:"partial"`（此前无论结果都返回 `ok:true / status:"restored"`） |
| **注册表只读** | `registry_scan` 只报告不修改；MCP 层**不存在**任何注册表清理工具 |

## 工具

| 工具 | 参数 | 返回 |
|---|---|---|
| `scan` | `deep?: bool` | 各分类体积统计（只读） |
| `health` | — | 16 项只读体检（只读） |
| `history` | `limit?: int` | 最近会话（含 `session_id`） |
| `registry_scan` | — | 注册表垃圾候选（卸载残留 / MuiCache 孤儿 / 失效 App Paths），**只读** |
| `preview_delete` | `categories: string[]`（必填）、`mode?: "recycle"\|"permanent"`、`deep?`、`min_size_mb?`、`older_than_days?`、`ext?` | `confirm_token`、`expires_in_seconds`、`targets[]`、`total_bytes`、`dangerous[]` |
| `delete` | `confirm_token: string`（必填）、`acknowledge_danger?: bool` | `status`（`deleted` / `partial` / `needs_repreview`）、`history_recorded`、`already_gone`、`result{freed_bytes, recycled_bytes, skipped_in_use, vanished…}`；`needs_repreview` 时附 `new_targets[]` / `grown_targets[]` 及对应字节数 |
| `undo` | `session_id?`（优先精确匹配 `session_id`，回退按 `ts`）、`dry_run?` | `status`（`restored` / `partial` / `failed` / `dry_run`）、`restored[]`、`skipped[]`、`restored_count`、`requested_count` |

> v0.9.9：MCP `delete` 现在与交互式流程一样写 `history.json` + `audit.log`
> （此前不留痕，导致 Agent 删掉的文件无法 `--undo-last` 找回）。返回字段新增
> `history_recorded`。`registry_scan` 是**只读**能力，本工具**不提供**注册表清理工具。
>
> v0.9.10：`delete` / `preview_delete` 受配置 `enabled_categories` 约束；
> `undo` 不再"无论结果都报 restored"；`delete` 结果里 `vanished` /
> `already_gone` 表示"扫描后、删除前就已不存在"的目标数（不计入 `deleted`）。
>
> v0.9.28：漂移检测新增**体积增长闸门**（预览后暴涨的目标不再被删）；
> 历史会话只记录实际删除/回收成功的目标（与交互式流程同口径），`undo`
> 不再对从未删除的文件报"回收站无记录"。
>
> v0.9.29：`scan` 遵守 `enabled_categories`；预览清单上限 64（超限淘汰最旧，
> 被挤掉的 token 失效需重新预览）；`jsonrpc` 字段存在但非 `"2.0"` 的请求被拒绝。

所有工具返回 `content[0].text`（JSON 字符串）**与** `structuredContent`（对象），
便于不同客户端解析。

## 一次典型交互

```jsonc
// → initialize / notifications/initialized（略）

// → tools/call preview_delete
{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"preview_delete",
 "arguments":{"categories":["system_temp","gpu_caches"],"mode":"recycle"}}}

// ← structuredContent
{"ok":true,"status":"preview","confirm_token":"3f9c…","expires_in_seconds":600,
 "target_count":33,"total_bytes":26779648,"total_size":"25.54 MB",
 "dangerous":[],"needs_acknowledge_danger":false,
 "targets":[{"path":"…","action":"clear","size_bytes":…,"skip_if_in_use":true}]}

// → tools/call delete
{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"delete",
 "arguments":{"confirm_token":"3f9c…"}}}

// ← structuredContent
{"ok":true,"status":"deleted","mode":"recycle",
 "result":{"deleted":33,"failed":0,"skipped_in_use":1,"freed_bytes":0,
           "recycled_bytes":26779648}}
```

## 客户端配置示例（Claude Desktop / 通用 stdio MCP）

```json
{
  "mcpServers": {
    "pc-cleaner": {
      "command": "python",
      "args": ["-m", "pc_cleaner", "--mcp", "--mcp-allow-delete"],
      "cwd": "D:\\path\\to\\PC-Cleaner-main"
    }
  }
}
```

> 建议先用只读模式（去掉 `--mcp-allow-delete`）观察 Agent 行为，再按需放开写能力。
