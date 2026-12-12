from __future__ import annotations

from datetime import UTC, datetime
import re

from sqlalchemy import func
from sqlalchemy.orm import Session

import models
from crawler.parser import _looks_like_masked_seller_name

COLLEAGUE_ITEM_THRESHOLD = 2
COLLEAGUE_SOURCE_LEGACY = "legacy"
COLLEAGUE_SOURCE_MANUAL = "manual"
COLLEAGUE_SOURCE_AUTO_COUNT = "auto_count"
COLLEAGUE_SOURCE_AUTO_KEYWORD = "auto_keyword"
COLLEAGUE_AUTO_SOURCES = {
    COLLEAGUE_SOURCE_AUTO_COUNT,
    COLLEAGUE_SOURCE_AUTO_KEYWORD,
}
COLLEAGUE_NAME_KEYWORDS_CONFIG_KEY = "colleagueSellerNameKeywords"


def normalize_colleague_seller_name(value: str | None) -> str:
    normalized = " ".join(str(value or "").split()).strip()
    if not normalized or normalized == "无":
        return ""
    if _looks_like_masked_seller_name(normalized):
        return ""
    return normalized


def normalize_colleague_name_keywords(raw_value: str | None) -> list[str]:
    if not raw_value:
        return []

    normalized_keywords: list[str] = []
    seen: set[str] = set()
    for keyword in re.split(r"[\n,，]+", str(raw_value or "")):
        cleaned = " ".join(keyword.split()).strip()
        if not cleaned or cleaned in seen:
            continue
        normalized_keywords.append(cleaned)
        seen.add(cleaned)
    return normalized_keywords


def serialize_colleague_name_keywords(keywords: list[str]) -> str:
    return ", ".join(normalize_colleague_name_keywords(",".join(keywords)))


def load_colleague_name_keywords(db: Session) -> list[str]:
    config = (
        db.query(models.SystemConfig.value)
        .filter(models.SystemConfig.key == COLLEAGUE_NAME_KEYWORDS_CONFIG_KEY)
        .first()
    )
    return normalize_colleague_name_keywords(config[0] if config else "")


def resolve_auto_colleague_source(
    seller_name: str | None,
    *,
    item_count: int,
    keywords: list[str] | None = None,
) -> str | None:
    normalized_name = normalize_colleague_seller_name(seller_name)
    if not normalized_name:
        return None

    effective_keywords = keywords if keywords is not None else []
    if any(keyword in normalized_name for keyword in effective_keywords):
        return COLLEAGUE_SOURCE_AUTO_KEYWORD
    if item_count >= COLLEAGUE_ITEM_THRESHOLD:
        return COLLEAGUE_SOURCE_AUTO_COUNT
    return None


def sync_colleague_seller(db: Session, seller_name: str | None) -> models.ColleagueSeller | None:
    normalized = normalize_colleague_seller_name(seller_name)
    if not normalized:
        return None

    db.flush()
    item_count = (
        db.query(func.count(models.Item.id))
        .filter(models.Item.seller_name == normalized)
        .scalar()
        or 0
    )
    existing = (
        db.query(models.ColleagueSeller)
        .filter(models.ColleagueSeller.seller_name == normalized)
        .first()
    )
    auto_source = resolve_auto_colleague_source(
        normalized,
        item_count=int(item_count),
        keywords=load_colleague_name_keywords(db),
    )
    if not auto_source:
        return existing

    now = datetime.now(UTC)
    if existing:
        existing.item_count = max(int(existing.item_count or 0), int(item_count))
        if (existing.source or COLLEAGUE_SOURCE_LEGACY) in COLLEAGUE_AUTO_SOURCES:
            existing.source = auto_source
        existing.updated_at = now
        return existing

    colleague = models.ColleagueSeller(
        seller_name=normalized,
        item_count=int(item_count),
        source=auto_source,
        created_at=now,
        updated_at=now,
    )
    db.add(colleague)
    return colleague


def reconcile_auto_colleague_sellers(db: Session) -> int:
    keywords = load_colleague_name_keywords(db)
    seller_rows = db.query(models.Item.seller_name).all()
    item_counts: dict[str, int] = {}
    for (seller_name,) in seller_rows:
        normalized = normalize_colleague_seller_name(seller_name)
        if not normalized:
            continue
        item_counts[normalized] = item_counts.get(normalized, 0) + 1

    changed = 0
    expected_auto_sources = {
        seller_name: resolve_auto_colleague_source(
            seller_name,
            item_count=item_count,
            keywords=keywords,
        )
        for seller_name, item_count in item_counts.items()
    }
    expected_auto_sources = {
        seller_name: source
        for seller_name, source in expected_auto_sources.items()
        if source in COLLEAGUE_AUTO_SOURCES
    }

    existing_rows = db.query(models.ColleagueSeller).all()
    existing_map = {row.seller_name: row for row in existing_rows}

    for seller_name, source in expected_auto_sources.items():
        existing = existing_map.get(seller_name)
        item_count = int(item_counts.get(seller_name, 0))
        now = datetime.now(UTC)
        if existing:
            previous_source = existing.source or COLLEAGUE_SOURCE_LEGACY
            previous_count = int(existing.item_count or 0)
            existing.item_count = max(previous_count, item_count)
            if previous_source in COLLEAGUE_AUTO_SOURCES:
                existing.source = source
            if previous_count != existing.item_count or (
                previous_source in COLLEAGUE_AUTO_SOURCES and previous_source != source
            ):
                existing.updated_at = now
                changed += 1
            continue

        db.add(
            models.ColleagueSeller(
                seller_name=seller_name,
                item_count=item_count,
                source=source,
                created_at=now,
                updated_at=now,
            )
        )
        changed += 1

    for existing in existing_rows:
        source = existing.source or COLLEAGUE_SOURCE_LEGACY
        if source not in COLLEAGUE_AUTO_SOURCES:
            continue
        if existing.seller_name in expected_auto_sources:
            continue
        db.delete(existing)
        changed += 1

    return changed


def backfill_colleague_sellers(db: Session) -> int:
    return reconcile_auto_colleague_sellers(db)


def get_colleague_seller_names(db: Session, seller_names: list[str | None]) -> set[str]:
    normalized_names = {
        normalize_colleague_seller_name(seller_name)
        for seller_name in seller_names
    }
    normalized_names.discard("")
    if not normalized_names:
        return set()

    rows = (
        db.query(models.ColleagueSeller.seller_name)
        .filter(models.ColleagueSeller.seller_name.in_(normalized_names))
        .all()
    )
    return {
        normalize_colleague_seller_name(seller_name)
        for (seller_name,) in rows
        if normalize_colleague_seller_name(seller_name)
    }
