"""PC Cleaner 本地网页版服务器（v0.12.1）。

零第三方依赖（仅标准库），**只监听回环地址 127.0.0.1**。启动方式::

    python -m pc_cleaner --web            # 启动并自动打开默认浏览器
    python -m pc_cleaner --web --no-browser
    python -m pc_cleaner --web --web-port 9000

设计要点
--------
- **一次启动一个访问令牌（仅请求头，不用 Cookie）**：URL 携带 ``?token=...``，
  服务端校验后 303 到 ``/#token=...``；同源 JS 读取 fragment、存入
  ``sessionStorage`` 并 ``replaceState`` 清掉地址栏 fragment，之后所有
  ``/api/*`` 请求都带 ``X-PC-Token`` 请求头。**不下发 Cookie**——Cookie 不按
  端口隔离，会被同机 127.0.0.1 的其它 Web 服务收到；静态外壳（HTML/CSS/JS）
  不含数据，公开可取。
- **防跨站**：所有 POST 必须带 ``X-PC-CSRF: 1`` 自定义头；``Host`` 必须是
  ``127.0.0.1:<port>`` / ``localhost:<port>``（防 DNS rebinding）；带 ``Origin``
  的请求必须同源。
- **两阶段清理**：``POST /api/preview`` 依据最近一次扫描快照校验选择、计算
  危险原因并签发一次性 ``preview_id``（300 秒有效）；``POST /api/clean``
  校验令牌与（必要时的）确认文本后才执行。危险操作（高风险分类 / 永久删除 /
  清空回收站）必须显式提交 ``acknowledge="确认清理"``。
- **与 CLI / MCP 共用同一套引擎与安全闸门**：``scan_all``、``delete_targets``、
  ``service.dangerous_reasons``、``history.make_deletion_audit_callback`` 等；
  网页版不另起删除逻辑，不扩大删除范围。
- **任务化**：扫描 / 清理 / 撤销都在后台线程执行，前端轮询 ``/api/jobs/<id>``
  获取进度、事件流与结果；清理写 ``history.json`` 与 ``audit.log``。
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import sys
import threading
import time
import traceback
import webbrowser
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from .. import __version__
from ..models import CategoryResult, Target, TargetAction, format_size
from ..rules import GROUP_LABELS, category_group
from ..service import dangerous_reasons

# ===========================================================================
# 常量
# ===========================================================================
HOST = "127.0.0.1"
DEFAULT_PORT = 8765
CSRF_HEADER = "X-PC-CSRF"
TOKEN_HEADER = "X-PC-Token"
PREVIEW_TTL_SECONDS = 300
ACKNOWLEDGE_TEXT = "确认清理"
MAX_BODY_BYTES = 2 * 1024 * 1024
MAX_JOBS = 40
MAX_SCANS = 6
MAX_PREVIEWS = 64
MAX_CLEAN_REQUESTS = 256
MAX_EVENTS = 60
MAX_PREVIEW_ITEMS = 300
BIN_SIZE_TTL_SECONDS = 8.0

STATIC_DIR = Path(__file__).resolve().parent / "static"
_SAFE_STATIC_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
_JOB_PATH = re.compile(r"^/api/jobs/([A-Za-z0-9_-]+)$")

_CONTENT_TYPES = {
    "html": "text/html; charset=utf-8",
    "css": "text/css; charset=utf-8",
    "js": "text/javascript; charset=utf-8",
    "svg": "image/svg+xml",
    "png": "image/png",
    "ico": "image/x-icon",
    "json": "application/json; charset=utf-8",
}

_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self'; "
        "script-src 'self'; connect-src 'self'; base-uri 'none'; "
        "form-action 'none'; frame-ancestors 'none'"
    ),
}

_DENIED_HTML = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PC Cleaner · 需要访问令牌</title>
<style>body{font-family:"Segoe UI","Microsoft YaHei",sans-serif;background:#f4f7f4;color:#17201d;
display:grid;place-items:center;min-height:100vh;margin:0}main{max-width:520px;padding:40px;
background:#fff;border:1px solid #e3e8e3;border-radius:18px;box-shadow:0 18px 50px -30px rgba(16,32,24,.35)}
h1{font-size:22px;margin:0 0 12px}p{line-height:1.7;color:#5b6a63;margin:0 0 10px}
code{background:#eef4f0;padding:2px 6px;border-radius:6px}</style></head><body><main>
<h1>需要访问令牌</h1><p>PC Cleaner 网页版只接受启动时终端里显示的地址。</p>
<p>请回到启动窗口，复制形如 <code>http://127.0.0.1:8765/?token=...</code> 的完整链接打开；
或重新运行 <code>python -m pc_cleaner --web</code>。</p></main></body></html>"""


class ApiError(Exception):
    """API 层的可预期错误（携带 HTTP 状态码）。"""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = int(status)
        self.message = str(message)


# ===========================================================================
# 内存状态：任务 / 扫描快照 / 待执行预览
# ===========================================================================
@dataclass
class Job:
    """一个后台任务（扫描 / 清理 / 撤销）。"""

    id: str
    kind: str
    created: float = field(default_factory=time.time)
    status: str = "running"  # running | done | error
    finished: float | None = None
    error: str | None = None
    progress: dict[str, Any] = field(default_factory=dict)
    events: list[dict[str, Any]] = field(default_factory=list)
    result: dict[str, Any] | None = None
    partial: list[dict[str, Any]] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)

    def event(self, text: str, kind: str = "info") -> None:
        """追加一条事件（仅保留最近 MAX_EVENTS 条）。调用方须持有 state.lock。"""
        self.events.append({"t": time.time(), "text": text, "kind": kind})
        if len(self.events) > MAX_EVENTS:
            del self.events[:-MAX_EVENTS]

    def snapshot(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "status": self.status,
            "created": self.created,
            "finished": self.finished,
            "error": self.error,
            "progress": dict(self.progress),
            "events": list(self.events[-40:]),
            "result": self.result,
            "partial": list(self.partial),
            "stats": dict(self.stats),
        }


@dataclass
class ScanSnapshot:
    """最近一次扫描结果的权威快照（preview 只接受快照内的目标）。"""

    id: str
    deep: bool
    created: float
    categories: list[CategoryResult]
    payload: dict[str, Any]


@dataclass
class PendingPreview:
    """已校验、待确认执行的清理清单（一次性、带 TTL）。"""

    id: str
    created: float
    expires: float
    mode: str
    recycle_bin: bool
    categories: list[str]
    targets: list[Target]
    dangerous: list[str]
    total_bytes: int
    needs_acknowledge: bool


