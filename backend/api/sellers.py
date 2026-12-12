from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from api.serializers import serialize_datetime
from core.colleague_seller_logic import (
    COLLEAGUE_SOURCE_MANUAL,
    get_colleague_seller_names,
    normalize_colleague_seller_name,
)
from database import get_db
import models

router = APIRouter()

MAX_PAGE_SIZE = 100


def _get_item_activity_at(item: models.Item) -> datetime | None:
    return item.first_seen_at or item.created_at or item.updated_at


def _serialize_recent_item(item: models.Item) -> dict:
    display_media_url = item.videoCoverUrl or item.imageUrl or ""
    return {
        "id": item.id,
        "title": item.title,
        "price": item.price,
        "keyword": item.keyword,
        "publishTime": item.publishTime,
        "url": item.url,
        "imageUrl": item.imageUrl,
        "videoCoverUrl": item.videoCoverUrl,
        "mediaType": item.mediaType,
        "displayMediaUrl": display_media_url,
        "firstSeenAt": serialize_datetime(item.first_seen_at),
        "updatedAt": serialize_datetime(item.updated_at),
    }


def _count_items_for_seller(db: Session, normalized_name: str) -> int:
    if not normalized_name:
        return 0

    seller_rows = db.query(models.Item.seller_name).all()
    return sum(
        1
        for (seller_name,) in seller_rows
        if normalize_colleague_seller_name(seller_name) == normalized_name
    )


class UpdateSellerStatusPayload(BaseModel):
    sellerName: str
    itemCount: int | None = None


@router.get("")
@router.get("/")
def get_sellers(
    keyword: str | None = None,
    status: str = "all",
    item_count_min: int | None = None,
    item_count_max: int | None = None,
    active_range: str = "all",
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
):
    page = max(page, 1)
    page_size = min(max(page_size, 1), MAX_PAGE_SIZE)

    query = db.query(models.Item).order_by(
        func.coalesce(models.Item.first_seen_at, models.Item.created_at, models.Item.updated_at).desc()
    )

    if keyword:
        query = query.filter(models.Item.seller_name.contains(keyword.strip()))

    active_range_map = {
        "1h": 60 * 60,
        "24h": 24 * 60 * 60,
        "3d": 3 * 24 * 60 * 60,
        "7d": 7 * 24 * 60 * 60,
    }
    if active_range in active_range_map:
        seconds = active_range_map[active_range]
        since = datetime.now(UTC).timestamp() - seconds
        active_since = datetime.fromtimestamp(since, tz=UTC)
        query = query.filter(
            func.coalesce(models.Item.first_seen_at, models.Item.created_at, models.Item.updated_at) >= active_since
        )

    items = query.all()
    colleague_seller_names = get_colleague_seller_names(
        db,
        [item.seller_name for item in items],
    )

    sellers_map: dict[str, dict] = {}
    for item in items:
        normalized_name = normalize_colleague_seller_name(item.seller_name)
        if not normalized_name:
            continue

        entry = sellers_map.get(normalized_name)
        if entry is None:
            activity_at = _get_item_activity_at(item)
            entry = {
                "sellerName": normalized_name,
                "isColleague": normalized_name in colleague_seller_names,
                "itemCount": 0,
                "latestKeyword": item.keyword or "无",
                "latestPublishTime": item.publishTime,
                "latestActivityAt": activity_at,
                "updatedAt": item.updated_at or activity_at,
                "recentItems": [],
            }
            sellers_map[normalized_name] = entry

        entry["itemCount"] += 1
        if len(entry["recentItems"]) < 3:
            entry["recentItems"].append(_serialize_recent_item(item))

    sellers = list(sellers_map.values())

    if status == "colleague":
        sellers = [seller for seller in sellers if seller["isColleague"]]
    elif status == "personal":
        sellers = [seller for seller in sellers if not seller["isColleague"]]

    if item_count_min is not None:
        sellers = [seller for seller in sellers if seller["itemCount"] >= item_count_min]
    if item_count_max is not None:
        sellers = [seller for seller in sellers if seller["itemCount"] <= item_count_max]

    sellers.sort(
        key=lambda seller: (
            seller["latestActivityAt"] or datetime.fromtimestamp(0, tz=UTC),
            seller["sellerName"],
        ),
        reverse=True,
    )

    total = len(sellers)
    colleague_total = sum(1 for seller in sellers if seller["isColleague"])
    start = (page - 1) * page_size
    rows = sellers[start : start + page_size]

    return {
        "items": [
            {
                **seller,
                "latestActivityAt": serialize_datetime(seller["latestActivityAt"]),
                "updatedAt": serialize_datetime(seller["updatedAt"]),
            }
            for seller in rows
        ],
        "total": total,
        "page": page,
        "pageSize": page_size,
        "stats": {
            "total": total,
            "colleague": colleague_total,
            "personal": total - colleague_total,
        },
    }


@router.post("/mark-colleague")
def mark_colleague_seller(payload: UpdateSellerStatusPayload, db: Session = Depends(get_db)):
    normalized_name = normalize_colleague_seller_name(payload.sellerName)
    if not normalized_name:
        raise HTTPException(status_code=400, detail="卖家昵称不能为空")

    now = datetime.now(UTC)
    reported_item_count = max(int(payload.itemCount or 0), 0)
    item_count = max(reported_item_count, 1)
    if reported_item_count <= 0:
        item_count = max(_count_items_for_seller(db, normalized_name), 1)
    existing = (
        db.query(models.ColleagueSeller)
        .filter(models.ColleagueSeller.seller_name == normalized_name)
        .first()
    )

    if existing:
        existing.item_count = max(int(existing.item_count or 0), int(item_count))
        existing.source = COLLEAGUE_SOURCE_MANUAL
        existing.updated_at = now
    else:
        db.add(
            models.ColleagueSeller(
                seller_name=normalized_name,
                item_count=item_count,
                source=COLLEAGUE_SOURCE_MANUAL,
                created_at=now,
                updated_at=now,
            )
        )

    db.commit()
    return {
        "status": "success",
        "message": f"已将卖家“{normalized_name}”标记为同行",
        "data": {"sellerName": normalized_name, "itemCount": item_count},
    }


@router.post("/unmark-colleague")
def unmark_colleague_seller(payload: UpdateSellerStatusPayload, db: Session = Depends(get_db)):
    normalized_name = normalize_colleague_seller_name(payload.sellerName)
    if not normalized_name:
        raise HTTPException(status_code=400, detail="卖家昵称不能为空")

    existing = (
        db.query(models.ColleagueSeller)
        .filter(models.ColleagueSeller.seller_name == normalized_name)
        .first()
    )
    if existing:
        db.delete(existing)
        db.commit()

    return {
        "status": "success",
        "message": f"已取消卖家“{normalized_name}”的同行标记",
        "data": {"sellerName": normalized_name},
    }
