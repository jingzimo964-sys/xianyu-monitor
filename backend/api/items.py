from fastapi import APIRouter, Depends, HTTPException
from datetime import UTC, datetime, time
from pydantic import BaseModel
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session
from api.serializers import serialize_datetime
from core.item_profile_logic import delete_items_with_relations
from database import get_db
from core.item_pipeline import refresh_items_from_rules, serialize_item
from core.notifier import resend_item_to_feishu
import models

router = APIRouter()

MAX_PAGE_SIZE = 100


class BatchDeleteItemsPayload(BaseModel):
    item_ids: list[str]


class BatchPushItemsPayload(BaseModel):
    item_ids: list[str]


@router.get("")
@router.get("/")
async def get_items(
    keyword: str | None = None,
    refresh: bool = True,
    page: int = 1,
    page_size: int = 20,
    score_filter: str = "all",
    publish_range_filter: str = "all",
    image_filter: str = "all",
    status_filter: str = "all",
    sort_by: str = "latest",
    db: Session = Depends(get_db),
):
    """
    获取监控到的商品列表
    """
    if keyword:
        rules = db.query(models.MonitoringRule).filter(
            models.MonitoringRule.keyword == keyword,
            models.MonitoringRule.is_active.is_(True),
        ).all()
        if not rules:
            rules = [
                models.MonitoringRule(
                    keyword=keyword,
                    min_price=0,
                    max_price=None,
                    exclude_words="",
                    auto_bargain=False,
                    auto_lock=False,
                    is_active=True,
                )
            ]
    else:
        rules = db.query(models.MonitoringRule).filter(models.MonitoringRule.is_active.is_(True)).all()

    if refresh and rules:
        await refresh_items_from_rules(db, rules, use_ai=False, create_hit_log=False)

    page = max(page, 1)
    page_size = min(max(page_size, 1), MAX_PAGE_SIZE)

    query = db.query(models.Item)
    if keyword:
        query = query.filter(models.Item.keyword.contains(keyword))

    if score_filter == "90+":
        query = query.filter(models.Item.ai_score >= 90)
    elif score_filter == "70+":
        query = query.filter(models.Item.ai_score >= 70)
    elif score_filter == "50+":
        query = query.filter(models.Item.ai_score >= 50)
    elif score_filter == "0-49":
        query = query.filter(models.Item.ai_score < 50)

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

    if image_filter == "has-image":
        query = query.filter(
            or_(
                and_(models.Item.imageUrl.is_not(None), models.Item.imageUrl != ""),
                and_(models.Item.videoCoverUrl.is_not(None), models.Item.videoCoverUrl != ""),
                and_(models.Item.videoUrl.is_not(None), models.Item.videoUrl != ""),
            )
        )
    elif image_filter == "missing-image":
        query = query.filter(
            and_(
                or_(models.Item.imageUrl.is_(None), models.Item.imageUrl == ""),
                or_(models.Item.videoCoverUrl.is_(None), models.Item.videoCoverUrl == ""),
                or_(models.Item.videoUrl.is_(None), models.Item.videoUrl == ""),
            )
        )

    if status_filter != "all":
        query = query.filter(func.coalesce(models.Item.status, "pending") == status_filter)

    total = query.count()

    if sort_by == "score-desc":
        query = query.order_by(models.Item.ai_score.desc(), models.Item.created_at.desc())
    elif sort_by == "price-asc":
        query = query.order_by(models.Item.price.asc(), models.Item.created_at.desc())
    elif sort_by == "price-desc":
        query = query.order_by(models.Item.price.desc(), models.Item.created_at.desc())
    else:
        query = query.order_by(
            func.coalesce(models.Item.first_seen_at, models.Item.created_at, models.Item.updated_at).desc()
        )

    items = query.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [serialize_item(item) for item in items],
        "total": total,
        "page": page,
        "pageSize": page_size,
    }


