from __future__ import annotations

from datetime import UTC, datetime, timedelta
import re

from sqlalchemy.orm import Session

from core.ai_logic import DEFAULT_XIAOMI_MODEL, ItemDecision, evaluate_item, normalize_xiaomi_model_name
from core.colleague_seller_logic import sync_colleague_seller
from core.item_profile_logic import ensure_item_profile, seed_item_profile_from_rules
from core.logging_config import get_logger
from core.persistence import create_item_hit_log
from core.xianyu_urls import build_mobile_chat_url, build_mobile_item_url, build_mobile_order_url, normalize_web_url
from crawler.parser import _is_placeholder_image_url, _looks_like_masked_seller_name, search_items
import models

monitor_logger = get_logger("monitor")


def split_exclude_words(raw_value: str | None) -> list[str]:
    if not raw_value:
        return []
    return [word.strip().lower() for word in raw_value.split(",") if word.strip()]


PUBLISH_TIME_FILTER_WINDOWS = {
    "1d": timedelta(days=1),
    "3d": timedelta(days=3),
    "7d": timedelta(days=7),
    "14d": timedelta(days=14),
}


def _parse_item_publish_datetime(item: dict) -> datetime | None:
    publish_time = (item.get("publishTime") or "").strip()
    if not publish_time:
        return None
    if publish_time == "刚刚":
        return datetime.now()

    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(publish_time, fmt)
        except ValueError:
            continue

    relative_patterns = (
        (r"(\d+)\s*分钟[前内]", "minutes"),
        (r"(\d+)\s*小时[前内]", "hours"),
        (r"(\d+)\s*天[前内]", "days"),
    )
    for pattern, unit in relative_patterns:
        match = re.search(pattern, publish_time)
        if not match:
            continue
        amount = int(match.group(1))
        if unit == "minutes":
            return datetime.now() - timedelta(minutes=amount)
        if unit == "hours":
            return datetime.now() - timedelta(hours=amount)
        return datetime.now() - timedelta(days=amount)

    return None


def item_matches_publish_time_filter(item: dict, publish_time_filter: str | None) -> bool:
    normalized_filter = (publish_time_filter or "3d").strip().lower()
    if normalized_filter in {"", "latest", "all"}:
        normalized_filter = "3d"

    window = PUBLISH_TIME_FILTER_WINDOWS.get(normalized_filter)
    if not window:
        return True

    published_at = _parse_item_publish_datetime(item)
    if not published_at:
        return False

    return datetime.now() - published_at <= window


def item_rule_filter_reason(item: dict, rule: models.MonitoringRule) -> str | None:
    title = (item.get("title") or "").lower()
    price = float(item.get("price") or 0)

    if rule.min_price is not None and price < rule.min_price:
        return "below_min_price"

    if rule.max_price is not None and price > rule.max_price:
        return "above_max_price"

    if not item_matches_publish_time_filter(item, rule.publish_time_filter):
        return "publish_time_filtered"

    exclude_words = split_exclude_words(rule.exclude_words)
    if any(word in title for word in exclude_words):
        return "exclude_word"

    return None


def item_matches_rule(item: dict, rule: models.MonitoringRule) -> bool:
    return item_rule_filter_reason(item, rule) is None


def serialize_item(item: models.Item) -> dict:
    image_url, video_url, video_cover_url, media_type = sanitize_media_fields(
        item.imageUrl,
        item.videoUrl,
        item.videoCoverUrl,
        item.mediaType,
    )
    normalized_item_url = normalize_web_url(item.url)
    normalized_chat_url = normalize_web_url(item.chat_url)
    normalized_order_url = normalize_web_url(item.order_url)
    return {
        "id": item.id,
        "title": item.title,
        "sellerName": item.seller_name or "",
        "price": item.price,
        "imageUrl": image_url,
        "videoUrl": video_url,
        "videoCoverUrl": video_cover_url,
        "mediaType": media_type,
        "publishTime": item.publishTime,
        "url": normalized_item_url,
        "mobileItemUrl": build_mobile_item_url(item_id=item.id, item_url=normalized_item_url),
        "keyword": item.keyword,
        "aiScore": item.ai_score,
        "aiComment": item.ai_reason or "",
        "aiAction": item.ai_action or "notify",
        "aiRiskLevel": item.ai_risk_level or "medium",
        "bargainMessage": item.bargain_message or "",
        "status": item.status,
        "createdAt": item.created_at.isoformat() if item.created_at else None,
        "updatedAt": item.updated_at.isoformat() if item.updated_at else None,
        "firstSeenAt": item.first_seen_at.isoformat() if item.first_seen_at else None,
        "lastSeenAt": item.last_seen_at.isoformat() if item.last_seen_at else None,
        "seenCount": item.seen_count or 0,
        "lastAction": item.last_action,
        "lastActionStatus": item.last_action_status,
        "lastActionAt": item.last_action_at.isoformat() if item.last_action_at else None,
        "chatUrl": normalized_chat_url,
        "mobileChatUrl": build_mobile_chat_url(normalized_chat_url),
        "orderUrl": normalized_order_url,
        "mobileOrderUrl": build_mobile_order_url(normalized_order_url),
    }


