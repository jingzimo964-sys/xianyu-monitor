from __future__ import annotations

import re
from datetime import UTC, datetime, time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.colleague_seller_logic import get_colleague_seller_names, normalize_colleague_seller_name
from core.item_profile_logic import (
    bootstrap_sample_item_profiles,
    delete_items_with_relations,
    reparse_item_profile_by_id,
    serialize_item_profile,
)
from database import get_db
import models

router = APIRouter()

MAX_PAGE_SIZE = 100


def _normalize_model_no_search(value: str | None) -> str:
    return re.sub(r"[^0-9a-zA-Z]+", "", (value or "")).lower()


def _normalize_canonical_model_key(value: str | None) -> str:
    return re.sub(r"[^0-9a-zA-Z]+", "", (value or "")).upper()


class BatchDeleteItemProfilesPayload(BaseModel):
    item_ids: list[str]


class BootstrapItemProfilesPayload(BaseModel):
    limit: int = 3


@router.get("")
@router.get("/")
def get_item_profiles(
    brand: str | None = None,
    series: str | None = None,
    model_no: str | None = None,
    canonical_model_key: str | None = None,
    publish_range_filter: str = "all",
    colleague_filter: str = "all",
    price_min: float | None = None,
    price_max: float | None = None,
    parse_status: str = "all",
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
):
    page = max(page, 1)
    page_size = min(max(page_size, 1), MAX_PAGE_SIZE)

    query = (
        db.query(models.Item, models.ItemProfile)
        .outerjoin(models.ItemProfile, models.ItemProfile.item_id == models.Item.id)
    )

    if brand:
        query = query.filter(models.ItemProfile.brand.contains(brand.strip()))
    if series:
        query = query.filter(models.ItemProfile.series.contains(series.strip()))

    colleague_seller_subquery = select(models.ColleagueSeller.seller_name)
    if colleague_filter == "only":
        query = query.filter(
            func.trim(func.coalesce(models.Item.seller_name, "")).in_(colleague_seller_subquery)
        )
    elif colleague_filter == "exclude":
        query = query.filter(
            ~func.trim(func.coalesce(models.Item.seller_name, "")).in_(colleague_seller_subquery)
        )

    if price_min is not None:
        query = query.filter(models.Item.price >= price_min)
    if price_max is not None:
        query = query.filter(models.Item.price <= price_max)

    if parse_status != "all":
        normalized_status = "pending" if parse_status == "missing" else parse_status
        query = query.filter(func.coalesce(models.ItemProfile.parse_status, "pending") == normalized_status)

    publish_range_map = {
        "1h": 60 * 60,
        "6h": 6 * 60 * 60,
        "24h": 24 * 60 * 60,
        "3d": 3 * 24 * 60 * 60,
        "7d": 7 * 24 * 60 * 60,
    }
    if publish_range_filter in publish_range_map:
        seconds = publish_range_map[publish_range_filter]
        since = datetime.now(UTC).timestamp() - seconds
        published_since = datetime.fromtimestamp(since, tz=UTC)
        query = query.filter(
            func.coalesce(models.Item.first_seen_at, models.Item.created_at, models.Item.updated_at) >= published_since
        )

    ordered_query = query.order_by(
        func.coalesce(models.Item.first_seen_at, models.Item.created_at, models.Item.updated_at).desc()
    )
    normalized_model_no = _normalize_model_no_search(model_no) if model_no else ""
    normalized_canonical_model_key = _normalize_canonical_model_key(canonical_model_key) if canonical_model_key else ""
    if normalized_model_no or normalized_canonical_model_key:
        all_rows = ordered_query.all()
        filtered_rows = [
            (item, profile)
            for item, profile in all_rows
            if (
                (not normalized_model_no or normalized_model_no in _normalize_model_no_search(profile.model_no if profile else ""))
                and (
                    not normalized_canonical_model_key
                    or normalized_canonical_model_key == _normalize_canonical_model_key(profile.model_no if profile else "")
                )
            )
        ]
        total = len(filtered_rows)
        start = (page - 1) * page_size
        rows = filtered_rows[start : start + page_size]
    else:
        total = query.count()
        rows = ordered_query.offset((page - 1) * page_size).limit(page_size).all()

    status_summary_query = (
        db.query(
            func.coalesce(models.ItemProfile.parse_status, "pending").label("status"),
            func.count(models.Item.id),
        )
        .select_from(models.Item)
        .outerjoin(models.ItemProfile, models.ItemProfile.item_id == models.Item.id)
        .group_by(func.coalesce(models.ItemProfile.parse_status, "pending"))
        .all()
    )
    status_summary = {status: count for status, count in status_summary_query}

    today_start = datetime.combine(datetime.now(UTC).date(), time.min, tzinfo=UTC)
    total_today = (
        db.query(func.count(models.Item.id))
        .filter(func.coalesce(models.Item.first_seen_at, models.Item.created_at) >= today_start)
        .scalar()
        or 0
    )
    colleague_seller_names = get_colleague_seller_names(
        db,
        [item.seller_name for item, _profile in rows],
    )
    serialized_items = []
    for item, profile in rows:
        serialized = serialize_item_profile(item, profile)
        serialized["isColleague"] = (
            normalize_colleague_seller_name(item.seller_name) in colleague_seller_names
        )
        serialized_items.append(serialized)

    return {
        "items": serialized_items,
        "total": total,
        "page": page,
        "pageSize": page_size,
        "stats": {
            "totalToday": total_today,
            "pending": status_summary.get("pending", 0),
            "processing": status_summary.get("processing", 0),
            "done": status_summary.get("done", 0),
            "failed": status_summary.get("failed", 0),
        },
    }


@router.post("/bootstrap-samples")
def bootstrap_item_profiles(payload: BootstrapItemProfilesPayload, db: Session = Depends(get_db)):
    limit = min(max(payload.limit, 1), 10)
    results = bootstrap_sample_item_profiles(db, limit=limit)
    if not results:
        raise HTTPException(status_code=404, detail="暂无可用于生成测试解析样例的商品")

    return {
        "status": "success",
        "message": f"已生成 {len(results)} 条商品详情解析样例",
        "data": {
            "count": len(results),
            "items": results,
        },
    }


@router.post("/batch-delete")
def batch_delete_item_profiles(payload: BatchDeleteItemProfilesPayload, db: Session = Depends(get_db)):
    item_ids = [item_id for item_id in payload.item_ids if item_id]
    if not item_ids:
        raise HTTPException(status_code=400, detail="请选择要删除的商品")

    deleted_count, existing_ids = delete_items_with_relations(db, item_ids)
    if not existing_ids:
        raise HTTPException(status_code=404, detail="选中的商品不存在或已删除")

    return {
        "status": "success",
        "message": f"已删除 {deleted_count} 条商品详情",
        "data": {"count": deleted_count, "itemIds": existing_ids},
    }


@router.post("/{item_id}/reparse")
def reparse_item_profile(item_id: str, db: Session = Depends(get_db)):
    try:
        data = reparse_item_profile_by_id(db, item_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"再次解析失败：{exc}") from exc

    return {
        "status": "success",
        "message": "已提交再次解析，规则结果已更新，AI 正在后台补全",
        "data": data,
    }


@router.delete("/{item_id}")
def delete_item_profile(item_id: str, db: Session = Depends(get_db)):
    deleted_count, existing_ids = delete_items_with_relations(db, [item_id])
    if not existing_ids:
        raise HTTPException(status_code=404, detail="商品不存在或已删除")

    return {
        "status": "success",
        "message": "商品详情已删除",
        "data": {"id": item_id, "count": deleted_count},
    }