@router.get("/stats")
def get_item_stats(db: Session = Depends(get_db)):
    today_start = datetime.combine(datetime.now(UTC).date(), time.min, tzinfo=UTC)
    total_today = (
        db.query(func.count(models.Item.id))
        .filter(func.coalesce(models.Item.first_seen_at, models.Item.created_at) >= today_start)
        .scalar()
        or 0
    )
    matched = (
        db.query(func.count(func.distinct(models.ItemHitLog.item_id)))
        .filter(models.ItemHitLog.recommended_action != "ignore")
        .scalar()
        or 0
    )
    bargained = (
        db.query(func.count(func.distinct(models.ActionLog.item_id)))
        .filter(
            models.ActionLog.action_type == "bargain",
            models.ActionLog.status == "success",
        )
        .scalar()
        or 0
    )
    locked = (
        db.query(func.count(func.distinct(models.ActionLog.item_id)))
        .filter(
            models.ActionLog.action_type == "lock",
            models.ActionLog.status == "success",
        )
        .scalar()
        or 0
    )
    ignored = (
        db.query(func.count(func.distinct(models.ActionLog.item_id)))
        .filter(
            models.ActionLog.action_type == "ignore",
            models.ActionLog.status == "success",
        )
        .scalar()
        or 0
    )

    return {
        "totalToday": total_today,
        "matched": matched,
        "bargained": bargained,
        "locked": locked,
        "ignored": ignored,
    }


@router.get("/hits")
def get_item_hit_logs(limit: int = 50, db: Session = Depends(get_db)):
    logs = (
        db.query(models.ItemHitLog)
        .order_by(models.ItemHitLog.created_at.desc())
        .limit(min(max(limit, 1), 200))
        .all()
    )
    return [
        {
            "id": log.id,
            "itemId": log.item_id,
            "keyword": log.keyword,
            "score": log.score,
            "recommendedAction": log.recommended_action,
            "riskLevel": log.risk_level,
            "isNew": log.is_new,
            "message": log.message,
            "createdAt": serialize_datetime(log.created_at),
        }
        for log in logs
    ]


@router.post("/batch-delete")
def batch_delete_items(payload: BatchDeleteItemsPayload, db: Session = Depends(get_db)):
    item_ids = [item_id for item_id in payload.item_ids if item_id]
    if not item_ids:
        raise HTTPException(status_code=400, detail="请选择要删除的商品")

    deleted_count, existing_ids = delete_items_with_relations(db, item_ids)
    if not existing_ids:
        raise HTTPException(status_code=404, detail="选中的商品不存在或已删除")

    return {
        "status": "success",
        "message": f"已删除 {deleted_count} 条商品",
        "data": {"count": deleted_count, "itemIds": existing_ids},
    }


@router.post("/push-to-feishu")
def push_items_to_feishu(payload: BatchPushItemsPayload, db: Session = Depends(get_db)):
    item_ids = [item_id for item_id in payload.item_ids if item_id]
    if not item_ids:
        raise HTTPException(status_code=400, detail="请选择要推送的商品")

    items = db.query(models.Item).filter(models.Item.id.in_(item_ids)).all()
    if not items:
        raise HTTPException(status_code=404, detail="选中的商品不存在或已删除")

    success_ids: list[str] = []
    failed_items: list[dict] = []
    for item in items:
        item_payload = serialize_item(item)
        result = resend_item_to_feishu(item_payload)
        if result.delivered:
            success_ids.append(item.id)
        else:
            failed_items.append({
                "itemId": item.id,
                "title": item.title,
                "detail": result.detail or "飞书推送失败",
            })

    if not success_ids:
        detail = failed_items[0]["detail"] if failed_items else "飞书推送失败"
        raise HTTPException(status_code=502, detail=detail)

    message = f"已推送 {len(success_ids)} 条商品到飞书"
    if failed_items:
        message += f"，另有 {len(failed_items)} 条失败"

    return {
        "status": "success",
        "message": message,
        "data": {
            "count": len(success_ids),
            "itemIds": success_ids,
            "failedItems": failed_items,
        },
    }


@router.delete("/{item_id}")
def delete_item(item_id: str, db: Session = Depends(get_db)):
    deleted_count, existing_ids = delete_items_with_relations(db, [item_id])
    if not existing_ids:
        raise HTTPException(status_code=404, detail="商品不存在或已删除")

    return {
        "status": "success",
        "message": "商品已删除",
        "data": {"id": item_id, "count": deleted_count},
    }
