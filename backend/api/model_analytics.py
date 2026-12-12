from __future__ import annotations

import re
from collections import Counter
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
import models

router = APIRouter()

MAX_PAGE_SIZE = 100
ANALYTICS_WINDOW = timedelta(days=30)
PUBLISH_RANGE_MAP = {
    "7d": timedelta(days=7),
    "30d": timedelta(days=30),
    "90d": timedelta(days=90),
}
BRAND_ALIAS_RULES = (
    ("浪琴", ("浪琴", "longines")),
    ("欧米茄", ("欧米茄", "omega")),
)
SERIES_ALIAS_RULES = (
    ("康卡斯", ("康卡斯潜水系列", "康卡斯潜水", "康卡斯")),
    ("名匠", ("名匠系列", "名匠")),
    ("海马", ("海马系列", "海马")),
    ("碟飞", ("碟飞系列", "碟飞")),
    ("超霸", ("超霸系列", "超霸")),
)


def _normalize_model_key(value: str | None) -> str:
    return re.sub(r"[^0-9a-zA-Z]+", "", (value or "")).upper()


def _normalize_model_digits(value: str | None) -> str:
    return re.sub(r"[^0-9]+", "", (value or ""))


def _display_text(value: str | None) -> str:
    text = str(value or "").strip()
    return text or "无"


def _normalize_brand_alias(value: str | None) -> str:
    text = _display_text(value)
    if text == "无":
        return text
    lowered = text.lower()
    for canonical, aliases in BRAND_ALIAS_RULES:
        if any(alias in lowered or alias in text for alias in aliases):
            return canonical
    return text


def _normalize_series_alias(value: str | None) -> str:
    text = _display_text(value)
    if text == "无":
        return text
    lowered = text.lower()
    for canonical, aliases in SERIES_ALIAS_RULES:
        if any(alias in lowered or alias in text for alias in aliases):
            return canonical
    return text


def _pick_top_text(counter: Counter[str]) -> str:
    if not counter:
        return "无"
    return sorted(counter.items(), key=lambda item: (-item[1], item[0]))[0][0]


def _model_display_score(value: str) -> tuple[int, int]:
    normalized = str(value or "").strip().upper()
    separator_count = sum(normalized.count(ch) for ch in ".-")
    return separator_count, len(normalized)


def _pick_display_model(counter: Counter[str]) -> str:
    if not counter:
        return "无"
    return sorted(
        counter.items(),
        key=lambda item: (-item[1], -_model_display_score(item[0])[0], -_model_display_score(item[0])[1], item[0]),
    )[0][0]


def _resolve_observed_at(item: models.Item) -> datetime | None:
    observed_at = item.first_seen_at or item.created_at or item.updated_at
    if observed_at is None:
        return None
    if observed_at.tzinfo is None:
        return observed_at.replace(tzinfo=UTC)
    return observed_at.astimezone(UTC)


def _resolve_cover_media_url(item: models.Item) -> str:
    return str(item.imageUrl or item.videoCoverUrl or "").strip()


def _cover_rank_key(observed_at: datetime | None) -> float:
    if observed_at is None:
        return 0.0
    return observed_at.timestamp()


def _get_item_profile_for_cover(
    db: Session,
    canonical_model_key: str,
    cover_item_id: str,
) -> tuple[models.Item, models.ItemProfile]:
    row = (
        db.query(models.Item, models.ItemProfile)
        .join(models.ItemProfile, models.ItemProfile.item_id == models.Item.id)
        .filter(models.Item.id == cover_item_id)
        .first()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="所选商品不存在")

    item, profile = row
    actual_key = _normalize_model_key(profile.model_no)
    if not actual_key:
        raise HTTPException(status_code=400, detail="所选商品未解析出有效型号，无法设为封面")
    if actual_key != canonical_model_key:
        raise HTTPException(status_code=400, detail="所选商品不属于当前型号分组")

    cover_media_url = _resolve_cover_media_url(item)
    if not cover_media_url:
        raise HTTPException(status_code=400, detail="所选商品没有可用图片，无法设为封面")

    return item, profile


class ModelCoverPayload(BaseModel):
    canonicalModelKey: str
    coverItemId: str
    brand: str | None = None
    series: str | None = None
    modelNo: str | None = None


