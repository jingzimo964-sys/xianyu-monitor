from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter

from core.logging_config import LOG_DIR

router = APIRouter()

ALLOWED_LOGS = {
    "app": "app.log",
    "api": "api.log",
    "crawler": "crawler.log",
    "monitor": "monitor.log",
    "feishu": "feishu.log",
}


def _tail_lines(path: Path, limit: int) -> list[str]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return lines[-limit:]


@router.get("")
@router.get("/")
def get_logs(name: str = "monitor", limit: int = 100):
    safe_limit = min(max(limit, 1), 500)
    filename = ALLOWED_LOGS.get(name, ALLOWED_LOGS["monitor"])
    return {
        "name": name if name in ALLOWED_LOGS else "monitor",
        "file": str(LOG_DIR / filename),
        "lines": _tail_lines(LOG_DIR / filename, safe_limit),
    }