class WebState:
    """网页版服务进程内的全部可变状态（线程安全）。"""

    def __init__(self, *, deep_default: bool = False) -> None:
        self.token = secrets.token_urlsafe(24)
        self.lock = threading.RLock()
        self.jobs: dict[str, Job] = {}
        self.job_order: list[str] = []
        self.scans: dict[str, ScanSnapshot] = {}
        self.previews: dict[str, PendingPreview] = {}
        # preview_id -> job_id：让 /api/clean 幂等。网络抖动后客户端用同一
        # preview_id 重试时返回已启动的任务，而不是报「已使用」或重复执行。
        self.clean_requests: dict[str, str] = {}
        # 正在恢复中的 session_id（防止两个标签页同时撤销同一会话）
        self.undoing: set[str] = set()
        self.deep_default = bool(deep_default)
        self.port = 0
        self._bin_cache: tuple[float, int] | None = None

    def remember_clean_request(self, preview_id: str, job_id: str) -> None:
        """记录 preview_id → job_id（调用方须持有 lock）。"""
        while len(self.clean_requests) >= MAX_CLEAN_REQUESTS:
            oldest = next(iter(self.clean_requests))
            self.clean_requests.pop(oldest, None)
        self.clean_requests[preview_id] = job_id

    # -- 任务 ---------------------------------------------------------------
    def new_job(self, kind: str) -> Job:
        """创建任务并登记（调用方须持有 lock）。超限时淘汰最旧的**非运行中**任务。

        v0.10.1：此前无条件淘汰最旧任务：任务满 40 个时可能把仍在运行的清理
        任务挤掉——清理线程继续跑，前端轮询 404，结果与历史关联丢失。
        """
        while len(self.jobs) >= MAX_JOBS:
            victim = next(
                (jid for jid in self.job_order if self.jobs[jid].status != "running"),
                None,
            )
            if victim is None:
                break  # 全部在运行：允许暂时超过上限，绝不丢弃进行中的任务
            self.job_order.remove(victim)
            self.jobs.pop(victim, None)
        job = Job(id="j" + secrets.token_hex(6), kind=kind)
        self.jobs[job.id] = job
        self.job_order.append(job.id)
        return job

    def has_running_tasks(self) -> bool:
        """是否仍有正在执行的清理/撤销任务（退出前需等待，避免半途丢历史）。"""
        with self.lock:
            return any(
                job.kind in ("clean", "undo") and job.status == "running"
                for job in self.jobs.values()
            )

    # -- 扫描快照 -----------------------------------------------------------
    def add_scan(self, results: list[CategoryResult], *, deep: bool, duration: float) -> ScanSnapshot:
        while len(self.scans) >= MAX_SCANS:
            oldest_id = next(iter(self.scans))
            self.scans.pop(oldest_id, None)
        scan_id = secrets.token_hex(8)
        payload = _serialize_scan(results, deep=deep, scan_id=scan_id, duration=duration)
        snap = ScanSnapshot(
            id=scan_id,
            deep=deep,
            created=time.time(),
            categories=results,
            payload=payload,
        )
        self.scans[scan_id] = snap
        return snap

    def prune_previews(self) -> None:
        now = time.time()
        for key in [k for k, v in self.previews.items() if v.expires < now]:
            self.previews.pop(key, None)


# ===========================================================================
# 序列化
# ===========================================================================
def _serialize_target(target: Target, category_risk: str) -> dict[str, Any]:
    return {
        "path": str(target.path),
        "name": target.path.name,
        "kind": target.kind.value,
        "action": target.action.value,
        "action_label": target.action_label,
        "label": target.label,
        "size_bytes": int(target.size),
        "size": format_size(target.size),
        "file_count": int(target.file_count),
        "risk": target.risk or category_risk,
        "skip_if_in_use": bool(target.skip_if_in_use),
    }


def _serialize_category(result: CategoryResult, recommended_keys: set[str]) -> dict[str, Any]:
    group = result.group or category_group(result.key)
    return {
        "key": result.key,
        "label": result.label,
        "note": result.note,
        "risk": result.risk,
        "group": group,
        "group_label": GROUP_LABELS.get(group, group),
        "requires_admin": bool(result.requires_admin),
        "admin_blocked": bool(result.admin_blocked),
        "all_excluded": bool(result.all_excluded),
        "scanned": bool(result.scanned),
        "target_count": len(result.targets),
        "file_count": int(result.total_count),
        "size_bytes": int(result.liberatable),
        "size": format_size(result.liberatable),
        "recommended": result.key in recommended_keys,
        "targets": [_serialize_target(t, result.risk) for t in result.targets],
    }


def _serialize_scan(
    results: list[CategoryResult], *, deep: bool, scan_id: str, duration: float
) -> dict[str, Any]:
    from ..menu import recommended_categories

    try:
        rec = {r.key for r in recommended_categories(results)}
    except Exception:  # noqa: BLE001 推荐计算失败不应让扫描失败
        rec = set()
    categories = [_serialize_category(r, rec) for r in results]
    return {
        "scan_id": scan_id,
        "deep": bool(deep),
        "created": time.time(),
        "duration": round(float(duration), 2),
        "categories": categories,
        "totals": {
            "size_bytes": int(sum(c["size_bytes"] for c in categories)),
            "target_count": int(sum(c["target_count"] for c in categories)),
            "categories_with_content": int(sum(1 for c in categories if c["target_count"])),
            "recommended_categories": int(sum(1 for c in categories if c["recommended"])),
            "recommended_size_bytes": int(
                sum(c["size_bytes"] for c in categories if c["recommended"])
            ),
        },
    }


def _recycle_bin_size_cached(state: WebState) -> int:
    """读取回收站占用（带短 TTL 缓存，避免每次轮询都遍历磁盘）。"""
    with state.lock:
        now = time.time()
        if state._bin_cache is not None and (now - state._bin_cache[0]) < BIN_SIZE_TTL_SECONDS:
            return state._bin_cache[1]
    try:
        from ..scanner import recycle_bin_size

        size = int(recycle_bin_size())
    except Exception:  # noqa: BLE001 统计失败按 0 处理，不阻断页面
        size = 0
    with state.lock:
        state._bin_cache = (time.time(), size)
    return size


