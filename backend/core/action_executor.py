"""商品动作执行接口（未实现）。

开源骨架只保留动作编排的返回结构，真实执行需部署方接入 crawler.actions。
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from core.logging_config import get_logger

logger = get_logger("action_executor")

UNAVAILABLE_STATUS = "adapter_unavailable"
UNAVAILABLE_MESSAGE = "自动动作适配层未接入，请实现 core.action_executor"


@dataclass
class ItemActionExecution:
    success: bool
    action_type: str
    item_id: str
    status: str
    message: str
    detail: str = ""
    keyword: str = ""
    target_url: str = ""
    mobile_target_url: str = ""


async def execute_item_action(
    db: Session,
    item_id: str,
    action_type: str,
    *,
    source: str = "manual",
    custom_message: str | None = None,
) -> ItemActionExecution:
    logger.warning(
        "adapter_not_implemented action=execute_item_action item_id=%s action_type=%s source=%s",
        item_id,
        action_type,
        source,
    )
    return ItemActionExecution(
        success=False,
        action_type=action_type,
        item_id=item_id,
        status=UNAVAILABLE_STATUS,
        message=UNAVAILABLE_MESSAGE,
    )
