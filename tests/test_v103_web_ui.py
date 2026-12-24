"""v0.10.0 本地网页版（--web）回归测试。

覆盖：访问令牌/Cookie 跳转、CSRF、Host/Origin 校验、静态资源安全、
扫描任务与序列化、预览校验（未知分类/伪造路径/管理员分类/空选择）、
危险确认（高风险/永久删除/清空回收站）、一次性令牌、清理任务与历史落盘、
撤销接口、端口回退与仅回环绑定、CLI 参数、静态资源打包。

所有删除/恢复/回收站操作都 monkeypatch 为安全替身，不触碰真实文件。
"""

from __future__ import annotations

import http.client
import json
import socket
import threading
import tomllib
from pathlib import Path

import pytest
from pc_cleaner import __version__, engine, history, scanner
from pc_cleaner.models import CategoryResult, CleanMode, Target, TargetAction, TargetKind
from pc_cleaner.web import server as webserver
from pc_cleaner.web.server import (
    ACKNOWLEDGE_TEXT,
    DEFAULT_PORT,
    WebState,
    create_server,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = PROJECT_ROOT / "pc_cleaner" / "web" / "static"


# ---------------------------------------------------------------------------
# 夹具与请求工具
# ---------------------------------------------------------------------------
AUTO = object()


def _req(web, method, path, *, cookie=AUTO, body=None, csrf=True, headers=None, host=None, raw=None):
    """构造请求。参数 ``cookie`` 是历史名称，v0.10.1 起其值作为 X-PC-Token 请求头发送。

    鉴权已不使用 Cookie：令牌只在 X-PC-Token 头里（同源 JS 从 sessionStorage 取出）。
    """
    port = web.port
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    hdrs = {"Host": host if host is not None else f"127.0.0.1:{port}"}
    if cookie is AUTO:
        cookie = web.token
    if cookie:
        hdrs["X-PC-Token"] = cookie
    payload = None
    if method == "POST":
        if csrf:
            hdrs["X-PC-CSRF"] = "1"
        hdrs["Content-Type"] = "application/json"
        payload = raw if raw is not None else json.dumps(body if body is not None else {}).encode("utf-8")
    if headers:
        hdrs.update(headers)
    conn.request(method, path, body=payload, headers=hdrs)
    res = conn.getresponse()
    data = res.read()
    status = res.status
    resp_headers = {k.lower(): v for k, v in res.getheaders()}
    conn.close()
    try:
        parsed = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        parsed = data
    return status, resp_headers, parsed


class WebClient:
    def __init__(self, port: int, token: str) -> None:
        self.port = port
        self.token = token

    def get(self, path: str, **kw):
        return _req(self, "GET", path, **kw)

    def post(self, path: str, body=None, **kw):
        return _req(self, "POST", path, body=body, **kw)

    def wait_job(self, job_id: str, timeout: float = 10.0) -> dict:
        import time

        deadline = time.time() + timeout
        last = None
        while time.time() < deadline:
            status, _hdrs, payload = self.get(f"/api/jobs/{job_id}")
            assert status == 200, payload
            last = payload["job"]
            if last["status"] != "running":
                return last
            time.sleep(0.05)
        raise AssertionError(f"job {job_id} did not finish: {last}")


def _make_fake_categories(tmp: Path) -> list[CategoryResult]:
    safe_dir = tmp / "safe_cache"
    safe_dir.mkdir(exist_ok=True)
    (safe_dir / "a.tmp").write_bytes(b"a" * 128)
    (safe_dir / "b.tmp").write_bytes(b"b" * 256)
    risky_file = tmp / "downloads_big.bin"
    risky_file.write_bytes(b"r" * 512)
    return [
        CategoryResult(
            key="system_temp",
            label="系统临时文件",
            risk="safe",
            group="system",
            scanned=True,
            note="安全测试分类",
            targets=[
                Target(
                    path=safe_dir,
                    kind=TargetKind.DIR,
                    action=TargetAction.CLEAR,
                    category="system_temp",
                    size=384,
                    file_count=2,
                    label="测试缓存",
                    skip_if_in_use=True,
                )
            ],
        ),
        CategoryResult(
            key="downloads",
            label="下载/旧文件",
            risk="risky",
            group="downloads",
            scanned=True,
            note="高风险测试分类",
            targets=[
                Target(
                    path=risky_file,
                    kind=TargetKind.FILE,
                    action=TargetAction.DELETE,
                    category="downloads",
                    size=512,
                    file_count=1,
                    label="大文件",
                )
            ],
        ),
        CategoryResult(
            key="system_admin",
            label="系统深度清理(需管理员)",
            risk="moderate",
            group="system",
            requires_admin=True,
            admin_blocked=True,
            scanned=True,
            targets=[],
        ),
    ]


@pytest.fixture()
def web(tmp_path, monkeypatch):
    monkeypatch.setenv("PC_CLEANER_HOME", str(tmp_path / "home"))
    # 扫描替身：任何 scan 都返回固定的 3 个测试分类
    fake_cats = _make_fake_categories(tmp_path)

    def fake_scan_all(specs, scan_depth=20, on_progress=None, workers=0,
                      on_category_done=None, claim_keys=None):
        for i, res in enumerate(fake_cats, 1):
            if on_progress:
                on_progress(res.label, i, len(fake_cats))
            if on_category_done:
                on_category_done(res)
        return fake_cats

    monkeypatch.setattr(scanner, "scan_all", fake_scan_all)
    monkeypatch.setattr(scanner, "recycle_bin_size", lambda: 0)
    monkeypatch.setattr(engine, "recycle_available", lambda: True)

    calls: dict = {"delete": [], "bin": [], "restore": []}

    def fake_delete(targets, mode, on_progress=None, recycle_fallback=None,
                    shred=False, shred_passes=1, audit=None):
        calls["delete"].append({"paths": [str(t.path) for t in targets], "mode": mode})
        mode_name = getattr(mode, "value", str(mode))
        total_recycled = 0
        total_freed = 0
        for i, t in enumerate(targets, 1):
            if on_progress:
                on_progress(i, len(targets), f"[{t.action.value}] {t.path}")
            if mode_name == "recycle":
                if audit:
                    audit(t.path, t.size, "recycle", 0)
                total_recycled += int(t.size)
            else:
                freed = int(t.size)
                total_freed += freed
                if audit:
                    audit(t.path, freed, "permanent", freed)
        return {
            "deleted": len(targets), "failed": 0, "skipped": 0, "skipped_in_use": 0,
            "vanished": 0, "freed": total_freed, "recycled": total_recycled,
        }

    def fake_empty_bin():
        calls["bin"].append(1)
        return {"deleted": 1, "failed": 0, "freed": 1024}

    def fake_restore(paths, drives=None):
        calls["restore"].append(list(paths))
        return {"restored": [str(p) for p in paths], "skipped": []}

    monkeypatch.setattr(engine, "delete_targets", fake_delete)
    monkeypatch.setattr(engine, "empty_recycle_bin", fake_empty_bin)
    monkeypatch.setattr(engine, "restore_paths", fake_restore)

    state = WebState()
    srv, state = create_server(state, port=0)
    thread = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    client = WebClient(state.port, state.token)
    client.state = state  # type: ignore[attr-defined]
    client.calls = calls  # type: ignore[attr-defined]
    client.tmp = tmp_path  # type: ignore[attr-defined]
    try:
        yield client
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=3)