# ===========================================================================
# 后台任务实现
# ===========================================================================
def _spawn(target: Any, state: WebState, job: Job, *args: Any) -> None:
    thread = threading.Thread(
        target=target,
        args=(state, job, *args),
        name=f"pc-cleaner-web-{job.kind}-{job.id}",
        daemon=True,
    )
    thread.start()


def _finish_error(state: WebState, job: Job, message: str) -> None:
    with state.lock:
        job.status = "error"
        job.error = message
        job.finished = time.time()
        job.event(message, "error")


def _run_scan_job(state: WebState, job: Job, deep: bool) -> None:
    try:
        from ..config import load_config, resolve_workers
        from ..rules import get_enabled_category_specs
        from ..scanner import scan_all

        cfg = load_config()
        specs = get_enabled_category_specs(cfg, deep=deep)
        total = len(specs)
        scan_depth = int(cfg.get("scan_depth", 20) or 20)
        if deep:
            # v0.10.1：与 CLI `--deep` 同一语义（遍历深度至少 50）——此前只切换了
            # deep_only 规则，find_dirs 的遍历深度仍停在配置的 20 层。
            scan_depth = max(scan_depth, 50)
        workers = resolve_workers(cfg)
        started = time.time()

        with state.lock:
            job.progress = {"current": 0, "total": total, "label": "准备扫描…"}

        def on_progress(label: str, current: int, t: int) -> None:
            with state.lock:
                job.progress = {"current": int(current), "total": int(t), "label": str(label)}

        def on_category_done(result: CategoryResult) -> None:
            with state.lock:
                job.partial.append(
                    {
                        "key": result.key,
                        "label": result.label,
                        "risk": result.risk,
                        "group": result.group or category_group(result.key),
                        "size_bytes": int(result.liberatable),
                        "size": format_size(result.liberatable),
                        "target_count": len(result.targets),
                        "admin_blocked": bool(result.admin_blocked),
                    }
                )
                job.stats = {
                    "categories_done": len(job.partial),
                    "categories_total": total,
                    "targets": int(sum(p["target_count"] for p in job.partial)),
                    "size_bytes": int(sum(p["size_bytes"] for p in job.partial)),
                }

        results = scan_all(
            specs,
            scan_depth=scan_depth,
            on_progress=on_progress,
            workers=workers,
            on_category_done=on_category_done,
        )
        duration = time.time() - started
        with state.lock:
            snap = state.add_scan(results, deep=deep, duration=duration)
            job.result = snap.payload
            job.progress = {"current": total, "total": total, "label": "扫描完成"}
            job.status = "done"
            job.finished = time.time()
    except Exception as exc:  # noqa: BLE001 任务线程兜底
        traceback.print_exc(file=sys.stderr)
        _finish_error(state, job, f"扫描失败：{exc}")


_EVENT_KIND = {
    "recycle": "ok",
    "permanent": "ok",
    "compact": "ok",
    "partial": "ok",
    "partial_recycle": "ok",
    "partial_permanent": "ok",
    "partial_mixed": "ok",
    "failed": "error",
    "recycle_unavailable": "error",
    "skipped_in_use": "skip",
    "skipped": "skip",
    "vanished": "skip",
}


def _run_clean_job(state: WebState, job: Job, preview: PendingPreview) -> None:
    try:
        from ..config import load_config
        from ..engine import CleanMode, delete_targets, empty_recycle_bin
        from ..history import (
            append_session,
            load_history,
            make_deletion_audit_callback,
            make_session,
            record_recycle_bin_audit,
        )

        cfg = load_config()
        mode = CleanMode.RECYCLE if preview.mode == "recycle" else CleanMode.PERMANENT
        enable_history = bool(cfg.get("enable_history", True))
        targets = list(preview.targets)
        total = len(targets) + (1 if preview.recycle_bin else 0)
        with state.lock:
            job.progress = {"current": 0, "total": total, "label": "准备清理…"}
            job.stats = {"counts": {}}
        compacted = {"n": 0}

        def on_event(path: Any, size: int, mode_name: str, freed: int) -> None:
            job.event(f"{mode_name} · {path}", _EVENT_KIND.get(mode_name, "info"))
            counts = job.stats.setdefault("counts", {})
            if isinstance(counts, dict):
                counts[mode_name] = int(counts.get(mode_name, 0)) + 1
            if mode_name == "compact":
                compacted["n"] += 1

        def on_audit_event(path: Any, size: int, mode_name: str, freed: int = 0) -> None:
            with state.lock:
                on_event(path, size, mode_name, freed)

        audit_callback, processed = make_deletion_audit_callback(
            targets, enable_history=enable_history, on_event=on_audit_event
        )

        def on_progress(i: int, t: int, msg: str) -> None:
            with state.lock:
                job.progress = {"current": int(i), "total": int(t), "label": str(msg)}

        # v0.10.1 安全修复：网页版**永不**把"移入回收站"静默回退成永久删除。
        # 此前这里透传 config 的 recycle_error_fallback：若用户配置为 true，
        # 预览显示"可恢复"、needs_acknowledge=false，但 send2trash 失败时
        # 会永久删除且无需确认。网页版一律关闭回退：失败即保留原文件并计入 failed。
        res = delete_targets(
            targets,
            mode,
            on_progress=on_progress,
            recycle_fallback=False,
            audit=audit_callback,
        )

        freed_total = int(res["freed"])
        failed_total = int(res["failed"])
        bin_res: dict[str, Any] | None = None
        if preview.recycle_bin:
            with state.lock:
                job.progress = {"current": total, "total": total, "label": "正在清空回收站…"}
            bin_res = empty_recycle_bin()
            record_recycle_bin_audit(bin_res, enabled=enable_history)
            if bin_res.get("failed"):
                failed_total += 1
            freed_total += int(bin_res.get("freed", 0))

        # v0.10.1：database_compact 的目标是 VACUUM 压缩，并不删除数据；engine 的
        # audit 以 "compact" 上报，processed（可撤销清单）为空。若整批**请求**只有压缩
        # 目标，会话/结果的 mode 不能记成 recycle/permanent——否则界面说"已移入回收站
        # 0 B，可在历史中撤销"，历史也标成回收站。
        # 判据必须看"请求的 targets 动作组成"，不能看成功数：混合批次里压缩成功、
        # 普通删除失败时 deleted == compacted，按成功数会误判为仅压缩；全部压缩失败时
        # compacted == 0，又会误落到回收站口径。
        compact_count = int(compacted["n"])
        compact_only = (
            bool(targets)
            and not preview.recycle_bin
            and all(t.action is TargetAction.COMPACT for t in targets)
        )
        result_mode = "compact" if compact_only else preview.mode

        session_id: str | None = None
        if enable_history and (targets or preview.recycle_bin):
            try:
                session = make_session(
                    mode=result_mode,
                    deleted=int(res["deleted"]),
                    failed=failed_total,
                    freed=freed_total,
                    recycled=int(res.get("recycled", 0)),
                    skipped=int(res.get("skipped", 0)),
                    skipped_in_use=int(res.get("skipped_in_use", 0)),
                    vanished=int(res.get("vanished", 0)),
                    categories=list(preview.categories),
                    targets=processed,
                    note="web",
                )
                append_session(session)
                # v0.10.1：append_session 的持久化是"尽力而为"（写入失败被吞掉），
                # 必须读回确认会话真的落盘了，才能向用户宣称 history_recorded /
                # undoable——否则界面说可撤销、/api/undo 却找不到会话。
                sid = str(session["session_id"])
                if any(str(s.get("session_id", "")) == sid for s in load_history()):
                    session_id = sid
                else:
                    with state.lock:
                        job.event("历史落盘未确认：本次清理可能无法撤销", "error")
            except Exception as exc:  # noqa: BLE001 历史落盘失败不污染删除结果
                with state.lock:
                    job.event(f"历史落盘失败: {exc!r}", "error")

        result: dict[str, Any] = {
            "session_id": session_id,
            "mode": result_mode,
            "requested_mode": preview.mode,
            "compacted": compact_count,
            "compact_only": compact_only,
            "bin_only": bool(preview.recycle_bin and not targets),
            "categories": list(preview.categories),
            "deleted": int(res["deleted"]),
            "failed": failed_total,
            "skipped": int(res.get("skipped", 0)),
            "skipped_in_use": int(res.get("skipped_in_use", 0)),
            "vanished": int(res.get("vanished", 0)),
            "freed_bytes": freed_total,
            "recycled_bytes": int(res.get("recycled", 0)),
            "freed": format_size(freed_total),
            "recycled": format_size(int(res.get("recycled", 0))),
            "processed_count": len(processed),
            "history_recorded": session_id is not None,
            # v0.10.1：关掉历史（enable_history=false）时没有 session_id，不能撤销；
            # 同时清空回收站会把刚移入的 target 一并销毁，同样不可撤销。
            "undoable": bool(
                preview.mode == "recycle" and processed and session_id and not preview.recycle_bin
            ),
            "recycle_bin": bin_res,
        }
        with state.lock:
            state._bin_cache = None  # 清理/清空回收站后让占用缓存失效
            job.result = result
            job.progress = {"current": total, "total": total, "label": "清理完成"}
            job.status = "done"
            job.finished = time.time()
    except Exception as exc:  # noqa: BLE001 任务线程兜底
        traceback.print_exc(file=sys.stderr)
        _finish_error(state, job, f"清理失败：{exc}")


