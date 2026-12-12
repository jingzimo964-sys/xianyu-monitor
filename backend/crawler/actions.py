"""自动动作接口（未实现）。

开源骨架不包含下单、砍价、发起会话等真实操作，仅返回统一结构的结果对象，
保证上层业务与前端能正常展示"能力未接入"。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from core.logging_config import get_logger

logger = get_logger("crawler")

ActionType = Literal["bargain", "quick_ask", "lock", "open_chat"]

UNAVAILABLE_STATUS = "adapter_unavailable"
UNAVAILABLE_MESSAGE = "自动动作适配层未接入，请实现 crawler.actions"


@dataclass
class ActionResult:
    success: bool
    action_type: ActionType
    item_id: str
    message: str
    status: str
    detail: str = ""
    target_url: str = ""
    mobile_target_url: str = ""

    def __bool__(self) -> bool:
        return self.success


def _unavailable(action_type: ActionType, item_id: str) -> ActionResult:
    logger.warning("adapter_not_implemented action=%s item_id=%s", action_type, item_id)
    return ActionResult(
        success=False,
        action_type=action_type,
        item_id=item_id,
        message=UNAVAILABLE_MESSAGE,
        status=UNAVAILABLE_STATUS,
    )


async def auto_bargain(item_id: str, message: str) -> ActionResult:
    return _unavailable("bargain", item_id)


async def quick_ask_via_im(item_id: str, message: str) -> ActionResult:
    return _unavailable("quick_ask", item_id)


async def open_chat_page(item_id: str) -> ActionResult:
    return _unavailable("open_chat", item_id)


async def auto_lock_order(item_id: str) -> ActionResult:
    return _unavailable("lock", item_id)