def _start_scan(web) -> dict:
    status, _h, payload = web.post("/api/scan", {"deep": False})
    assert status == 200 and payload["ok"] is True, payload
    job = web.wait_job(payload["job_id"])
    assert job["status"] == "done", job
    return job["result"]


def _safe_selection(scan_payload) -> list[dict]:
    cat = next(c for c in scan_payload["categories"] if c["key"] == "system_temp")
    return [{"category": "system_temp", "paths": [t["path"] for t in cat["targets"]]}]


def _preview(web, scan_payload, *, selection=None, mode="recycle", recycle_bin=False):
    body = {
        "scan_id": scan_payload["scan_id"],
        "selection": _safe_selection(scan_payload) if selection is None else selection,
        "mode": mode,
        "recycle_bin": recycle_bin,
    }
    return web.post("/api/preview", body)


# ---------------------------------------------------------------------------
# 鉴权 / 安全边界
# ---------------------------------------------------------------------------
def test_shell_is_public_but_apis_need_token(web):
    """静态外壳（无数据）公开可取；数据与操作 API 必须带令牌头。"""
    status, _h, body = web.get("/", cookie=None)
    assert status == 200
    assert b"PC Cleaner" in body
    assert b'token' not in body.lower()  # 外壳不含任何令牌/数据
    # 未带令牌：所有 API 一律 401
    for path in ("/api/state", "/api/history", "/api/jobs/x"):
        status2, _h2, _b2 = web.get(path, cookie=None)
        assert status2 == 401, path


def test_token_query_redirects_to_fragment_without_cookie(web):
    """令牌只经 URL fragment 交给同源 JS，不再下发 Cookie（Cookie 不按端口隔离）。"""
    status, headers, _body = web.get(f"/?token={web.token}", cookie=None)
    assert status == 303
    assert headers.get("location") == f"/#token={web.token}"
    assert "set-cookie" not in headers, "不得再下发 pc_cleaner_session Cookie"
    status2, _h2, body2 = web.get("/")
    assert status2 == 200
    assert b"PC Cleaner" in body2
    # JS 源码确实从 sessionStorage + X-PC-Token 读取令牌（无 document.cookie）
    js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    assert "sessionStorage" in js and "X-PC-Token" in js
    assert "document.cookie" not in js


def test_server_never_sets_cookie_header(web):
    for path in ("/", f"/?token={web.token}", "/static/app.js"):
        _s, headers, _b = web.get(path, cookie=None)
        assert "set-cookie" not in headers, path


def test_wrong_token_rejected(web):
    status, _h, _b = web.get("/?token=not-the-token", cookie=None)
    assert status == 403
    status, _h, _b = web.get("/api/state", cookie="wrong")
    assert status == 401


def test_api_requires_auth(web):
    for path in ("/api/state", "/api/history", "/api/jobs/x"):
        status, _h, _b = web.get(path, cookie=None)
        assert status == 401, path


def test_post_requires_csrf_header(web):
    status, _h, _b = web.post("/api/scan", {"deep": False}, csrf=False)
    assert status == 403


def test_token_header_authenticates_and_post_still_needs_csrf(web):
    status, _h, payload = web.get("/api/state", cookie=None, headers={"X-PC-Token": web.token})
    assert status == 200 and payload["ok"] is True
    # 即使带了有效 X-PC-Token，POST 仍需显式 X-PC-CSRF: 1
    status, _h, payload = web.post(
        "/api/scan", {"deep": False}, cookie=None, csrf=False,
        headers={"X-PC-Token": web.token},
    )
    assert status == 403
    status, _h, payload = web.post(
        "/api/scan", {"deep": False}, cookie=None, csrf=True,
        headers={"X-PC-Token": web.token},
    )
    assert status == 200 and payload["ok"] is True
    web.wait_job(payload["job_id"])


def test_foreign_host_rejected(web):
    status, _h, _b = web.get("/api/state", host="evil.example")
    assert status == 403
    status, _h, _b = web.get("/api/state", host=f"127.0.0.1:{web.port}")
    assert status == 200


def test_foreign_origin_rejected(web):
    status, _h, _b = web.post(
        "/api/scan", {"deep": False},
        headers={"Origin": "http://evil.example"},
    )
    assert status == 403


def test_static_path_traversal_rejected(web):
    for bad in ("/static/../server.py", "/static/..%2fserver.py", "/static/server.py", "/static/"):
        status, _h, _b = web.get(bad)
        assert status == 404, bad


def test_static_assets_served_with_security_headers(web):
    status, headers, body = web.get("/static/app.js")
    assert status == 200
    assert "javascript" in headers.get("content-type", "")
    assert "default-src 'self'" in headers.get("content-security-policy", "")
    assert headers.get("x-frame-options") == "DENY"
    assert headers.get("x-content-type-options") == "nosniff"
    status, headers, body = web.get("/")
    assert status == 200
    assert b"/static/app.css" in body and b"/static/app.js" in body
    # 页面不引用任何外部资源（离线可用）
    html = body.decode("utf-8")
    assert "http://" not in html and "https://" not in html
    assert "<script>" not in html  # 无内联脚本（CSP script-src 'self'）


def test_invalid_json_body_rejected(web):
    status, _h, payload = web.post("/api/scan", raw=b"{not json")
    assert status == 400 and payload["ok"] is False


# ---------------------------------------------------------------------------
# 状态与扫描
# ---------------------------------------------------------------------------
def test_state_payload(web):
    status, _h, st = web.get("/api/state")
    assert status == 200 and st["ok"] is True
    assert st["version"] == __version__
    assert st["acknowledge_text"] == ACKNOWLEDGE_TEXT
    assert "system" in st["group_order"]
    assert st["default_mode"] in ("recycle", "permanent")
    assert st["recycle_available"] is True
    assert st["preview_ttl_seconds"] == webserver.PREVIEW_TTL_SECONDS