def _run_undo_job(state: WebState, job: Job, session_id: str) -> None:
    try:
        from ..engine import restore_paths
        from ..history import load_history, update_session

        sessions = load_history()
        session = next(
            (s for s in sessions if str(s.get("session_id", "")) == session_id), None
        )
        if session is None:
            _finish_error(state, job, "找不到该历史会话")
            return
        targets = [
            str(t.get("path"))
            for t in (session.get("targets") or [])
            if isinstance(t, dict) and t.get("path")
        ]
        with state.lock:
            job.progress = {"current": 0, "total": 1, "label": "正在从回收站恢复…"}
        res = restore_paths(targets)
        restored = list(res.get("restored") or [])
        skipped = list(res.get("skipped") or [])
        result = {
            "session_id": session_id,
            "restored": restored,
            "skipped": skipped,
            "restored_count": len(restored),
            "skipped_count": len(skipped),
            "ok": bool(restored) and not skipped,
        }
        if restored:
            # v0.10.1：标记该会话已撤销（历史里隐藏“撤销此清理”，再次请求被拒绝）
            try:
                update_session(
                    session_id,
                    undone_at=time.strftime("%Y-%m-%d %H:%M:%S"),
                    undone_count=len(restored),
                )
            except Exception as exc:  # noqa: BLE001 标记失败不影响已完成的恢复
                traceback.print_exc(file=sys.stderr)
                with state.lock:
                    job.event(f"撤销状态写入失败: {exc!r}", "error")
        with state.lock:
            state._bin_cache = None  # 恢复后回收站占用变化，刷新缓存
            job.result = result
            job.progress = {"current": 1, "total": 1, "label": "恢复完成"}
            job.status = "done"
            job.finished = time.time()
    except Exception as exc:  # noqa: BLE001 任务线程兜底
        traceback.print_exc(file=sys.stderr)
        _finish_error(state, job, f"恢复失败：{exc}")
    finally:
        with state.lock:
            state.undoing.discard(session_id)


# ===========================================================================
# API 处理
# ===========================================================================
def _humanize_danger_reasons(reasons: list[str], labels: dict[str, str]) -> list[str]:
    """把 dangerous_reasons 中的分类 key 替换为中文分类名（仅用于网页展示）。"""
    out: list[str] = []
    prefix = "高风险分类: "
    for reason in reasons:
        if reason.startswith(prefix):
            keys = [k.strip() for k in reason[len(prefix):].split(",") if k.strip()]
            names = [labels.get(k, k) for k in keys]
            reason = "高风险分类：" + "、".join(names)
        out.append(reason)
    return out


def _disk_usage_snapshot() -> dict[str, Any] | None:
    """系统盘容量快照（只读）。统计失败返回 None，不阻断页面。"""
    try:
        # “系统盘”= Windows 的 %SystemDrive%（通常是 C:），而不是当前工作目录所在盘。
        if os.name == "nt":
            root = os.environ.get("SystemDrive", "C:").rstrip("\\/") + os.sep
        else:
            root = os.sep
        usage = shutil.disk_usage(root)
    except Exception:  # noqa: BLE001
        return None
    total = int(usage.total)
    used = int(usage.used)
    free = int(usage.free)
    return {
        "drive": os.path.splitdrive(root)[0] if os.name == "nt" else "",
        "total_bytes": total,
        "used_bytes": used,
        "free_bytes": free,
        "total": format_size(total),
        "used": format_size(used),
        "free": format_size(free),
        "percent_used": round(used / total * 100, 1) if total else 0.0,
    }


