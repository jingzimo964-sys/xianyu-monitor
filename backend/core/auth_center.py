"""登录中心接口（未实现）。

开源骨架不提供扫码登录实现。部署方需在此实现：
- 打开登录窗口并等待用户完成登录
- 登录成功后落地存储态并写入账号表
- 会话状态机（pending / running / success / failed / cancelled）
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from core.logging_config import get_logger

logger = get_logger("auth_center")

UNAVAILABLE_MESSAGE = "登录适配层未接入，请实现 core.auth_center"


def _serialize_datetime(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


@dataclass
class LoginSession:
    session_id: str
    account_name: str
    activate_after_login: bool
    target_account_id: int | None = None
    status: str = "failed"
    message: str = UNAVAILABLE_MESSAGE
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = field(default_factory=lambda: datetime.now(UTC))
    account_id: int | None = None
    opened_url: str = ""
    error: str | None = UNAVAILABLE_MESSAGE


class AuthCenterService:
    """登录服务占位实现：会话不做任何真实操作，直接返回失败态。"""

    def __init__(self) -> None:
        self._sessions: dict[str, LoginSession] = {}

    async def startup(self) -> None:
        logger.warning("adapter_not_implemented action=auth_center_startup")

    async def shutdown(self) -> None:
        self._sessions.clear()

    def create_login_session(
        self,
        account_name: str,
        activate_after_login: bool,
        target_account_id: int | None = None,
    ) -> dict[str, Any]:
        session = LoginSession(
            session_id=str(uuid.uuid4()),
            account_name=(account_name or "").strip() or "默认账号",
            activate_after_login=activate_after_login,
            target_account_id=target_account_id,
        )
        self._sessions[session.session_id] = session
        logger.warning("adapter_not_implemented action=create_login_session")
        return self.serialize_login_session(session)

    async def cancel_login_session(self, session_id: str) -> dict[str, Any] | None:
        session = self._sessions.get(session_id)
        if not session:
            return None
        session.status = "cancelled"
        session.message = "登录会话已取消"
        session.updated_at = datetime.now(UTC)
        session.completed_at = datetime.now(UTC)
        return self.serialize_login_session(session)

    def get_login_session(self, session_id: str) -> dict[str, Any] | None:
        session = self._sessions.get(session_id)
        return self.serialize_login_session(session) if session else None

    def serialize_login_session(self, session: LoginSession) -> dict[str, Any]:
        return {
            "sessionId": session.session_id,
            "accountName": session.account_name,
            "activateAfterLogin": session.activate_after_login,
            "status": session.status,
            "message": session.message,
            "accountId": session.account_id,
            "openedUrl": session.opened_url,
            "error": session.error,
            "createdAt": _serialize_datetime(session.created_at),
            "updatedAt": _serialize_datetime(session.updated_at),
            "completedAt": _serialize_datetime(session.completed_at),
        }


auth_center_service = AuthCenterService()