def test_scan_job_serializes_categories_and_targets(web):
    result = _start_scan(web)
    assert result["scan_id"]
    cats = {c["key"]: c for c in result["categories"]}
    assert set(cats) == {"system_temp", "downloads", "system_admin"}
    safe = cats["system_temp"]
    assert safe["risk"] == "safe" and safe["recommended"] is True
    assert safe["target_count"] == 1 and safe["size_bytes"] == 384
    target = safe["targets"][0]
    for field in ("path", "name", "kind", "action", "action_label", "label",
                  "size_bytes", "size", "file_count", "risk", "skip_if_in_use"):
        assert field in target, field
    assert target["action"] == "clear" and target["kind"] == "dir"
    assert cats["downloads"]["recommended"] is False
    assert cats["downloads"]["risk"] == "risky"
    assert cats["system_admin"]["admin_blocked"] is True
    assert result["totals"]["target_count"] == 2
    assert result["totals"]["size_bytes"] == 896
    assert result["totals"]["categories_with_content"] == 2
    assert result["totals"]["recommended_categories"] == 1


def test_scan_job_records_progress_and_stats(web):
    status, _h, payload = web.post("/api/scan", {"deep": False})
    job = web.wait_job(payload["job_id"])
    assert job["kind"] == "scan"
    # 任务最终进度收尾为 current == total；夹具的 scan_all 只回调 3 个假分类
    assert job["progress"]["current"] == job["progress"]["total"]
    assert job["progress"]["total"] >= 3
    assert job["stats"]["categories_done"] == 3
    assert len(job["partial"]) == 3


def test_scan_rejects_non_bool_deep(web):
    status, _h, payload = web.post("/api/scan", {"deep": "yes"})
    assert status == 400 and "deep" in payload["error"]


def test_job_not_found_and_unknown_route(web):
    status, _h, _p = web.get("/api/jobs/does-not-exist")
    assert status == 404
    status, _h, _p = web.get("/api/nope")
    assert status == 404


# ---------------------------------------------------------------------------
# 预览校验
# ---------------------------------------------------------------------------
def test_preview_requires_scan_snapshot(web):
    status, _h, payload = web.post("/api/preview", {"scan_id": "nope", "selection": []})
    assert status == 400 and "扫描结果已失效" in payload["error"]


def test_preview_rejects_empty_selection(web):
    scan = _start_scan(web)
    status, _h, payload = _preview(web, scan, selection=[])
    assert status == 400


def test_preview_rejects_unknown_category_and_forged_path(web):
    scan = _start_scan(web)
    status, _h, payload = _preview(web, scan, selection=[{"category": "nope", "paths": ["x"]}])
    assert status == 400 and "未知分类" in payload["error"]
    status, _h, payload = _preview(
        web, scan, selection=[{"category": "system_temp", "paths": [str(web.tmp / "evil.tmp")]}]
    )
    assert status == 400 and "不在本次扫描结果" in payload["error"]


def test_preview_rejects_admin_blocked_category(web):
    scan = _start_scan(web)
    status, _h, payload = _preview(web, scan, selection=[{"category": "system_admin", "paths": ["x"]}])
    assert status == 400 and "管理员" in payload["error"]


def test_preview_rejects_bad_types(web):
    scan = _start_scan(web)
    status, _h, _p = _preview(web, scan, selection="not-a-list")  # type: ignore[arg-type]
    assert status == 400
    status, _h, _p = web.post("/api/preview", {
        "scan_id": scan["scan_id"], "selection": _safe_selection(scan),
        "mode": "recycle", "recycle_bin": "false",
    })
    assert status == 400
    status, _h, _p = web.post("/api/preview", {
        "scan_id": scan["scan_id"], "selection": _safe_selection(scan), "mode": "bogus",
    })
    assert status == 400


def test_preview_safe_selection_needs_no_acknowledge(web):
    scan = _start_scan(web)
    status, _h, pv = _preview(web, scan)
    assert status == 200 and pv["ok"] is True
    assert pv["preview_id"]
    assert pv["dangerous"] == [] and pv["needs_acknowledge"] is False
    assert pv["total_bytes"] == 384 and pv["target_count"] == 1
    assert pv["categories"][0]["key"] == "system_temp"
    assert len(pv["items"]) == 1 and pv["items"][0]["action"] == "clear"


def test_preview_permanent_requires_acknowledge(web):
    scan = _start_scan(web)
    status, _h, pv = _preview(web, scan, mode="permanent")
    assert status == 200
    assert pv["needs_acknowledge"] is True
    assert any("永久删除" in r for r in pv["dangerous"])
    assert pv["acknowledge_text"] == ACKNOWLEDGE_TEXT


def test_preview_risky_category_requires_acknowledge(web):
    scan = _start_scan(web)
    risky = next(c for c in scan["categories"] if c["key"] == "downloads")
    selection = [{"category": "downloads", "paths": [t["path"] for t in risky["targets"]]}]
    status, _h, pv = _preview(web, scan, selection=selection)
    assert status == 200
    assert pv["needs_acknowledge"] is True
    assert any("高风险" in r for r in pv["dangerous"])


def test_preview_recycle_bin_requires_acknowledge(web):
    scan = _start_scan(web)
    status, _h, pv = _preview(web, scan, selection=[], recycle_bin=True)
    assert status == 200
    assert pv["recycle_bin"] is True and pv["needs_acknowledge"] is True
    assert any("回收站" in r for r in pv["dangerous"])
    assert pv["recycle_bin_size_bytes"] == 0


# ---------------------------------------------------------------------------
# 清理执行
# ---------------------------------------------------------------------------
def test_clean_executes_and_records_history(web):
    scan = _start_scan(web)
    status, _h, pv = _preview(web, scan)
    assert status == 200
    status, _h, started = web.post("/api/clean", {"preview_id": pv["preview_id"]})
    assert status == 200 and started["ok"] is True
    job = web.wait_job(started["job_id"])
    assert job["status"] == "done", job
    r = job["result"]
    assert r["deleted"] == 1 and r["failed"] == 0
    assert r["recycled_bytes"] == 384 and r["freed_bytes"] == 0
    assert r["undoable"] is True and r["history_recorded"] is True
    assert r["session_id"]
    assert r["mode"] == "recycle"
    assert web.calls["delete"], "应调用删除引擎"
    assert web.calls["delete"][0]["mode"] is CleanMode.RECYCLE

    history_file = web.tmp / "home" / "pc_cleaner" / "history.json"
    assert history_file.exists(), "清理后应写入 history.json"
    sessions = history.load_history()
    assert len(sessions) == 1
    s = sessions[-1]
    assert s["session_id"] == r["session_id"]
    assert s["note"] == "web"
    assert s["mode"] == "recycle" and s["deleted"] == 1
    assert s["recycled"] == 384 and s["freed"] == 0

    status, _h, hist = web.get("/api/history")
    assert status == 200 and hist["total"] == 1
    row = hist["sessions"][0]
    assert row["session_id"] == r["session_id"]
    assert row["can_undo"] is True
    assert row["target_count"] == 1
    assert "system_temp" in row["categories"]