def _build_state(state: WebState) -> dict[str, Any]:
    from ..config import load_config, resolve_workers
    from ..engine import recycle_available
    from ..scanner import is_admin
    from ..ui import is_elevated

    try:
        cfg = load_config()
    except Exception:  # noqa: BLE001 配置异常不应阻断页面启动
        cfg = {}
    recycle_ok = bool(recycle_available())
    default_mode = (
        "recycle"
        if recycle_ok and bool(cfg.get("recycle_by_default", True))
        else "permanent"
    )
    bin_size = _recycle_bin_size_cached(state)
    try:
        elevated = bool(is_elevated())
    except Exception:  # noqa: BLE001
        elevated = False
    return {
        "ok": True,
        "app": "PC Cleaner",
        "version": __version__,
        "platform": sys.platform,
        "admin": bool(is_admin()),
        "elevated": elevated,
        "recycle_available": recycle_ok,
        "default_mode": default_mode,
        "deep_default": bool(state.deep_default),
        "show_risky_default": bool(cfg.get("show_risky", False)),
        "scan_depth": int(cfg.get("scan_depth", 20) or 20),
        "scan_workers": int(resolve_workers(cfg)),
        "group_labels": dict(GROUP_LABELS),
        "group_order": list(GROUP_LABELS.keys()),
        "recycle_bin": {"size_bytes": int(bin_size), "size": format_size(bin_size)},
        "disk": _disk_usage_snapshot(),
        "preview_ttl_seconds": PREVIEW_TTL_SECONDS,
        "acknowledge_text": ACKNOWLEDGE_TEXT,
    }


def _session_summary(session: dict[str, Any]) -> dict[str, Any]:
    targets = session.get("targets") or []
    mode = str(session.get("mode") or "")
    return {
        "session_id": str(session.get("session_id") or ""),
        "ts": str(session.get("ts") or ""),
        "mode": mode,
        "note": str(session.get("note") or ""),
        "deleted": int(session.get("deleted") or 0),
        "failed": int(session.get("failed") or 0),
        "skipped": int(session.get("skipped") or 0),
        "skipped_in_use": int(session.get("skipped_in_use") or 0),
        "vanished": int(session.get("vanished") or 0),
        "freed_bytes": int(session.get("freed") or 0),
        "recycled_bytes": int(session.get("recycled") or 0),
        "freed": format_size(int(session.get("freed") or 0)),
        "recycled": format_size(int(session.get("recycled") or 0)),
        "categories": [str(c) for c in (session.get("categories") or [])],
        "target_count": len(targets),
        # v0.10.1：同一会话里如果清空了回收站，刚移入的目标已被销毁、无法撤销；
        # 已经撤销过的会话也不再提供撤销入口。
        "can_undo": bool(
            mode == "recycle"
            and targets
            and "recycle_bin" not in (session.get("categories") or [])
            and not session.get("undone_at")
        ),
        "undone": bool(session.get("undone_at")),
        "undone_at": str(session.get("undone_at") or ""),
        "interrupted": bool(session.get("interrupted", False)),
    }


def _handle_history(state: WebState) -> dict[str, Any]:
    from ..history import load_history

    sessions = load_history()
    rows = [_session_summary(s) for s in reversed(sessions[-60:])]
    return {"ok": True, "sessions": rows, "total": len(sessions)}