@router.get("/filter-options")
def get_model_analytics_filter_options(db: Session = Depends(get_db)):
    rows = (
        db.query(models.ItemProfile.brand, models.ItemProfile.series)
        .filter(func.trim(func.coalesce(models.ItemProfile.model_no, "")) != "")
        .all()
    )

    brands: set[str] = set()
    all_series: set[str] = set()
    series_by_brand: dict[str, set[str]] = {}

    for brand_value, series_value in rows:
        brand_text = _normalize_brand_alias(brand_value)
        series_text = _normalize_series_alias(series_value)

        if brand_text != "无":
            brands.add(brand_text)
        if series_text != "无":
            all_series.add(series_text)
        if brand_text != "无" and series_text != "无":
            series_by_brand.setdefault(brand_text, set()).add(series_text)

    return {
        "brands": sorted(brands),
        "allSeries": sorted(all_series),
        "seriesByBrand": {
            brand: sorted(series_values)
            for brand, series_values in sorted(series_by_brand.items(), key=lambda item: item[0])
        },
    }


@router.get("")
@router.get("/")
def get_model_analytics(
    brand: str | None = None,
    series: str | None = None,
    model_no: str | None = None,
    publish_range_filter: str = "all",
    item_count_min: int | None = None,
    item_count_max: int | None = None,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
):
    page = max(page, 1)
    page_size = min(max(page_size, 1), MAX_PAGE_SIZE)

    query = (
        db.query(models.Item, models.ItemProfile)
        .join(models.ItemProfile, models.ItemProfile.item_id == models.Item.id)
        .filter(func.trim(func.coalesce(models.ItemProfile.model_no, "")) != "")
    )

    now = datetime.now(UTC)
    analytics_since = now - ANALYTICS_WINDOW
    publish_since = now - PUBLISH_RANGE_MAP[publish_range_filter] if publish_range_filter in PUBLISH_RANGE_MAP else None
    normalized_brand_filter = _normalize_brand_alias(brand)
    normalized_series_filter = _normalize_series_alias(series)
    normalized_model_filter = _normalize_model_key(model_no)
    normalized_model_digits = _normalize_model_digits(model_no)

    groups: dict[str, dict] = {}
    for item, profile in query.all():
        model_no = str(profile.model_no or "").strip()
        canonical_model_key = _normalize_model_key(model_no)
        if not canonical_model_key:
            continue

        observed_at = _resolve_observed_at(item)
        brand_text = _normalize_brand_alias(profile.brand)
        series_text = _normalize_series_alias(profile.series)
        if brand and normalized_brand_filter != brand_text:
            continue
        if series and normalized_series_filter != series_text:
            continue
        if normalized_model_filter:
            model_digits = _normalize_model_digits(model_no)
            canonical_digits = _normalize_model_digits(canonical_model_key)
            matches_model_key = normalized_model_filter in canonical_model_key
            matches_digits = bool(normalized_model_digits) and (
                normalized_model_digits in model_digits
                or normalized_model_digits in canonical_digits
            )
            if not matches_model_key and not matches_digits:
                continue

        bucket = groups.setdefault(
            canonical_model_key,
            {
                "canonicalModelKey": canonical_model_key,
                "brands": Counter(),
                "serieses": Counter(),
                "modelForms": Counter(),
                "latestSeenAt": None,
                "itemCount30d": 0,
                "priceTotal30d": 0.0,
                "priceSampleCount30d": 0,
                "autoCoverImageUrl": None,
                "autoCoverItemId": None,
                "autoCoverObservedAtTs": 0.0,
            },
        )

        model_text = _display_text(model_no)

        bucket["brands"][brand_text] += 1
        bucket["serieses"][series_text] += 1
        bucket["modelForms"][model_text] += 1

        if observed_at and (bucket["latestSeenAt"] is None or observed_at > bucket["latestSeenAt"]):
            bucket["latestSeenAt"] = observed_at

        cover_media_url = _resolve_cover_media_url(item)
        cover_rank = _cover_rank_key(observed_at)
        if cover_media_url and cover_rank >= bucket["autoCoverObservedAtTs"]:
            bucket["autoCoverImageUrl"] = cover_media_url
            bucket["autoCoverItemId"] = item.id
            bucket["autoCoverObservedAtTs"] = cover_rank

        if observed_at and observed_at >= analytics_since:
            bucket["itemCount30d"] += 1
            if item.price is not None:
                bucket["priceTotal30d"] += float(item.price)
                bucket["priceSampleCount30d"] += 1

    rows = []
    for bucket in groups.values():
        latest_seen_at = bucket["latestSeenAt"]
        item_count_30d = bucket["itemCount30d"]

        if publish_since and (latest_seen_at is None or latest_seen_at < publish_since):
            continue
        if item_count_min is not None and item_count_30d < item_count_min:
            continue
        if item_count_max is not None and item_count_30d > item_count_max:
            continue

        price_sample_count_30d = bucket["priceSampleCount30d"]
        avg_price_30d = None
        if price_sample_count_30d:
            avg_price_30d = round(bucket["priceTotal30d"] / price_sample_count_30d, 2)

        rows.append(
            {
                "brand": _pick_top_text(bucket["brands"]),
                "series": _pick_top_text(bucket["serieses"]),
                "modelNo": _pick_display_model(bucket["modelForms"]),
                "canonicalModelKey": bucket["canonicalModelKey"],
                "avgPrice30d": avg_price_30d,
                "itemCount30d": item_count_30d,
                "latestSeenAt": latest_seen_at.isoformat() if latest_seen_at else None,
                "aliasCount": len(bucket["modelForms"]),
                "coverImageUrl": bucket["autoCoverImageUrl"],
                "coverSourceType": "auto" if bucket["autoCoverImageUrl"] else None,
                "coverItemId": bucket["autoCoverItemId"],
            }
        )

    rows = sorted(
        rows,
        key=lambda item: (
            -item["itemCount30d"],
            -(datetime.fromisoformat(item["latestSeenAt"]).timestamp()) if item["latestSeenAt"] else float("inf"),
            item["modelNo"],
        ),
    )

    total = len(rows)
    paged_rows = rows[(page - 1) * page_size : page * page_size]

    paged_keys = [row["canonicalModelKey"] for row in paged_rows if row["canonicalModelKey"]]
    manual_cover_map: dict[str, models.ModelCoverSelection] = {}
    if paged_keys:
        manual_cover_rows = (
            db.query(models.ModelCoverSelection)
            .filter(models.ModelCoverSelection.canonical_model_key.in_(paged_keys))
            .all()
        )
        manual_cover_map = {
            row.canonical_model_key: row
            for row in manual_cover_rows
        }

    for row in paged_rows:
        manual_cover = manual_cover_map.get(row["canonicalModelKey"])
        if manual_cover and manual_cover.cover_image_url:
            row["coverImageUrl"] = manual_cover.cover_image_url
            row["coverSourceType"] = manual_cover.source_type or "manual"
            row["coverItemId"] = manual_cover.cover_item_id

    return {
        "items": paged_rows,
        "total": total,
        "page": page,
        "pageSize": page_size,
        "stats": {
            "totalModels": total,
            "activeModels30d": sum(1 for item in rows if item["itemCount30d"] > 0),
            "totalItems30d": sum(item["itemCount30d"] for item in rows),
        },
    }