def test_clean_token_retry_is_idempotent(web):
    """同一 preview_id 的重复提交幂等：返回原任务，不重复执行清理。"""
    scan = _start_scan(web)
    _s, _h, pv = _preview(web, scan)
    _s, _h, started = web.post("/api/clean", {"preview_id": pv["preview_id"]})
    assert started["ok"] is True
    job = web.wait_job(started["job_id"])
    assert job["status"] == "done"
    # 网络抖动后的重试：同一个 preview_id 仍返回同一个 job_id，不启动第二次清理
    status, _h, again = web.post("/api/clean", {"preview_id": pv["preview_id"]})
    assert status == 200 and again["ok"] is True
    assert again["job_id"] == started["job_id"]
    assert again.get("already_started") is True
    assert len(web.calls["delete"]) == 1
    assert len(history.load_history()) == 1


def test_clean_concurrent_submission_blocked(web):
    """已有清理任务在运行时，新的（不同 preview）清理请求返回 429，且不消耗预览。"""
    scan = _start_scan(web)
    _s, _h, pv1 = _preview(web, scan)
    _s, _h, pv2 = _preview(web, scan)
    with web.state.lock:
        running = web.state.new_job("clean")
    try:
        status, _h, payload = web.post("/api/clean", {"preview_id": pv2["preview_id"]})
        assert status == 429 and "清理任务正在进行" in payload["error"]
        with web.state.lock:
            assert pv2["preview_id"] in web.state.previews, "被拒绝的请求不得消耗预览令牌"
    finally:
        with web.state.lock:
            running.status = "done"


def test_undo_marks_session_undone_and_rejects_again(web):
    session = _append_session()
    status, _h, started = web.post("/api/undo", {"session_id": session["session_id"]})
    assert status == 200
    job = web.wait_job(started["job_id"])
    assert job["status"] == "done" and job["result"]["ok"] is True
    _s, _h, hist = web.get("/api/history")
    row = next(r for r in hist["sessions"] if r["session_id"] == session["session_id"])
    assert row["undone"] is True and row["can_undo"] is False
    status, _h, payload = web.post("/api/undo", {"session_id": session["session_id"]})
    assert status == 400 and "已经撤销过" in payload["error"]


def test_undo_concurrent_blocked(web):
    _append_session()
    s2 = _append_session()
    with web.state.lock:
        running = web.state.new_job("undo")
    try:
        status, _h, payload = web.post("/api/undo", {"session_id": s2["session_id"]})
        assert status == 429 and "恢复任务正在进行" in payload["error"]
    finally:
        with web.state.lock:
            running.status = "done"


def test_bin_only_preview_works_without_scan_snapshot(web):
    """清空回收站与扫描无关：没有 scan_id / 扫描快照也能预览并执行。"""
    status, _h, pv = web.post("/api/preview", {
        "selection": [], "mode": "recycle", "recycle_bin": True,
    })
    assert status == 200 and pv["ok"] is True, pv
    assert pv["recycle_bin"] is True and pv["needs_acknowledge"] is True
    status, _h, started = web.post(
        "/api/clean", {"preview_id": pv["preview_id"], "acknowledge": ACKNOWLEDGE_TEXT}
    )
    job = web.wait_job(started["job_id"])
    assert job["status"] == "done"
    assert job["result"]["bin_only"] is True
    assert job["result"]["recycle_bin"]["freed"] == 1024
    assert job["result"]["undoable"] is False


def test_bin_only_preview_works_when_recycle_unavailable(web, monkeypatch):
    """send2trash 不可用不影响清空回收站（它不搬运文件进回收站）。"""
    monkeypatch.setattr(engine, "recycle_available", lambda: False)
    status, _h, pv = web.post("/api/preview", {
        "selection": [], "mode": "recycle", "recycle_bin": True,
    })
    assert status == 200 and pv["ok"] is True, pv
    # 但真要“移入回收站”的目标仍被拒绝
    scan = _start_scan(web)
    status2, _h2, payload2 = _preview(web, scan)
    assert status2 == 400 and "回收站不可用" in payload2["error"]


def test_invalid_x_pc_token_header_rejected(web):
    """错误的 X-PC-Token 一律 401（鉴权只看这个请求头，没有 Cookie 旁路）。"""
    status, _h, _p = web.get(
        "/api/state", cookie=None, headers={"X-PC-Token": "garbage-not-the-token"}
    )
    assert status == 401
    status2, _h2, _p2 = web.post(
        "/api/scan", {"deep": False}, csrf=False,
        headers={"X-PC-Token": "garbage-not-the-token"},
    )
    assert status2 == 401


def test_clean_permanent_requires_exact_acknowledge_text(web):
    scan = _start_scan(web)
    _s, _h, pv = _preview(web, scan, mode="permanent")
    status, _h, payload = web.post("/api/clean", {"preview_id": pv["preview_id"]})
    assert status == 409 and "确认清理" in payload["error"]
    status, _h, payload = web.post("/api/clean", {"preview_id": pv["preview_id"], "acknowledge": "yes"})
    assert status == 409
    # 错确认不消耗令牌：正确确认后仍可执行
    status, _h, started = web.post(
        "/api/clean", {"preview_id": pv["preview_id"], "acknowledge": ACKNOWLEDGE_TEXT}
    )
    assert status == 200 and started["ok"] is True
    job = web.wait_job(started["job_id"])
    assert job["status"] == "done"
    r = job["result"]
    assert r["mode"] == "permanent"
    assert r["freed_bytes"] == 384 and r["recycled_bytes"] == 0
    assert r["undoable"] is False
    assert web.calls["delete"][0]["mode"] is CleanMode.PERMANENT


def test_clean_risky_requires_acknowledge(web):
    scan = _start_scan(web)
    risky = next(c for c in scan["categories"] if c["key"] == "downloads")
    selection = [{"category": "downloads", "paths": [t["path"] for t in risky["targets"]]}]
    _s, _h, pv = _preview(web, scan, selection=selection)
    status, _h, payload = web.post("/api/clean", {"preview_id": pv["preview_id"]})
    assert status == 409
    assert payload["ok"] is False


def test_clean_recycle_bin_flow_and_freed(web):
    scan = _start_scan(web)
    _s, _h, pv = _preview(web, scan, selection=[], recycle_bin=True)
    status, _h, started = web.post(
        "/api/clean", {"preview_id": pv["preview_id"], "acknowledge": ACKNOWLEDGE_TEXT}
    )
    assert status == 200
    job = web.wait_job(started["job_id"])
    assert job["status"] == "done", job
    r = job["result"]
    assert web.calls["bin"] == [1]
    assert r["recycle_bin"] == {"deleted": 1, "failed": 0, "freed": 1024}
    assert r["freed_bytes"] == 1024
    assert r["deleted"] == 0
    assert r["history_recorded"] is True
    rows = history.load_history()
    assert rows and "recycle_bin" in rows[-1]["categories"]
    assert rows[-1]["freed"] == 1024


def test_clean_expired_preview_rejected(web):
    import time as _time

    scan = _start_scan(web)
    _s, _h, pv = _preview(web, scan)
    with web.state.lock:
        web.state.previews[pv["preview_id"]].expires = _time.time() - 1
    status, _h, payload = web.post("/api/clean", {"preview_id": pv["preview_id"]})
    assert status == 400