def _build_item_decision_from_existing(existing: models.Item | None) -> ItemDecision:
    if existing is None:
        return ItemDecision(
            score=0,
            comment="",
            recommended_action="notify",
            risk_level="medium",
            bargain_message="",
        )

    return ItemDecision(
        score=int(existing.ai_score or 0),
        comment=existing.ai_reason or "",
        recommended_action=existing.ai_action or "notify",
        risk_level=existing.ai_risk_level or "medium",
        bargain_message=existing.bargain_message or "",
    )


def sanitize_media_fields(
    image_url: str | None,
    video_url: str | None,
    video_cover_url: str | None,
    media_type: str | None = None,
) -> tuple[str, str, str, str]:
    cleaned_image = "" if _is_placeholder_image_url(image_url) else (image_url or "")
    cleaned_video = video_url or ""
    cleaned_cover = "" if _is_placeholder_image_url(video_cover_url) else (video_cover_url or "")
    if not cleaned_image and cleaned_cover:
        cleaned_image = cleaned_cover
    resolved_media_type = "video" if cleaned_video or cleaned_cover else ("image" if cleaned_image else "unknown")
    if media_type == "image" and cleaned_image:
        resolved_media_type = "image"
    return cleaned_image, cleaned_video, cleaned_cover, resolved_media_type


def upsert_item(db: Session, item_data: dict, rule: models.MonitoringRule, decision: ItemDecision) -> tuple[models.Item, bool]:
    existing = db.query(models.Item).filter(models.Item.id == item_data["id"]).first()
    now = datetime.now(UTC)
    is_new = existing is None
    if existing:
        image_url, video_url, video_cover_url, media_type = sanitize_media_fields(
            item_data.get("imageUrl"),
            item_data.get("videoUrl"),
            item_data.get("videoCoverUrl"),
            item_data.get("mediaType"),
        )
        if not image_url and existing.imageUrl and not _is_placeholder_image_url(existing.imageUrl):
            image_url = existing.imageUrl
        if not video_url and existing.videoUrl:
            video_url = existing.videoUrl
        if not video_cover_url and existing.videoCoverUrl and not _is_placeholder_image_url(existing.videoCoverUrl):
            video_cover_url = existing.videoCoverUrl
        if not image_url and video_cover_url:
            image_url = video_cover_url
        media_type = "video" if video_url or video_cover_url else ("image" if image_url else "unknown")
        incoming_seller_name = str(item_data.get("sellerName") or "").strip()
        existing_seller_name = str(existing.seller_name or "").strip()
        resolved_seller_name = existing_seller_name
        if incoming_seller_name and (
            not existing_seller_name
            or (_looks_like_masked_seller_name(existing_seller_name) and not _looks_like_masked_seller_name(incoming_seller_name))
        ):
            resolved_seller_name = incoming_seller_name
        existing.title = item_data["title"]
        existing.seller_name = resolved_seller_name
        existing.price = item_data["price"]
        existing.imageUrl = image_url
        existing.videoUrl = video_url
        existing.videoCoverUrl = video_cover_url
        existing.mediaType = media_type
        existing.publishTime = item_data.get("publishTime") or "刚刚"
        existing.url = item_data.get("url") or ""
        existing.keyword = item_data.get("keyword") or rule.keyword
        existing.ai_score = decision.score
        existing.ai_reason = decision.comment
        existing.ai_action = decision.recommended_action
        existing.ai_risk_level = decision.risk_level
        existing.bargain_message = decision.bargain_message
        existing.last_seen_at = now
        existing.updated_at = now
        existing.seen_count = (existing.seen_count or 0) + 1
        db_item = existing
    else:
        image_url, video_url, video_cover_url, media_type = sanitize_media_fields(
            item_data.get("imageUrl"),
            item_data.get("videoUrl"),
            item_data.get("videoCoverUrl"),
            item_data.get("mediaType"),
        )
        db_item = models.Item(
            id=item_data["id"],
            title=item_data["title"],
            seller_name=item_data.get("sellerName") or "",
            price=item_data["price"],
            imageUrl=image_url,
            videoUrl=video_url,
            videoCoverUrl=video_cover_url,
            mediaType=media_type,
            publishTime=item_data.get("publishTime") or "刚刚",
            url=item_data.get("url") or "",
            keyword=item_data.get("keyword") or rule.keyword,
            ai_score=decision.score,
            ai_reason=decision.comment,
            ai_action=decision.recommended_action,
            ai_risk_level=decision.risk_level,
            bargain_message=decision.bargain_message,
            status="pending",
            created_at=now,
            updated_at=now,
            first_seen_at=now,
            last_seen_at=now,
            seen_count=1,
        )
        db.add(db_item)
        ensure_item_profile(db, db_item.id)
        seed_item_profile_from_rules(db, db_item, parse_status="pending")

    sync_colleague_seller(db, db_item.seller_name)
    return db_item, is_new


