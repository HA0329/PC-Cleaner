"""PC Cleaner 本地网页版（v0.10.0）。

零第三方依赖的本地 Web 控制台：
    python -m pc_cleaner --web
或双击 ``pc_cleaner_web.bat``。
"""

from .server import (
    ACKNOWLEDGE_TEXT,
    DEFAULT_PORT,
    HOST,
    WebHTTPServer,
    WebState,
    create_server,
    serve_web,
)

__all__ = [
    "ACKNOWLEDGE_TEXT",
    "DEFAULT_PORT",
    "HOST",
    "WebHTTPServer",
    "WebState",
    "create_server",
    "serve_web",
]