def test_clean_job_has_events(web):
    scan = _start_scan(web)
    _s, _h, pv = _preview(web, scan)
    _s, _h, started = web.post("/api/clean", {"preview_id": pv["preview_id"]})
    job = web.wait_job(started["job_id"])
    assert job["events"], "清理任务应记录事件流"
    assert any(e["kind"] == "ok" for e in job["events"])
    assert job["progress"]["current"] == job["progress"]["total"]


# ---------------------------------------------------------------------------
# 撤销
# ---------------------------------------------------------------------------
def _append_session(mode="recycle", targets=None):
    session = history.make_session(
        mode=mode, deleted=1, failed=0, freed=0, categories=["system_temp"],
        targets=targets if targets is not None else [{"path": "C:/tmp/fake.bin", "size": 1, "action": "delete"}],
        note="web",
    )
    history.append_session(session)
    return session


def test_undo_restores_recycle_session(web):
    session = _append_session()
    status, _h, started = web.post("/api/undo", {"session_id": session["session_id"]})
    assert status == 200 and started["ok"] is True
    job = web.wait_job(started["job_id"])
    assert job["status"] == "done"
    r = job["result"]
    assert r["ok"] is True and r["restored_count"] == 1 and r["skipped_count"] == 0
    assert web.calls["restore"] == [["C:/tmp/fake.bin"]]


def test_undo_rejects_permanent_session(web):
    session = _append_session(mode="permanent")
    status, _h, payload = web.post("/api/undo", {"session_id": session["session_id"]})
    assert status == 400 and "无法恢复" in payload["error"]


def test_undo_missing_session_or_missing_id(web):
    status, _h, _p = web.post("/api/undo", {"session_id": "nope"})
    assert status == 404
    status, _h, _p = web.post("/api/undo", {})
    assert status == 400


# ---------------------------------------------------------------------------
# 端口绑定 / CLI / 打包
# ---------------------------------------------------------------------------
def test_create_server_rejects_non_loopback():
    with pytest.raises(ValueError):
        create_server(port=0, host="0.0.0.0")


def test_create_server_falls_back_when_port_busy():
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    probe.listen(1)
    busy_port = probe.getsockname()[1]
    srv = None
    try:
        srv, state = create_server(port=busy_port)
        assert state.port != busy_port
        assert state.port > 0
    finally:
        probe.close()
        if srv is not None:
            srv.server_close()


def test_cli_web_arguments_registered():
    from pc_cleaner.cli import _build_parser

    args = _build_parser().parse_args(["--web", "--web-port", "9001", "--no-browser"])
    assert args.web is True and args.web_port == 9001 and args.no_browser is True
    assert DEFAULT_PORT == 8765
    args2 = _build_parser().parse_args(["--web"])
    assert args2.web_port == 8765 and args2.no_browser is False


def test_web_static_assets_and_packaging():
    for name in ("index.html", "app.css", "app.js", "favicon.svg"):
        path = STATIC_DIR / name
        assert path.is_file() and path.stat().st_size > 200, name
    data = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    pkg = data["tool"]["setuptools"]["package-data"]
    assert any("static" in str(v) for v in pkg.values()), pkg
    # 所有资源都在包内；JS 不使用 innerHTML 渲染任何服务端数据（只允许静态 ICON 常量）
    js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    assert "innerHTML" in js  # 仅用于 ICON 常量
    assert "textContent" in js
    assert "http://" not in js and "https://" not in js


def test_web_bat_launcher_exists():
    bat = (PROJECT_ROOT / "pc_cleaner_web.bat").read_text(encoding="utf-8")
    assert "_launcher.py" in bat and "--web" in bat
    assert __version__ in (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# v0.10.1 回归：bat 换行、deep 深度、历史关闭时不可撤销、端口校验、--web --admin
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["pc_cleaner_web.bat", "pc_cleaner.bat"])
def test_bat_files_use_crlf_line_endings(name):
    """批处理必须是 CRLF：LF 换行会让 cmd 把 UTF-8 中文拆错行（双击闪退的根因）。"""
    raw = (PROJECT_ROOT / name).read_bytes()
    assert b"\r\n" in raw, name
    assert raw.replace(b"\r\n", b"").count(b"\n") == 0, f"{name} 存在裸 LF 换行"
    assert b"\r\r\n" not in raw


def test_web_bat_has_chcp_and_gating():
    text = (PROJECT_ROOT / "pc_cleaner_web.bat").read_text(encoding="utf-8")
    assert "chcp 65001" in text
    assert "_launcher.py" in text and "--web" in text
    assert "pause" in text  # 出错时停住窗口，便于看到错误
    assert "PYTHONUTF8=1" in text


def test_cli_bat_keeps_missing_python_error():
    """v0.11.0 回归：pc_cleaner.bat 验证解释器版本后，找不到 3.12+ 仍要明确报错并 pause。

    此前该分支在调整 py -3 版本探测时被误删，没装 Python 时会直接把 .py 交给文件关联。
    """
    text = (PROJECT_ROOT / "pc_cleaner.bat").read_text(encoding="utf-8")
    assert "Python not found" in text
    assert "exit /b 1" in text
    assert "pause" in text


def test_web_deep_scan_uses_depth_50(tmp_path, monkeypatch):
    """deep=True 要与 CLI --deep 一致：遍历深度至少 50（默认配置 20）。"""
    monkeypatch.setenv("PC_CLEANER_HOME", str(tmp_path / "home"))
    seen = {}

    def fake_scan_all(specs, scan_depth=20, on_progress=None, workers=0,
                      on_category_done=None, claim_keys=None):
        seen["scan_depth"] = scan_depth
        return []

    monkeypatch.setattr(scanner, "scan_all", fake_scan_all)
    monkeypatch.setattr(scanner, "recycle_bin_size", lambda: 0)
    state = WebState()
    srv, state = create_server(state, port=0)
    import threading

    thread = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        client = WebClient(state.port, state.token)
        client.state = state  # type: ignore[attr-defined]
        client.calls = {"delete": [], "bin": [], "restore": []}  # type: ignore[attr-defined]
        client.tmp = tmp_path  # type: ignore[attr-defined]
        status, _h, payload = client.post("/api/scan", {"deep": True})
        assert status == 200
        job = client.wait_job(payload["job_id"])
        assert job["status"] == "done", job
        assert seen["scan_depth"] == 50
        # deep=False 时仍用配置的默认深度 20
        seen.clear()
        status, _h, payload = client.post("/api/scan", {"deep": False})
        client.wait_job(payload["job_id"])
        assert seen["scan_depth"] == 20
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=3)