def load_refresh_runtime(db: Session) -> dict:
    ai_provider = _load_system_config(db, "aiProvider") or "xiaomi"
    raw_page_count = _load_system_config(db, "searchPageCount") or "10"
    deepseek_key = _load_system_config(db, "deepseekKey")
    zhipu_key = _load_system_config(db, "zhipuKey")
    zhipu_model = normalize_xiaomi_model_name(_load_system_config(db, "zhipuModel") or DEFAULT_XIAOMI_MODEL)
    try:
        search_page_count = max(1, int(raw_page_count))
    except ValueError:
        search_page_count = 10
    if ai_provider != "xiaomi":
        zhipu_key = ""
    if ai_provider != "deepseek":
        deepseek_key = ""

    return {
        "zhipu_key": zhipu_key,
        "zhipu_model": zhipu_model,
        "deepseek_key": deepseek_key,
        "search_page_count": search_page_count,
    }


async def refresh_items_for_rule(
    db: Session,
    rule: models.MonitoringRule,
    *,
    new_items_only: bool = False,
    runtime: dict | None = None,
    use_ai: bool = True,
    create_hit_log: bool = True,
) -> tuple[list[dict], dict]:
    runtime = runtime or load_refresh_runtime(db)
    collected: dict[str, dict] = {}
    rule_stats = {
        "keyword": rule.keyword,
        "fetched": 0,
        "matched": 0,
        "new": 0,
        "filtered": 0,
        "filteredReasons": {},
    }
    crawled_items = await search_items(
        rule.keyword,
        min_price=rule.min_price,
        max_price=rule.max_price,
        page_count=runtime["search_page_count"],
    )
    rule_stats["fetched"] = len(crawled_items)
    for item_data in crawled_items:
        filter_reason = item_rule_filter_reason(item_data, rule)
        if filter_reason:
            rule_stats["filtered"] += 1
            rule_stats["filteredReasons"][filter_reason] = rule_stats["filteredReasons"].get(filter_reason, 0) + 1
            continue
        rule_stats["matched"] += 1

        if use_ai:
            decision = await evaluate_item(
                item_data,
                rule,
                zhipu_key=runtime["zhipu_key"],
                zhipu_model=runtime["zhipu_model"],
                deepseek_key=runtime["deepseek_key"],
            )
        else:
            existing = db.query(models.Item).filter(models.Item.id == item_data["id"]).first()
            decision = _build_item_decision_from_existing(existing)
        db_item, is_new = upsert_item(db, item_data, rule, decision)
        if is_new:
            rule_stats["new"] += 1
        if create_hit_log:
            create_item_hit_log(
                db,
                item_id=db_item.id,
                keyword=db_item.keyword or rule.keyword,
                score=decision.score,
                recommended_action=decision.recommended_action,
                risk_level=decision.risk_level,
                is_new=is_new,
                message=decision.comment,
            )
            monitor_logger.info(
                "item_hit item_id=%s keyword=%s score=%s action=%s risk=%s is_new=%s",
                db_item.id,
                db_item.keyword,
                decision.score,
                decision.recommended_action,
                decision.risk_level,
                is_new,
            )
        # Use short transactions during refresh so manual operations such as delete
        # or mark-colleague do not wait behind a full monitoring round on SQLite.
        db.commit()
        if new_items_only and not is_new:
            continue
        collected[db_item.id] = serialize_item(db_item)

    monitor_logger.info(
        "rule_refresh_done keyword=%s fetched=%s matched=%s new=%s filtered=%s reasons=%s",
        rule_stats["keyword"],
        rule_stats["fetched"],
        rule_stats["matched"],
        rule_stats["new"],
        rule_stats["filtered"],
        rule_stats["filteredReasons"],
    )
    return (
        sorted(
            collected.values(),
            key=lambda item: (item.get("aiScore", 0), item.get("price", 0)),
            reverse=True,
        ),
        rule_stats,
    )


async def refresh_items_from_rules(
    db: Session,
    rules: list[models.MonitoringRule],
    *,
    new_items_only: bool = False,
    stats: dict | None = None,
    use_ai: bool = True,
    create_hit_log: bool = True,
) -> list[dict]:
    collected: dict[str, dict] = {}
    runtime = load_refresh_runtime(db)
    for rule in rules:
        rule_items, rule_stats = await refresh_items_for_rule(
            db,
            rule,
            new_items_only=new_items_only,
            runtime=runtime,
            use_ai=use_ai,
            create_hit_log=create_hit_log,
        )
        for item in rule_items:
            collected[item["id"]] = item
        if stats is not None:
            stats.setdefault("rules", []).append(rule_stats)

    return sorted(
        collected.values(),
        key=lambda item: (item.get("aiScore", 0), item.get("price", 0)),
        reverse=True,
    )


def _load_system_config(db: Session, key: str) -> str:
    entry = db.query(models.SystemConfig).filter(models.SystemConfig.key == key).first()
    return entry.value if entry else ""