def _handle_preview(state: WebState, body: dict[str, Any]) -> dict[str, Any]:
    from ..engine import recycle_available

    selection = body.get("selection")
    if selection is None:
        selection = []
    if not isinstance(selection, list):
        raise ApiError(400, "selection 必须是数组")
    raw_recycle_bin = body.get("recycle_bin", False)
    if not isinstance(raw_recycle_bin, bool):
        raise ApiError(400, "recycle_bin 必须是布尔值")
    recycle_bin = raw_recycle_bin

    scan_id = str(body.get("scan_id") or "")
    with state.lock:
        snap = state.scans.get(scan_id) if scan_id else None
    # v0.10.1：仅清空回收站（没有选择任何扫描目标）与扫描快照无关——首次扫描
    # 进行中、扫描失败后，甚至不扫描也能清空；此前要求先有 scan_id。
    bin_only_request = recycle_bin and not selection
    if snap is None and not bin_only_request:
        raise ApiError(400, "扫描结果已失效，请重新扫描")

    by_key = {r.key: r for r in snap.categories} if snap is not None else {}
    chosen: dict[str, list[Target]] = {}
    seen_paths: set[str] = set()
    # v0.10.1：记录每个路径的归属分类与动作。扫描器刻意保留 COMPACT 独立去重，
    # 同一文件可能同时出现在 database_compact（压缩）与 browser_*（删除）里；
    # 若用户同时选中两类，旧逻辑按 selection 顺序静默保留先到者——危险确认都可能
    # 因此漏掉。现在明确拒绝这种自相矛盾的组合。
    path_owner: dict[str, tuple[str, str]] = {}
    for entry in selection:
        if not isinstance(entry, dict):
            raise ApiError(400, "selection 的元素必须是对象")
        key = str(entry.get("category") or entry.get("key") or "")
        cat = by_key.get(key)
        if cat is None:
            raise ApiError(400, f"未知分类: {key}")
        if cat.admin_blocked:
            raise ApiError(400, f"分类「{cat.label}」需要管理员权限，当前不可清理")
        paths = entry.get("paths")
        if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
            raise ApiError(400, "paths 必须是字符串数组")
        wanted = set(paths)
        if not wanted:
            continue
        valid = {str(t.path): t for t in cat.targets}
        bad = sorted(p for p in wanted if p not in valid)
        if bad:
            raise ApiError(
                400, f"分类「{cat.label}」中包含不在本次扫描结果里的目标，请重新扫描"
            )
        bucket = chosen.setdefault(key, [])
        for p in sorted(wanted):
            target = valid[p]
            if p in seen_paths:
                prev_key, prev_action = path_owner[p]
                if prev_key != key or prev_action != target.action.value:
                    raise ApiError(
                        400,
                        "同一路径被不同分类以不同动作同时选中（例如同时选了"
                        "「数据库压缩」和「浏览器数据删除」），请只保留其中一个分类后重试",
                    )
                continue
            seen_paths.add(p)
            path_owner[p] = (key, target.action.value)
            bucket.append(target)

    raw_mode = body.get("mode", "recycle")
    if raw_mode is None:
        raw_mode = "recycle"
    if not isinstance(raw_mode, str):
        raise ApiError(400, "mode 只能是 recycle 或 permanent")
    mode = raw_mode.strip().lower()
    if mode not in ("recycle", "permanent"):
        raise ApiError(400, "mode 只能是 recycle 或 permanent")
    # v0.10.1：回收站可用性只在真的要“把文件移入回收站”时才是必要条件。
    # 仅清空回收站（chosen 为空）不依赖 send2trash，此前无条件校验会让它 400。
    if mode == "recycle" and chosen and not recycle_available():
        raise ApiError(400, "当前环境回收站不可用（send2trash 缺失），请改用永久删除模式")
    if not chosen and not recycle_bin:
        raise ApiError(400, "请先选择要清理的分类或目标")

    targets: list[Target] = []
    cats_meta: list[dict[str, Any]] = []
    danger_input: list[CategoryResult] = []
    for key, ts in chosen.items():
        if not ts:
            continue
        cat = by_key[key]
        targets.extend(ts)
        cats_meta.append(
            {
                "key": cat.key,
                "label": cat.label,
                "risk": cat.risk,
                "target_count": len(ts),
                "size_bytes": int(sum(int(t.size) for t in ts)),
                "size": format_size(sum(int(t.size) for t in ts)),
            }
        )
        danger_input.append(
            CategoryResult(key=cat.key, label=cat.label, risk=cat.risk, scanned=True)
        )
    keys = [c["key"] for c in cats_meta] + (["recycle_bin"] if recycle_bin else [])
    reasons = dangerous_reasons(danger_input, mode, keys)
    # v0.10.0：把「高风险分类: downloads」里的 key 换成人能看懂的分类名
    reasons = _humanize_danger_reasons(reasons, {c["key"]: c["label"] for c in cats_meta})
    total_bytes = int(sum(int(t.size) for t in targets))
    bin_size = _recycle_bin_size_cached(state) if recycle_bin else 0

    rows: list[dict[str, Any]] = []
    for key, ts in chosen.items():
        cat = by_key[key]
        for t in ts:
            rows.append(
                {
                    "category": key,
                    "category_label": cat.label,
                    "path": str(t.path),
                    "label": t.label or t.path.name,
                    "action": t.action.value,
                    "action_label": t.action_label,
                    "size_bytes": int(t.size),
                    "size": format_size(t.size),
                    "risk": t.risk or cat.risk,
                }
            )
    rows.sort(key=lambda r: int(r["size_bytes"]), reverse=True)

    now = time.time()
    preview_id = "p" + secrets.token_hex(12)
    preview = PendingPreview(
        id=preview_id,
        created=now,
        expires=now + PREVIEW_TTL_SECONDS,
        mode=mode,
        recycle_bin=recycle_bin,
        categories=keys,
        targets=targets,
        dangerous=list(reasons),
        total_bytes=total_bytes,
        needs_acknowledge=bool(reasons),
    )
    with state.lock:
        state.prune_previews()
        # v0.10.1：未执行预览也有上限（防止反复 preview 让内存无限增长）
        while len(state.previews) >= MAX_PREVIEWS:
            oldest = min(state.previews.values(), key=lambda p: p.created)
            state.previews.pop(oldest.id, None)
        state.previews[preview_id] = preview

    return {
        "ok": True,
        "preview_id": preview_id,
        "expires_in_seconds": PREVIEW_TTL_SECONDS,
        "mode": mode,
        "categories": cats_meta,
        "target_count": len(targets),
        "total_bytes": total_bytes,
        "total_size": format_size(total_bytes),
        "recycle_bin": recycle_bin,
        "recycle_bin_size_bytes": int(bin_size),
        "recycle_bin_size": format_size(bin_size),
        "dangerous": list(reasons),
        "needs_acknowledge": bool(reasons),
        "acknowledge_text": ACKNOWLEDGE_TEXT if reasons else None,
        "items": rows[:MAX_PREVIEW_ITEMS],
        "items_truncated": len(rows) > MAX_PREVIEW_ITEMS,
        "item_count": len(rows),
    }


def _handle_clean(state: WebState, body: dict[str, Any]) -> dict[str, Any]:
    preview_id = str(body.get("preview_id") or "")
    acknowledge = body.get("acknowledge")
    acknowledge_text = acknowledge.strip() if isinstance(acknowledge, str) else ""
    with state.lock:
        # v0.10.1：同一 preview_id 的重复提交是幂等的。网络抖动后客户端可安全
        # 重试：若任务已启动，直接返回原 job_id，绝不重复执行清理。
        existing_id = state.clean_requests.get(preview_id)
        if existing_id is not None:
            existing_job = state.jobs.get(existing_id)
            if existing_job is not None:
                return {"ok": True, "job_id": existing_id, "already_started": True}
        state.prune_previews()
        preview = state.previews.get(preview_id)
        if preview is None:
            raise ApiError(400, "预览已过期或已使用，请重新预览")
        if preview.needs_acknowledge and acknowledge_text != ACKNOWLEDGE_TEXT:
            raise ApiError(
                409, f"该操作包含不可恢复的项目，请输入「{ACKNOWLEDGE_TEXT}」确认后再执行"
            )
        # v0.10.1：清理任务串行执行（同一时刻只允许一个），避免多标签页/脚本
        # 并发删除互相竞争，也防止线程与磁盘负载失控。
        if any(j.kind == "clean" and j.status == "running" for j in state.jobs.values()):
            raise ApiError(429, "已有清理任务正在进行，请等待其完成后再试")
        # 一次性令牌：在开始执行时消费
        state.previews.pop(preview_id, None)
        job = state.new_job("clean")
        state.remember_clean_request(preview_id, job.id)
    _spawn(_run_clean_job, state, job, preview)
    return {"ok": True, "job_id": job.id}