def test_web_clean_undoable_false_when_history_disabled(tmp_path, monkeypatch):
    """enable_history=false 时 history_recorded=false 且 undoable 必须为 false。"""
    from pc_cleaner import config as cfg_mod

    monkeypatch.setenv("PC_CLEANER_HOME", str(tmp_path / "home"))
    fake_home = tmp_path / "home" / "pc_cleaner"
    fake_home.mkdir(parents=True, exist_ok=True)
    (fake_home / "config.json").write_text(
        json.dumps({"enable_history": False}), encoding="utf-8"
    )
    assert cfg_mod.load_config()["enable_history"] is False

    def fake_scan_all(specs, **kwargs):
        return _make_fake_categories(tmp_path)

    monkeypatch.setattr(scanner, "scan_all", fake_scan_all)
    monkeypatch.setattr(scanner, "recycle_bin_size", lambda: 0)
    monkeypatch.setattr(engine, "recycle_available", lambda: True)

    def fake_delete(targets, mode, on_progress=None, recycle_fallback=None,
                    shred=False, shred_passes=1, audit=None):
        for t in targets:
            if audit:
                audit(t.path, t.size, "recycle", 0)
        return {"deleted": len(targets), "failed": 0, "skipped": 0, "skipped_in_use": 0,
                "vanished": 0, "freed": 0, "recycled": sum(t.size for t in targets)}

    monkeypatch.setattr(engine, "delete_targets", fake_delete)
    state = WebState()
    srv, state = create_server(state, port=0)
    import threading

    thread = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        client = WebClient(state.port, state.token)
        client.state = state  # type: ignore[attr-defined]
        client.calls = {"delete": [], "bin": [], "restore": []}  # type: ignore[attr-defined]
        client.tmp = tmp_path  # type: ignore[attr-defined]
        scan = _start_scan(client)
        _s, _h, pv = _preview(client, scan)
        _s, _h, started = client.post("/api/clean", {"preview_id": pv["preview_id"]})
        job = client.wait_job(started["job_id"])
        assert job["status"] == "done"
        r = job["result"]
        assert r["history_recorded"] is False
        assert r["undoable"] is False
        assert r["session_id"] is None
        assert history.load_history() == []
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=3)


@pytest.mark.parametrize("bad_port", [-1, 65536, 70000])
def test_create_server_rejects_bad_port(bad_port):
    with pytest.raises(ValueError):
        create_server(port=bad_port)


def test_web_with_json_or_mcp_is_rejected(monkeypatch, capsys):
    """--web 与 --json / --mcp 冲突时明确报错退出(2)，不静默启动错误服务。"""
    from pc_cleaner import cli

    for extra in (["--json"], ["--mcp"]):
        with pytest.raises(SystemExit) as ei:
            cli.main(["--web", *extra])
        assert ei.value.code == 2
    capsys.readouterr()


def test_web_with_version_prints_version(capsys):
    from pc_cleaner import cli

    assert cli.main(["--web", "--version"]) == 0
    assert __version__ in capsys.readouterr().out


def test_web_admin_flag_relaunches_for_elevation(monkeypatch):
    """--web --admin 未提权时应先走 UAC 提权，而不是静默忽略 --admin。"""
    from pc_cleaner import cli

    calls = {}

    def fake_relaunch(argv):
        calls["argv"] = list(argv)
        return 0

    monkeypatch.setattr(cli, "is_admin", lambda: False)
    monkeypatch.setattr(cli, "_relaunch_as_admin", fake_relaunch)
    rc = cli.main(["--web", "--admin", "--no-browser"])
    assert rc == 0
    assert calls.get("argv") == ["--web", "--admin", "--no-browser"]


def test_web_admin_flag_no_relaunch_when_admin(monkeypatch):
    """已是管理员时不重复 UAC；直接进入 serve_web。"""
    from pc_cleaner import cli

    seen = {}

    def fake_serve(**kwargs):
        seen.update(kwargs)
        return 0

    monkeypatch.setattr(cli, "is_admin", lambda: True)
    monkeypatch.setattr(cli, "_relaunch_as_admin", lambda argv: pytest.fail("已是管理员不应再提权"))
    import pc_cleaner.web.server as ws

    monkeypatch.setattr(ws, "serve_web", fake_serve)
    rc = cli.main(["--web", "--admin", "--no-browser", "--web-port", "8989"])
    assert rc == 0
    assert seen.get("open_browser") is False
    assert seen.get("port") == 8989


# ---------------------------------------------------------------------------
# v0.10.1 回归（二）：安全/口径/一致性修复
# ---------------------------------------------------------------------------
def test_web_never_falls_back_to_permanent_delete(web, monkeypatch, tmp_path):
    """即使 config 开了 recycle_error_fallback，网页版也必须传 False。"""
    cfg_dir = web.tmp / "home" / "pc_cleaner"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "config.json").write_text(
        json.dumps({"recycle_error_fallback": True}), encoding="utf-8"
    )
    captured = {}
    real_fake = engine.delete_targets

    def recording_delete(targets, mode, **kwargs):
        captured["recycle_fallback"] = kwargs.get("recycle_fallback")
        return real_fake(targets, mode, **kwargs)

    monkeypatch.setattr(engine, "delete_targets", recording_delete)
    scan = _start_scan(web)
    _s, _h, pv = _preview(web, scan)
    assert pv["needs_acknowledge"] is False
    _s, _h, started = web.post("/api/clean", {"preview_id": pv["preview_id"]})
    job = web.wait_job(started["job_id"])
    assert job["status"] == "done"
    assert captured["recycle_fallback"] is False


def test_session_ids_unique_within_same_second():
    ids = [history.make_session(
        mode="recycle", deleted=1, failed=0, freed=0, categories=[], targets=[]
    )["session_id"] for _ in range(20)]
    assert len(set(ids)) == 20, "同一进程同一秒生成的 session_id 不得重复"


def _preview_combined(web, scan):
    return web.post("/api/preview", {
        "scan_id": scan["scan_id"], "selection": _safe_selection(scan),
        "mode": "recycle", "recycle_bin": True,
    })


def test_combined_targets_and_recycle_bin_not_undoable(web):
    """同时清理目标并清空回收站：刚移入的文件已被销毁，不能声称可撤销。"""
    scan = _start_scan(web)
    status, _h, pv = _preview_combined(web, scan)
    assert status == 200
    assert pv["needs_acknowledge"] is True
    status, _h, started = web.post(
        "/api/clean", {"preview_id": pv["preview_id"], "acknowledge": ACKNOWLEDGE_TEXT}
    )
    assert status == 200
    job = web.wait_job(started["job_id"])
    assert job["status"] == "done"
    r = job["result"]
    assert r["undoable"] is False
    assert r["history_recorded"] is True
    assert r["session_id"]
    _s, _h, hist = web.get("/api/history")
    row = hist["sessions"][0]
    assert row["session_id"] == r["session_id"]
    assert row["can_undo"] is False
    status, _h, payload = web.post("/api/undo", {"session_id": r["session_id"]})
    assert status == 400 and "无法恢复" in payload["error"]


