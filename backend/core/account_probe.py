"""账号探测接口（未实现）。

开源骨架不包含真实页面探测逻辑，仅返回"未接入"结果，
供账号列表与健康检查接口正常返回，不影响其他模块。
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

import models

UNAVAILABLE_MESSAGE = "账号探测适配层未接入，请实现 core.account_probe"


@dataclass
class AccountProbeResult:
    status: str
    risk_level: str
    message: str
    url: str = ""
    matched_marker: str = ""

    def as_dict(self) -> dict[str, str]:
        return {
            "status": self.status,
            "riskLevel": self.risk_level,
            "message": self.message,
            "url": self.url,
            "matchedMarker": self.matched_marker,
        }


async def probe_account_web_health(
    account: models.Account,
    *,
    search_keyword: str | None = None,
) -> AccountProbeResult:
    return AccountProbeResult(
        status="unknown",
        risk_level="unknown",
        message=UNAVAILABLE_MESSAGE,
    )


async def refresh_account_web_health(db: Session, account: models.Account) -> AccountProbeResult:
    return await probe_account_web_health(account)