def _handle_undo(state: WebState, body: dict[str, Any]) -> dict[str, Any]:
    from ..history import load_history

    session_id = str(body.get("session_id") or "")
    if not session_id:
        raise ApiError(400, "缺少 session_id")
    sessions = load_history()
    session = next(
        (s for s in sessions if str(s.get("session_id", "")) == session_id), None
    )
    if session is None:
        raise ApiError(404, "找不到该历史会话")
    if session.get("mode") != "recycle":
        raise ApiError(400, "该会话不是回收站模式，无法恢复（永久删除不可撤销）")
    if "recycle_bin" in (session.get("categories") or []):
        raise ApiError(400, "该会话同时清空了回收站，已移入的内容无法恢复")
    if session.get("undone_at"):
        raise ApiError(400, "该会话已经撤销过，回收站中不再有对应记录")
    targets = [
        t.get("path")
        for t in (session.get("targets") or [])
        if isinstance(t, dict) and t.get("path")
    ]
    if not targets:
        raise ApiError(400, "该会话没有可恢复的目标")
    with state.lock:
        if session_id in state.undoing:
            raise ApiError(409, "该会话正在恢复中，请勿重复操作")
        if any(j.kind == "undo" and j.status == "running" for j in state.jobs.values()):
            raise ApiError(429, "已有恢复任务正在进行，请等待其完成后再试")
        job = state.new_job("undo")
        state.undoing.add(session_id)
    _spawn(_run_undo_job, state, job, session_id)
    return {"ok": True, "job_id": job.id}


# ===========================================================================
# HTTP 服务
# ===========================================================================
class WebHTTPServer(ThreadingHTTPServer):
    """多线程 HTTP 服务（只用于本地回环访问）。"""

    daemon_threads = True
    allow_reuse_address = False
    state: WebState