def test_history_recorded_false_when_persist_silently_fails(web, monkeypatch):
    """append_session 静默失败（save_history 吞异常）时不得声称已记录/可撤销。"""
    def broken_append(session):
        return None  # 模拟写入被吞掉

    monkeypatch.setattr(history, "append_session", broken_append)
    scan = _start_scan(web)
    _s, _h, pv = _preview(web, scan)
    _s, _h, started = web.post("/api/clean", {"preview_id": pv["preview_id"]})
    job = web.wait_job(started["job_id"])
    assert job["status"] == "done"
    r = job["result"]
    assert r["history_recorded"] is False
    assert r["session_id"] is None
    assert r["undoable"] is False
    assert any("历史落盘" in e["text"] for e in job["events"])


def test_preview_rejects_conflicting_actions_on_same_path(web):
    """同一文件同时被 COMPACT 与 DELETE 选中（数据库压缩 vs 浏览器数据）→ 拒绝。"""
    same = str(web.tmp / "shared.sqlite")
    cats = [
        CategoryResult(key="database_compact", label="数据库压缩", risk="moderate", scanned=True,
                       targets=[Target(path=Path(same), kind=TargetKind.FILE, action=TargetAction.COMPACT,
                                       category="database_compact", size=10, file_count=1, label="压缩")]),
        CategoryResult(key="browser_data", label="浏览器数据", risk="risky", scanned=True,
                       targets=[Target(path=Path(same), kind=TargetKind.FILE, action=TargetAction.DELETE,
                                       category="browser_data", size=10, file_count=1, label="删除")]),
    ]
    with web.state.lock:
        snap = web.state.add_scan(cats, deep=False, duration=0.0)
    selection = [
        {"category": "database_compact", "paths": [same]},
        {"category": "browser_data", "paths": [same]},
    ]
    status, _h, payload = web.post("/api/preview", {
        "scan_id": snap.id, "selection": selection, "mode": "recycle",
    })
    assert status == 400
    assert "不同动作" in payload["error"] or "不同分类" in payload["error"]


def test_preview_mode_strict_types(web):
    scan = _start_scan(web)
    for bad in ([], {}, 1, True):
        status, _h, payload = web.post("/api/preview", {
            "scan_id": scan["scan_id"], "selection": _safe_selection(scan), "mode": bad,
        })
        assert status == 400, f"mode={bad!r} 应被拒绝"


def test_non_ascii_token_query_is_403_not_500(web):
    status, _h, body = web.get("/?token=%E4%B8%AD%E6%96%87", cookie=None)
    assert status == 403
    assert isinstance(body, bytes)
    # 非 ASCII 令牌（percent-encoded 后 parse_qs 会解成中文）绝不能触发 compare_digest 的 TypeError → 500
    status, _h, _b = web.get("/?token=%FF%FE", cookie=None)
    assert status == 403


def test_surrogate_path_serializes_without_500(web):
    """Windows 允许孤立代理码元文件名；JSON 编码不得 500。"""
    weird = str(web.tmp / "bad\udcffname.tmp")
    cats = [
        CategoryResult(key="system_temp", label="系统临时文件", risk="safe", scanned=True,
                       targets=[Target(path=Path(weird), kind=TargetKind.FILE, action=TargetAction.DELETE,
                                       category="system_temp", size=1, file_count=1, label="坏名字")]),
    ]
    with web.state.lock:
        snap = web.state.add_scan(cats, deep=False, duration=0.0)
    status, _h, _none = web.get("/api/jobs/none")  # sanity: server alive
    assert status == 404
    status, _h, payload = web.post("/api/preview", {
        "scan_id": snap.id,
        "selection": [{"category": "system_temp", "paths": [weird]}],
        "mode": "recycle",
    })
    assert status == 200 and payload["ok"] is True
    assert payload["items"][0]["path"] == weird


def test_job_eviction_keeps_running_jobs():
    st = WebState()
    with st.lock:
        first = st.new_job("scan")
        first.status = "running"
        st.jobs[first.id] = first
        for _ in range(webserver.MAX_JOBS):
            j = st.new_job("scan")
            j.status = "done"
        # 运行中的任务不得被淘汰
        assert first.id in st.jobs, "运行中的任务被淘汰会导致结果丢失"


def test_running_tasks_detection():
    st = WebState()
    assert st.has_running_tasks() is False
    with st.lock:
        j = st.new_job("clean")
    assert st.has_running_tasks() is True
    with st.lock:
        j.status = "done"
    assert st.has_running_tasks() is False
    with st.lock:
        st.new_job("scan")
    assert st.has_running_tasks() is False, "扫描不算需要等待的写任务"


def test_previews_are_capped(web):
    import time as _time

    st = web.state
    with st.lock:
        for i in range(webserver.MAX_PREVIEWS):
            p = webserver.PendingPreview(
                id=f"old{i}", created=_time.time() - 100 + i, expires=_time.time() + 300,
                mode="recycle", recycle_bin=False, categories=[], targets=[],
                dangerous=[], total_bytes=0, needs_acknowledge=False,
            )
            st.previews[p.id] = p
    scan = _start_scan(web)
    _s, _h, pv = _preview(web, scan)
    with st.lock:
        assert len(st.previews) == webserver.MAX_PREVIEWS
        assert pv["preview_id"] in st.previews
        assert "old0" not in st.previews, "超过上限应淘汰最旧的预览"


def test_compact_only_result_and_history_mode(web, monkeypatch):
    """database_compact 仅压缩不删数据：结果/历史应为 compact 口径，不得显示回收站。"""
    db = web.tmp / "history.sqlite"
    db.write_bytes(b"x")
    cats = [
        CategoryResult(key="database_compact", label="数据库压缩", risk="moderate", scanned=True,
                       targets=[Target(path=db, kind=TargetKind.FILE, action=TargetAction.COMPACT,
                                       category="database_compact", size=100, file_count=1, label="压缩")]),
    ]
    with web.state.lock:
        snap = web.state.add_scan(cats, deep=False, duration=0.0)

    def fake_compact_delete(targets, mode, on_progress=None, recycle_fallback=None,
                            shred=False, shred_passes=1, audit=None):
        for t in targets:
            if audit:
                audit(t.path, t.size, "compact", 123)
        return {"deleted": len(targets), "failed": 0, "skipped": 0, "skipped_in_use": 0,
                "vanished": 0, "freed": 123, "recycled": 0}

    monkeypatch.setattr(engine, "delete_targets", fake_compact_delete)
    status, _h, pv = web.post("/api/preview", {
        "scan_id": snap.id,
        "selection": [{"category": "database_compact", "paths": [str(db)]}],
        "mode": "recycle",
    })
    assert status == 200
    _s, _h, started = web.post("/api/clean", {"preview_id": pv["preview_id"]})
    job = web.wait_job(started["job_id"])
    assert job["status"] == "done", job
    r = job["result"]
    assert r["compact_only"] is True
    assert r["mode"] == "compact"
    assert r["compacted"] == 1
    assert r["freed_bytes"] == 123
    assert r["recycled_bytes"] == 0
    assert r["undoable"] is False
    sessions = history.load_history()
    assert sessions[-1]["mode"] == "compact"
    _s, _h, hist = web.get("/api/history")
    assert hist["sessions"][0]["can_undo"] is False