@router.post("/cover")
def set_model_cover(payload: ModelCoverPayload, db: Session = Depends(get_db)):
    canonical_model_key = _normalize_model_key(payload.canonicalModelKey)
    if not canonical_model_key:
        raise HTTPException(status_code=400, detail="canonicalModelKey 不能为空")

    cover_item_id = str(payload.coverItemId or "").strip()
    if not cover_item_id:
        raise HTTPException(status_code=400, detail="coverItemId 不能为空")

    item, profile = _get_item_profile_for_cover(db, canonical_model_key, cover_item_id)
    now = datetime.now(UTC)
    cover_media_url = _resolve_cover_media_url(item)

    record = (
        db.query(models.ModelCoverSelection)
        .filter(models.ModelCoverSelection.canonical_model_key == canonical_model_key)
        .first()
    )
    if record is None:
        record = models.ModelCoverSelection(
            canonical_model_key=canonical_model_key,
            created_at=now,
        )
        db.add(record)

    record.brand = _normalize_brand_alias(payload.brand or profile.brand)
    record.series = _normalize_series_alias(payload.series or profile.series)
    record.display_model_no = _display_text(payload.modelNo or profile.model_no)
    record.cover_item_id = cover_item_id
    record.cover_image_url = cover_media_url
    record.source_type = "manual"
    record.updated_at = now

    db.commit()

    return {
        "status": "success",
        "message": "型号封面已更新",
        "data": {
            "canonicalModelKey": canonical_model_key,
            "coverItemId": record.cover_item_id,
            "coverImageUrl": record.cover_image_url,
            "sourceType": record.source_type,
        },
    }


@router.delete("/cover")
def clear_model_cover(canonical_model_key: str, db: Session = Depends(get_db)):
    normalized_key = _normalize_model_key(canonical_model_key)
    if not normalized_key:
        raise HTTPException(status_code=400, detail="canonical_model_key 不能为空")

    record = (
        db.query(models.ModelCoverSelection)
        .filter(models.ModelCoverSelection.canonical_model_key == normalized_key)
        .first()
    )
    if record is None:
        raise HTTPException(status_code=404, detail="当前型号未设置手动封面")

    db.delete(record)
    db.commit()

    return {
        "status": "success",
        "message": "已恢复自动封面",
        "data": {
            "canonicalModelKey": normalized_key,
        },
    }