class _WebHandler(BaseHTTPRequestHandler):
    server_version = "PCCleanerWeb/1.0"
    protocol_version = "HTTP/1.1"
    # v0.10.1：连接读取超时（秒）。防止卡死的本地连接长期占用处理线程。
    timeout = 30

    # -- 基础工具 -----------------------------------------------------------
    @property
    def _st(self) -> WebState:
        server = self.server
        assert isinstance(server, WebHTTPServer)
        return server.state

    def log_message(self, fmt: str, *args: Any) -> None:
        # 默认日志会刷屏；只在 debug 日志里记录
        import logging

        logging.getLogger("pc_cleaner.web").debug(fmt, *args)

    def _send(
        self,
        status: int,
        body: bytes = b"",
        content_type: str = "application/json; charset=utf-8",
        headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in _SECURITY_HEADERS.items():
            self.send_header(key, value)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.send_header("Connection", "close")
        self.end_headers()
        if body:
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass
        self.close_connection = True

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        # v0.10.1：Windows 文件名可能含孤立代理码元（如 \udcff）。ensure_ascii=False
        # 直接 utf-8 编码会抛 UnicodeEncodeError → 500。backslashreplace 把它写成
        # JSON 合法的 \udXXX 转义，浏览器 JSON.parse 可无损还原。
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8", errors="backslashreplace")
        self._send(status, body)

    def _token_matches(self, candidate: str) -> bool:
        """常量时间比较候选令牌；非 ASCII / 孤立代理输入一律不匹配（不抛 TypeError）。"""
        if not candidate:
            return False
        try:
            return secrets.compare_digest(
                candidate.encode("utf-8"), self._st.token.encode("utf-8")
            )
        except (UnicodeEncodeError, TypeError):
            return False

    def _authed(self) -> bool:
        # v0.10.1 安全改造：**只认 X-PC-Token 请求头**。不再使用 Cookie 承载
        # bearer——Cookie 不按端口隔离，同机其它 127.0.0.1 端口的本地 Web 服务
        # 也会收到它。令牌只保存在同源 JS 的 sessionStorage（按源隔离）里。
        return self._token_matches((self.headers.get(TOKEN_HEADER) or "").strip())

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").strip().lower()
        port = self._st.port
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if port == 80:
            allowed |= {"127.0.0.1", "localhost"}
        return host in allowed

    def _origin_ok(self) -> bool:
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        port = self._st.port
        allowed = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
        if port == 80:
            # 默认端口 80 会被浏览器从 Origin 中省略（"http://127.0.0.1"）；
            # 与 _host_ok 的无端口 Host 例外保持一致。
            allowed |= {"http://127.0.0.1", "http://localhost"}
        return origin.rstrip("/").lower() in allowed

    # -- GET ----------------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        try:
            self._route_get()
        except ApiError as exc:
            self._json(exc.status, {"ok": False, "error": exc.message})
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc(file=sys.stderr)
            self._json(500, {"ok": False, "error": f"服务器内部错误: {exc}"})

    def _route_get(self) -> None:
        st = self._st
        if not self._host_ok():
            self._send(403, b"Forbidden host", "text/plain; charset=utf-8")
            return
        parts = urlsplit(self.path)
        path = parts.path

        if path == "/":
            self._serve_index(parts.query)
            return
        if path == "/favicon.ico":
            self._send(204)
            return
        if path.startswith("/static/"):
            # 静态资源（HTML/CSS/JS/图标）不含任何数据或密钥，公开可取。
            self._serve_static(path[len("/static/") :])
            return
        if path.startswith("/api/"):
            if not self._authed():
                raise ApiError(401, "未授权：请通过启动窗口显示的完整地址打开网页")
            if path == "/api/state":
                self._json(200, _build_state(st))
                return
            if path == "/api/history":
                self._json(200, _handle_history(st))
                return
            match = _JOB_PATH.match(path)
            if match:
                with st.lock:
                    job = st.jobs.get(match.group(1))
                    payload = job.snapshot() if job is not None else None
                if payload is None:
                    raise ApiError(404, "任务不存在或已过期")
                self._json(200, {"ok": True, "job": payload})
                return
            raise ApiError(404, "接口不存在")
        self._send(404, b"Not Found", "text/plain; charset=utf-8")

    def _serve_index(self, query: str) -> None:
        qs = parse_qs(query)
        token = (qs.get("token") or [""])[0]
        if token:
            if not self._token_matches(token):
                self._send(403, _DENIED_HTML.encode("utf-8"), "text/html; charset=utf-8")
                return
            # v0.10.1：不再下发 Cookie。303 跳到 /#token=…，由同源 JS 读入
            # sessionStorage 后立刻 replaceState 清掉 fragment，之后全部 API
            # 走 X-PC-Token 请求头（不随同主机的其它端口请求泄露）。
            self._send(
                303,
                b"",
                "text/plain; charset=utf-8",
                {"Location": "/#token=" + token},
            )
            return
        index = STATIC_DIR / "index.html"
        if not index.is_file():
            self._send(500, b"web UI assets missing", "text/plain; charset=utf-8")
            return
        # 静态外壳公开可取（无数据）；真正的数据/操作全部由 /api/* 的令牌头保护。
        self._send(200, index.read_bytes(), "text/html; charset=utf-8")

    def _serve_static(self, name: str) -> None:
        if not name or not _SAFE_STATIC_NAME.match(name):
            self._send(404, b"Not Found", "text/plain; charset=utf-8")
            return
        candidate = (STATIC_DIR / name).resolve()
        if candidate.parent != STATIC_DIR.resolve() or not candidate.is_file():
            self._send(404, b"Not Found", "text/plain; charset=utf-8")
            return
        suffix = candidate.suffix.lstrip(".").lower()
        ctype = _CONTENT_TYPES.get(suffix, "application/octet-stream")
        self._send(200, candidate.read_bytes(), ctype)

    # -- POST ---------------------------------------------------------------
    def do_POST(self) -> None:  # noqa: N802
        try:
            self._route_post()
        except ApiError as exc:
            self._json(exc.status, {"ok": False, "error": exc.message})
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc(file=sys.stderr)
            self._json(500, {"ok": False, "error": f"服务器内部错误: {exc}"})

    def _route_post(self) -> None:
        st = self._st
        if not self._host_ok():
            self._send(403, b"Forbidden host", "text/plain; charset=utf-8")
            return
        if not self._authed():
            raise ApiError(401, "未授权：请通过启动窗口显示的完整地址打开网页")
        if not self._origin_ok():
            raise ApiError(403, "跨站请求被拒绝")
        # v0.10.1：所有 POST 一律要求 X-PC-CSRF: 1（前端每次都会带）。
        # 鉴权已改为 X-PC-Token 请求头（无 Cookie 环境凭证），CSRF 头是额外一层。
        if self.headers.get(CSRF_HEADER) != "1":
            raise ApiError(403, "缺少 CSRF 校验头")
        body = self._read_json_body()
        path = urlsplit(self.path).path

        if path == "/api/scan":
            deep = body.get("deep", st.deep_default)
            if not isinstance(deep, bool):
                raise ApiError(400, "deep 必须是布尔值")
            with st.lock:
                # v0.10.1：限制同时进行的扫描任务数（防止脚本/误操作狂刷线程）
                running = sum(
                    1 for j in st.jobs.values() if j.kind == "scan" and j.status == "running"
                )
                if running >= 2:
                    raise ApiError(429, "同时进行的扫描任务过多，请等待当前扫描结束后重试")
                job = st.new_job("scan")
            _spawn(_run_scan_job, st, job, deep)
            self._json(200, {"ok": True, "job_id": job.id})
            return
        if path == "/api/preview":
            self._json(200, _handle_preview(st, body))
            return
        if path == "/api/clean":
            self._json(200, _handle_clean(st, body))
            return
        if path == "/api/undo":
            self._json(200, _handle_undo(st, body))
            return
        raise ApiError(404, "接口不存在")

    def _read_json_body(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ApiError(400, "Content-Length 非法") from None
        if length <= 0:
            return {}
        if length > MAX_BODY_BYTES:
            raise ApiError(413, "请求体过大")
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ApiError(400, "请求体必须是合法 JSON") from None
        if not isinstance(data, dict):
            raise ApiError(400, "请求体必须是 JSON 对象")
        return data


# ===========================================================================
# 对外入口
# ===========================================================================
def create_server(
    state: WebState | None = None, *, port: int = DEFAULT_PORT, host: str = HOST
) -> tuple[WebHTTPServer, WebState]:
    """绑定本地 HTTP 服务并返回 ``(server, state)``。

    ``port=0`` 由系统分配空闲端口；指定端口被占用时自动向后尝试最多 20 个，
    全部失败则退回系统分配。仅允许绑定 ``127.0.0.1``。
    """
    if host != HOST:
        raise ValueError("网页版仅允许监听 127.0.0.1（本地回环）")
    if isinstance(port, bool) or not isinstance(port, int) or not (0 <= port <= 65535):
        raise ValueError("端口必须是 0-65535 之间的整数")
    st = state or WebState()
    if port == 0:
        candidates = [0]
    else:
        candidates = [port] + [p for p in range(port + 1, min(port + 21, 65536))]
    last_exc: OSError | None = None
    for candidate in candidates:
        try:
            server = WebHTTPServer((host, candidate), _WebHandler)
        except OSError as exc:
            last_exc = exc
            continue
        server.state = st
        st.port = int(server.server_address[1])
        return server, st
    try:
        server = WebHTTPServer((host, 0), _WebHandler)
    except OSError:
        raise OSError(f"无法绑定本地端口（{last_exc}）") from last_exc
    server.state = st
    st.port = int(server.server_address[1])
    return server, st


def serve_web(
    *, port: int = DEFAULT_PORT, open_browser: bool = True, deep: bool = False
) -> int:
    """启动网页版控制台并阻塞直到 Ctrl+C。

    返回进程退出码（0 = 正常停止，1 = 启动失败）。
    """
    state = WebState(deep_default=deep)
    try:
        server, state = create_server(state, port=int(port))
    except (OSError, ValueError) as exc:
        print(f"[ERROR] 网页版启动失败：{exc}", file=sys.stderr)
        return 1

    url = f"http://{HOST}:{state.port}/?token={state.token}"
    print("")
    print(f"  PC Cleaner 网页版 v{__version__} 已启动")
    print(f"  访问地址: {url}")
    print("  仅监听本机 127.0.0.1 · 关闭此窗口或按 Ctrl+C 停止服务")
    print("  （访问令牌与本次运行绑定；重启后请使用新地址）")
    print("", flush=True)

    if open_browser:
        try:
            webbrowser.open(url)
        except Exception as exc:  # noqa: BLE001 打不开浏览器不影响服务
            print(f"  （未能自动打开浏览器：{exc}；请手动复制上面的地址）", file=sys.stderr)

    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        # v0.10.1：清理/撤销在后台线程执行。Ctrl+C 后立刻退出会把 daemon 线程
        # 半途杀死——已处理的文件没有历史记录、无法撤销。这里等待进行中的任务
        # 完成（再按一次 Ctrl+C 可强制退出）。
        warned = False
        while state.has_running_tasks():
            if not warned:
                print(
                    "\n  正在等待进行中的清理完成，请勿关闭窗口…（再按 Ctrl+C 强制退出）",
                    flush=True,
                )
                warned = True
            try:
                time.sleep(0.3)
            except KeyboardInterrupt:
                print("\n  已强制退出：进行中的清理可能未写入历史。")
                break
        else:
            print("\n  已停止网页版服务。")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(serve_web())