def test_mixed_compact_and_failed_delete_is_not_compact_only(web, monkeypatch):
    """混合批次：压缩成功 + 普通删除失败 → 不得误判为“仅压缩”。"""
    db = web.tmp / "mixed.sqlite"
    db.write_bytes(b"x")
    f = web.tmp / "busy.tmp"
    f.write_bytes(b"y")
    cats = [
        CategoryResult(key="database_compact", label="数据库压缩", risk="moderate", scanned=True,
                       targets=[Target(path=db, kind=TargetKind.FILE, action=TargetAction.COMPACT,
                                       category="database_compact", size=100, file_count=1, label="压缩")]),
        CategoryResult(key="system_temp", label="系统临时文件", risk="safe", scanned=True,
                       targets=[Target(path=f, kind=TargetKind.FILE, action=TargetAction.DELETE,
                                       category="system_temp", size=10, file_count=1, label="删除")]),
    ]
    with web.state.lock:
        snap = web.state.add_scan(cats, deep=False, duration=0.0)

    def fake_mixed_delete(targets, mode, on_progress=None, recycle_fallback=None,
                          shred=False, shred_passes=1, audit=None):
        if audit:
            audit(db, 100, "compact", 42)
            audit(f, 0, "failed", 0)
        return {"deleted": 1, "failed": 1, "skipped": 0, "skipped_in_use": 0,
                "vanished": 0, "freed": 42, "recycled": 0}

    monkeypatch.setattr(engine, "delete_targets", fake_mixed_delete)
    selection = [
        {"category": "database_compact", "paths": [str(db)]},
        {"category": "system_temp", "paths": [str(f)]},
    ]
    status, _h, pv = web.post("/api/preview", {
        "scan_id": snap.id, "selection": selection, "mode": "recycle",
    })
    assert status == 200, pv
    _s, _h, started = web.post("/api/clean", {"preview_id": pv["preview_id"]})
    job = web.wait_job(started["job_id"])
    assert job["status"] == "done"
    r = job["result"]
    assert r["compact_only"] is False
    assert r["mode"] == "recycle"
    assert r["compacted"] == 1
    assert r["failed"] == 1
    assert r["deleted"] == 1
    assert history.load_history()[-1]["mode"] == "recycle"


def test_all_compact_failed_is_still_compact_mode(web, monkeypatch):
    """全部压缩失败：请求只有压缩目标 → 仍应是 compact 口径，而不是回收站 0 B。"""
    db = web.tmp / "fail.sqlite"
    db.write_bytes(b"x")
    cats = [
        CategoryResult(key="database_compact", label="数据库压缩", risk="moderate", scanned=True,
                       targets=[Target(path=db, kind=TargetKind.FILE, action=TargetAction.COMPACT,
                                       category="database_compact", size=100, file_count=1, label="压缩")]),
    ]
    with web.state.lock:
        snap = web.state.add_scan(cats, deep=False, duration=0.0)

    def fake_fail_delete(targets, mode, on_progress=None, recycle_fallback=None,
                         shred=False, shred_passes=1, audit=None):
        for t in targets:
            if audit:
                audit(t.path, 0, "failed", 0)
        return {"deleted": 0, "failed": len(targets), "skipped": 0, "skipped_in_use": 0,
                "vanished": 0, "freed": 0, "recycled": 0}

    monkeypatch.setattr(engine, "delete_targets", fake_fail_delete)
    _s, _h, pv = web.post("/api/preview", {
        "scan_id": snap.id,
        "selection": [{"category": "database_compact", "paths": [str(db)]}],
        "mode": "recycle",
    })
    _s, _h, started = web.post("/api/clean", {"preview_id": pv["preview_id"]})
    job = web.wait_job(started["job_id"])
    r = job["result"]
    assert r["compact_only"] is True
    assert r["mode"] == "compact"
    assert r["compacted"] == 0
    assert r["failed"] == 1
    assert r["deleted"] == 0


def test_origin_without_port_allowed_for_port_80(web):
    """端口 80 时浏览器 Origin 省略默认端口，同源 POST 不能被误拒。"""
    old_port = web.state.port
    try:
        web.state.port = 80
        status, _h, payload = web.post(
            "/api/scan", {"deep": False},
            host="127.0.0.1:80", headers={"Origin": "http://127.0.0.1"},
        )
        web.state.port = old_port  # 任务已启动，后续轮询用真实端口
        assert status == 200 and payload["ok"] is True
        web.wait_job(payload["job_id"])
        web.state.port = 80
        status2, _h2, _p2 = web.post(
            "/api/scan", {"deep": False},
            host="127.0.0.1:80", headers={"Origin": "http://evil.example"},
        )
        assert status2 == 403
    finally:
        web.state.port = old_port


def test_scan_concurrency_cap(web):
    """同时运行的扫描任务超过 2 个时拒绝新的扫描请求。"""
    with web.state.lock:
        a = web.state.new_job("scan")
        b = web.state.new_job("scan")
    try:
        status, _h, payload = web.post("/api/scan", {"deep": False})
        assert status == 429
        assert "扫描任务过多" in payload["error"]
    finally:
        with web.state.lock:
            a.status = "done"
            b.status = "done"


def test_undo_last_rejects_session_that_emptied_recycle_bin(monkeypatch, capsys):
    from pc_cleaner import commands

    session = {
        "session_id": "s-mix", "ts": "2026-12-24 20:00:00", "mode": "recycle",
        "categories": ["system_temp", "recycle_bin"],
        "targets": [{"path": "C:/tmp/a.bin", "size": 1, "action": "delete"}],
    }
    monkeypatch.setattr(commands, "load_history", lambda: [session])
    rc = commands._cmd_undo_last()
    assert rc == 1
    assert "回收站" in capsys.readouterr().out


def test_mcp_undo_rejects_session_that_emptied_recycle_bin(monkeypatch):
    from pc_cleaner import mcp

    session = {
        "session_id": "s-mix", "ts": "2026-12-24 20:00:00", "mode": "recycle",
        "categories": ["system_temp", "recycle_bin"],
        "targets": [{"path": "C:/tmp/a.bin", "size": 1, "action": "delete"}],
    }
    monkeypatch.setattr(mcp, "load_history", lambda: [session])
    payload = mcp._tool_undo({"session_id": "s-mix"}, allow_delete=True)
    assert payload["ok"] is False
    assert "回收站" in payload["error"]
