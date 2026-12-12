"""结果页解析与搜索接口（未实现）。

开源骨架不包含平台页面结构、接口签名等采集实现，仅保留业务层依赖的函数签名。
部署方需在此实现 search_items，并在解析时按需使用下方两个通用判断函数。
"""

from __future__ import annotations

from typing import Any

from core.logging_config import get_logger

logger = get_logger("crawler")

SEARCH_PAGE_COUNT = 1


class SearchRiskControlError(RuntimeError):
    """搜索过程中命中风控/验证页时抛出，由上层决定是否暂停任务。"""


def _is_placeholder_image_url(url: str | None) -> bool:
    """判断是否为占位图。骨架实现一律返回 False，交由部署方补充规则。"""
    return False


def _looks_like_masked_seller_name(value: str | None) -> bool:
    """判断卖家名是否为脱敏展示。骨架实现一律返回 False。"""
    return False


async def search_items(
    keyword: str,
    min_price: float | None = None,
    max_price: float | None = None,
    *,
    page_count: int = SEARCH_PAGE_COUNT,
) -> list[dict[str, Any]]:
    """按关键词搜索商品，返回统一结构的商品列表。

    骨架实现返回空列表，因此监控任务可正常调度但不会产生数据。
    """
    logger.warning(
        "adapter_not_implemented action=search_items keyword=%s min_price=%s max_price=%s page_count=%s",
        keyword,
        min_price,
        max_price,
        page_count,
    )
    return []
