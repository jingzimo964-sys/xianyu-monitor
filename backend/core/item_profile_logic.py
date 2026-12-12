from __future__ import annotations

import asyncio
import json
import re
import threading
import time
from datetime import UTC, datetime
from json import JSONDecodeError

from openai import OpenAI
from sqlalchemy import or_, and_
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

import models
from core.colleague_seller_logic import normalize_colleague_seller_name
from core.ai_logic import DEFAULT_XIAOMI_MODEL, XIAOMI_BASE_URL, normalize_xiaomi_model_name
from core.logging_config import get_logger
from database import SessionLocal

logger = get_logger("item_profile")
_BACKGROUND_PARSE_TASKS: set[asyncio.Task] = set()
_DELETE_RETRY_DELAYS = (0.2, 0.5, 1.0)

PROFILE_TEXT_FIELDS = (
    "brand",
    "series",
    "model_no",
    "movement",
    "watch_type",
    "case_size",
    "accessories",
    "package_scope",
)

SERIES_KEYWORDS = {
    "海马": ("海马", "seamaster"),
    "超霸": ("超霸", "speedmaster"),
    "星座": ("星座", "constellation"),
    "碟飞": ("碟飞", "蝶飞", "de ville", "deville"),
    "名匠": ("名匠", "master collection"),
    "康卡斯潜水系列": ("康卡斯潜水", "hydroconquest"),
    "康卡斯悦动系列": ("康卡斯悦动",),
    "康卡斯": ("康卡斯", "conquest"),
    "制表传统": ("制表传统",),
}

WATCH_TYPE_KEYWORDS = {
    "机械表": ("机械", "自动", "手动"),
    "石英表": ("石英", "quartz"),
    "潜水表": ("潜水", "diver"),
    "计时表": ("计时", "chronograph"),
    "正装表": ("正装",),
}

ACCESSORY_KEYWORDS = (
    "盒子",
    "表盒",
    "保卡",
    "卡",
    "发票",
    "说明书",
    "截表带",
    "吊牌",
    "附件",
)


def _display_text(value: str | None) -> str:
    normalized = (value or "").strip()
    return normalized or "无"


def serialize_item_profile(item: models.Item, profile: models.ItemProfile | None) -> dict:
    from core.item_pipeline import serialize_item

    base = serialize_item(item)
    normalized_seller_name = normalize_colleague_seller_name(item.seller_name)
    return {
        **base,
        "isColleague": False,
        "colleagueSellerName": normalized_seller_name or "",
        "brand": _display_text(profile.brand if profile else None),
        "series": _display_text(profile.series if profile else None),
        "modelNo": _display_text(profile.model_no if profile else None),
        "movement": _display_text(profile.movement if profile else None),
        "watchType": _display_text(profile.watch_type if profile else None),
        "caseSize": _display_text(profile.case_size if profile else None),
        "accessories": _display_text(profile.accessories if profile else None),
        "packageScope": _display_text(profile.package_scope if profile else None),
        "parseStatus": (profile.parse_status if profile and profile.parse_status else "pending"),
        "parseConfidence": (profile.parse_confidence if profile and profile.parse_confidence is not None else 0),
        "profileCreatedAt": profile.created_at.isoformat() if profile and profile.created_at else None,
        "profileUpdatedAt": profile.updated_at.isoformat() if profile and profile.updated_at else None,
    }


def _normalize_nullable_text(value: str | None) -> str | None:
    normalized = str(value or "").strip()
    if not normalized or normalized == "无":
        return None
    return normalized


def _build_item_payload(item: models.Item | dict) -> dict:
    if isinstance(item, dict):
        return {
            "id": item.get("id"),
            "title": item.get("title") or "",
            "sellerName": item.get("sellerName") or item.get("seller_name") or "",
            "price": item.get("price"),
            "publishTime": item.get("publishTime") or item.get("publish_time") or "",
            "keyword": item.get("keyword") or "",
            "url": item.get("url") or "",
        }

    return {
        "id": item.id,
        "title": item.title or "",
        "sellerName": item.seller_name or "",
        "price": item.price,
        "publishTime": item.publishTime or "",
        "keyword": item.keyword or "",
        "url": item.url or "",
    }


def _extract_brand(title: str, title_lower: str) -> str | None:
    if "欧米茄" in title or "omega" in title_lower:
        return "欧米茄"
    if "浪琴" in title or "longines" in title_lower:
        return "浪琴"
    return None


def _extract_series(title_lower: str) -> str | None:
    for series, keywords in SERIES_KEYWORDS.items():
        if any(keyword in title_lower for keyword in keywords):
            return series
    return None


def _extract_model_no(title: str) -> str | None:
    cleaned_title = re.sub(r"(L\d{1,2}\.\d{2,3}\.\d{1,2}\.\d{1,3})\s+(\d(?:\.\d)?)", r"\1\2", title)
    cleaned_title = re.sub(r"(L\d{1,2}\.\d{2,3}\.\d{1,2}\.\d)\s+(\d{2})", r"\1\2", cleaned_title)
    cleaned_title = re.sub(r"(?<=[\d.])\s+(?=[\d.])", "", cleaned_title)

    patterns = (
        r"\bL[A-Z0-9]{2,}-\d+\b",
        r"(?<![A-Za-z0-9])L\d{1,2}\.\d{2,3}\.\d{1,2}\.\d{1,3}(?:\.\d)?",
        r"\b\d{3,}\.\d{2}\.\d{2}\.\d{2}\.\d{2}\.\d{3}\b",
        r"\b\d{3,}\.\d{2}\.\d{2}\.\d{2}\.\d{2}\b",
        r"\b\d{4}\.\d{2}\.\d{2}\b",
        r"\b\d{3,}\.\d{2,}\.\d{2,}\.\d{2,}\.\d{3,}\b",
        r"\b[A-Z]{1,3}\d{2,}[A-Z]?\b",
    )
    for pattern in patterns:
        match = re.search(pattern, cleaned_title, flags=re.IGNORECASE)
        if match:
            return match.group(0).upper()
    return None


def _extract_movement(title: str) -> str | None:
    match = re.search(r"(?:机芯|cal(?:iber)?\.?)\s*[:：]?\s*([A-Za-z0-9\-]{2,})", title, flags=re.IGNORECASE)
    if match:
        return match.group(1).upper()
    return None


def _extract_watch_type(title_lower: str) -> str | None:
    matched_types = [watch_type for watch_type, keywords in WATCH_TYPE_KEYWORDS.items() if any(keyword in title_lower for keyword in keywords)]
    if matched_types:
        return "、".join(matched_types[:2])
    return None


def _extract_case_size(title: str) -> str | None:
    match = re.search(r"(\d{2}(?:\.\d{1,2})?)\s*(?:mm|毫米)", title, flags=re.IGNORECASE)
    if match:
        val = match.group(1)
        if val.endswith(".00") or val.endswith(".0"):
            val = val.split(".")[0]
        elif "." in val and val.endswith("0"):
            val = val[:-1]
        return f"{val}mm"
    return None


def _extract_accessories(title: str) -> str | None:
    hits: list[str] = []
    for keyword in ACCESSORY_KEYWORDS:
        if keyword in title and keyword not in hits:
            hits.append(keyword)
    if hits:
        return "、".join(hits[:4])
    return None


def _extract_package_year(title: str) -> str | None:
    year_month_match = re.search(r"((?:20)?\d{2})\s*年\s*(\d{1,2})\s*月", title)
    if year_month_match:
        year = year_month_match.group(1)
        month = int(year_month_match.group(2))
        normalized_year = f"20{year}" if len(year) == 2 else year
        return f"{normalized_year}年{month}月"

    year_match = re.search(r"((?:20)?\d{2})\s*年", title)
    if year_match:
        year = year_match.group(1)
        normalized_year = f"20{year}" if len(year) == 2 else year
        return f"{normalized_year}年"
    return None


def _extract_package_scope(title: str, accessories: str | None) -> str | None:
    package_year = _extract_package_year(title)
    if "全套" in title:
        prefix = package_year or ""
        if "大全套" in title:
            return f"{prefix}大全套"
        return f"{prefix}全套"

    if "单表" in title or "裸表" in title:
        return f"{package_year or ''}单表"

    if package_year:
        return f"{package_year}单表"

    if accessories:
        return "单表"
    return "单表"


def extract_item_profile_by_rules(item: models.Item | dict) -> dict:
    payload = _build_item_payload(item)
    title = str(payload.get("title") or "").strip()
    title_lower = title.lower()

    result = {
        "brand": _extract_brand(title, title_lower),
        "series": _extract_series(title_lower),
        "model_no": _extract_model_no(title),
        "movement": _extract_movement(title),
        "watch_type": _extract_watch_type(title_lower),
        "case_size": _extract_case_size(title),
        "accessories": _extract_accessories(title),
        "package_scope": None,
    }
    result["package_scope"] = _extract_package_scope(title, result.get("accessories"))
    populated_count = sum(1 for field in PROFILE_TEXT_FIELDS if result.get(field))
    result["confidence"] = min(78, populated_count * 16)
    return result


def _load_profile_ai_config(db: Session) -> tuple[str, str, str]:
    config_map = {
        entry.key: entry.value
        for entry in db.query(models.SystemConfig).filter(
            models.SystemConfig.key.in_(("aiProvider", "deepseekKey", "zhipuKey", "zhipuModel"))
        ).all()
    }
    ai_provider = (config_map.get("aiProvider") or "xiaomi").strip().lower()
    zhipu_model = normalize_xiaomi_model_name(config_map.get("zhipuModel") or DEFAULT_XIAOMI_MODEL)

    if ai_provider == "deepseek":
        deepseek_key = (config_map.get("deepseekKey") or "").strip()
        if deepseek_key:
            return ai_provider, deepseek_key, "deepseek-chat"
        return "", "", ""

    if ai_provider != "xiaomi":
        return "", "", ""

    zhipu_key = (config_map.get("zhipuKey") or "").strip()
    if zhipu_key:
        return "xiaomi", zhipu_key, zhipu_model
    return "", "", ""


def _build_profile_ai_client(ai_provider: str, api_key: str) -> OpenAI:
    if ai_provider == "deepseek":
        return OpenAI(api_key=api_key, base_url="https://api.deepseek.com", timeout=20.0)
    return OpenAI(api_key=api_key, base_url=XIAOMI_BASE_URL, timeout=20.0)


def _extract_json_object(content: str) -> dict:
    start = content.find("{")
    end = content.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("AI响应不是JSON")
    return json.loads(content[start : end + 1])


def extract_item_profile_with_ai(item: models.Item | dict, rule_result: dict, *, db: Session) -> dict:
    ai_provider, api_key, model = _load_profile_ai_config(db)
    if not api_key:
        return {}

    payload = _build_item_payload(item)
    prompt = {
        "item": {
            "title": payload.get("title", ""),
            "sellerName": payload.get("sellerName", ""),
            "price": payload.get("price"),
            "publishTime": payload.get("publishTime", ""),
            "keyword": payload.get("keyword", ""),
            "url": payload.get("url", ""),
        },
        "rule_extract": {
            "brand": rule_result.get("brand") or "",
            "series": rule_result.get("series") or "",
            "model_no": rule_result.get("model_no") or "",
            "movement": rule_result.get("movement") or "",
            "watch_type": rule_result.get("watch_type") or "",
            "case_size": rule_result.get("case_size") or "",
            "accessories": rule_result.get("accessories") or "",
            "package_scope": rule_result.get("package_scope") or "",
        },
        "instructions": [
            "你是二手名表商品结构化助手，优先提取欧米茄相关信息，也可兼容其他腕表标题。",
            "请结合规则抽取结果进行补全；有把握才填写，没有把握返回空字符串。",
            "不要臆造图片、附件或机芯信息；无法确认时保持空字符串。",
            "只返回 JSON 对象，不要输出 Markdown。",
        ],
        "schema": {
            "brand": "string",
            "series": "string",
            "model_no": "string",
            "movement": "string",
            "watch_type": "string",
            "case_size": "string",
            "accessories": "string",
            "package_scope": "string",
            "confidence": "0-100 integer",
        },
    }
    client = _build_profile_ai_client(ai_provider, api_key)
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": "你必须输出合法 JSON 对象，且字段名必须与用户给出的 schema 完全一致。"},
            {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
        ],
        temperature=0.1,
        max_tokens=350,
        response_format={"type": "json_object"},
    )
    message = response.choices[0].message
    content = message.content or getattr(message, "reasoning_content", "") or "{}"
    try:
        data = json.loads(content)
    except JSONDecodeError:
        data = _extract_json_object(content)

    return {
        "brand": _normalize_nullable_text(data.get("brand")),
        "series": _normalize_nullable_text(data.get("series")),
        "model_no": _normalize_nullable_text(data.get("model_no")),
        "movement": _normalize_nullable_text(data.get("movement")),
        "watch_type": _normalize_nullable_text(data.get("watch_type")),
        "case_size": _normalize_nullable_text(data.get("case_size")),
        "accessories": _normalize_nullable_text(data.get("accessories")),
        "package_scope": _normalize_nullable_text(data.get("package_scope")),
        "confidence": max(0, min(int(data.get("confidence", 0) or 0), 100)),
    }


def _merge_profile_results(rule_result: dict, ai_result: dict) -> dict:
    merged: dict[str, str | int | None] = {}
    for field in PROFILE_TEXT_FIELDS:
        if field == "package_scope":
            rule_scope = _normalize_nullable_text(rule_result.get(field))
            ai_scope = _normalize_nullable_text(ai_result.get(field))
            if rule_scope and ("年" in rule_scope or "大全套" in rule_scope):
                merged[field] = rule_scope
            else:
                merged[field] = ai_scope or rule_scope
            continue
        merged[field] = _normalize_nullable_text(ai_result.get(field)) or _normalize_nullable_text(rule_result.get(field))

    rule_confidence = int(rule_result.get("confidence", 0) or 0)
    ai_confidence = int(ai_result.get("confidence", 0) or 0)
    merged["confidence"] = max(rule_confidence, ai_confidence)
    return merged


def upsert_item_profile(db: Session, item_id: str, payload: dict) -> models.ItemProfile:
    profile = ensure_item_profile(db, item_id)
    now = datetime.now(UTC)

    for field in PROFILE_TEXT_FIELDS:
        setattr(profile, field, _normalize_nullable_text(payload.get(field)))

    profile.parse_status = str(payload.get("parse_status") or "done")
    profile.parse_confidence = int(payload.get("parse_confidence", 0) or 0)
    profile.parse_source = str(payload.get("parse_source") or "title_ai")
    profile.parse_version = str(payload.get("parse_version") or "v1")
    profile.parse_raw_json = payload.get("parse_raw_json")
    profile.parsed_at = payload.get("parsed_at") or now
    profile.updated_at = now
    return profile


def seed_item_profile_from_rules(
    db: Session,
    item: models.Item | dict,
    *,
    parse_status: str = "pending",
) -> dict:
    payload = _build_item_payload(item)
    rule_result = extract_item_profile_by_rules(item)
    raw_json = {
        "item": payload,
        "rule_extract": rule_result,
        "ai_extract": {},
        "ai_error": None,
    }
    upsert_item_profile(
        db,
        str(payload.get("id") or ""),
        {
            **rule_result,
            "parse_status": parse_status,
            "parse_confidence": int(rule_result.get("confidence", 0) or 0),
            "parse_source": "title_rule",
            "parse_version": "v1",
            "parse_raw_json": json.dumps(raw_json, ensure_ascii=False),
            "parsed_at": datetime.now(UTC),
        },
    )
    return {
        "itemId": payload.get("id"),
        "title": payload.get("title", ""),
        "parseStatus": parse_status,
        "parseConfidence": int(rule_result.get("confidence", 0) or 0),
        "parsedFieldCount": sum(1 for field in PROFILE_TEXT_FIELDS if rule_result.get(field)),
        "brand": rule_result.get("brand"),
        "series": rule_result.get("series"),
        "modelNo": rule_result.get("model_no"),
        "aiError": None,
    }


def parse_item_profile(db: Session, item: models.Item | dict) -> dict:
    payload = _build_item_payload(item)
    rule_result = extract_item_profile_by_rules(item)
    ai_result: dict = {}
    ai_error = ""
    try:
        ai_result = extract_item_profile_with_ai(item, rule_result, db=db)
    except Exception as exc:
        ai_error = str(exc)
        logger.warning(
            "item_profile_ai_extract_failed item_id=%s title=%s error=%s",
            payload.get("id"),
            payload.get("title", "")[:80],
            ai_error,
        )

    merged = _merge_profile_results(rule_result, ai_result)
    parsed_field_count = sum(1 for field in PROFILE_TEXT_FIELDS if merged.get(field))
    parse_status = "done"
    if parsed_field_count == 0 and ai_error:
        parse_status = "failed"

    raw_json = {
        "item": payload,
        "rule_extract": rule_result,
        "ai_extract": ai_result,
        "ai_error": ai_error or None,
    }
    upsert_item_profile(
        db,
        str(payload.get("id") or ""),
        {
            **merged,
            "parse_status": parse_status,
            "parse_confidence": int(merged.get("confidence", 0) or 0),
            "parse_source": "title_ai",
            "parse_version": "v1",
            "parse_raw_json": json.dumps(raw_json, ensure_ascii=False),
            "parsed_at": datetime.now(UTC),
        },
    )
    return {
        "itemId": payload.get("id"),
        "title": payload.get("title", ""),
        "parseStatus": parse_status,
        "parseConfidence": int(merged.get("confidence", 0) or 0),
        "parsedFieldCount": parsed_field_count,
        "brand": merged.get("brand"),
        "series": merged.get("series"),
        "modelNo": merged.get("model_no"),
        "aiError": ai_error or None,
    }


def reparse_item_profile_by_id(db: Session, item_id: str) -> dict:
    item = db.query(models.Item).filter(models.Item.id == item_id).first()
    if not item:
        raise ValueError("商品不存在或已删除")

    ensure_item_profile(db, item.id)
    result = seed_item_profile_from_rules(db, item, parse_status="pending")
    db.commit()
    schedule_item_profile_parsing([item.id], only_pending=True)
    profile = db.query(models.ItemProfile).filter(models.ItemProfile.item_id == item.id).first()
    return {
        "result": result,
        "item": serialize_item_profile(item, profile),
    }


def ensure_item_profile(db: Session, item_id: str) -> models.ItemProfile:
    for pending in db.new:
        if isinstance(pending, models.ItemProfile) and pending.item_id == item_id:
            return pending

    profile = db.query(models.ItemProfile).filter(models.ItemProfile.item_id == item_id).first()
    if profile:
        return profile

    now = datetime.now(UTC)
    profile = models.ItemProfile(
        item_id=item_id,
        parse_status="pending",
        parse_confidence=0,
        parse_source="title_ai",
        parse_version="v1",
        created_at=now,
        updated_at=now,
    )
    db.add(profile)
    return profile


def _get_pending_filter():
    return or_(
        models.ItemProfile.id.is_(None),
        models.ItemProfile.parse_status.in_(("pending", "failed")),
        and_(
            models.ItemProfile.parse_source == "title_rule",
            models.ItemProfile.parse_status == "done",
            or_(
                models.ItemProfile.brand.is_(None),
                models.ItemProfile.brand == "",
                models.ItemProfile.brand == "无",
            )
        )
    )

def bootstrap_sample_item_profiles(db: Session, limit: int = 3) -> list[dict]:
    watch_like_filter = or_(
        models.Item.title.contains("欧米茄"),
        models.Item.title.contains("海马"),
        models.Item.title.contains("超霸"),
        models.Item.title.contains("星座"),
        models.Item.title.contains("碟飞"),
        models.Item.title.contains("浪琴"),
        models.Item.title.contains("名匠"),
        models.Item.title.contains("康卡斯"),
        models.Item.title.contains("腕表"),
        models.Item.title.contains("手表"),
        models.Item.title.contains("表径"),
        models.Item.title.contains("机芯"),
    )

    base_query = (
        db.query(models.Item)
        .outerjoin(models.ItemProfile, models.ItemProfile.item_id == models.Item.id)
        .filter(_get_pending_filter())
    )
    target_items = (
        base_query
        .filter(watch_like_filter)
        .order_by(models.Item.first_seen_at.desc(), models.Item.created_at.desc())
        .limit(max(1, limit))
        .all()
    )
    if not target_items:
        target_items = (
            base_query
            .order_by(models.Item.first_seen_at.desc(), models.Item.created_at.desc())
            .limit(max(1, limit))
            .all()
        )

    results: list[dict] = []
    for item in target_items:
        ensure_item_profile(db, item.id)
        results.append(parse_item_profile(db, item))

    if target_items:
        db.commit()
    return results


def _parse_item_profiles_sync(
    item_ids: list[str],
    *,
    limit: int | None = None,
    only_pending: bool = True,
) -> list[dict]:
    normalized_ids = list(dict.fromkeys([item_id for item_id in item_ids if item_id]))
    if not normalized_ids:
        return []

    db = SessionLocal()
    try:
        query = (
            db.query(models.Item)
            .outerjoin(models.ItemProfile, models.ItemProfile.item_id == models.Item.id)
            .filter(models.Item.id.in_(normalized_ids))
        )
        if only_pending:
            query = query.filter(_get_pending_filter())
        items = query.order_by(models.Item.created_at.desc()).all()
        if limit is not None:
            items = items[: max(1, limit)]

        results: list[dict] = []
        for item in items:
            ensure_item_profile(db, item.id)
            results.append(parse_item_profile(db, item))

        if items:
            db.commit()
        return results
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


async def parse_item_profiles_async(
    item_ids: list[str],
    *,
    limit: int | None = None,
    only_pending: bool = True,
) -> list[dict]:
    return await asyncio.to_thread(
        _parse_item_profiles_sync,
        item_ids,
        limit=limit,
        only_pending=only_pending,
    )


def schedule_item_profile_parsing(
    item_ids: list[str],
    *,
    limit: int | None = None,
    only_pending: bool = True,
) -> None:
    normalized_ids = list(dict.fromkeys([item_id for item_id in item_ids if item_id]))
    if not normalized_ids:
        return

    def _thread_runner() -> None:
        try:
            logger.info(
                "item_profile_parse_start requested=%s item_ids=%s",
                len(normalized_ids),
                normalized_ids,
            )
            results = _parse_item_profiles_sync(
                normalized_ids,
                limit=limit,
                only_pending=only_pending,
            )
            logger.info(
                "item_profile_parse_done requested=%s parsed=%s item_ids=%s",
                len(normalized_ids),
                len(results),
                normalized_ids,
            )
        except Exception as exc:
            logger.exception(
                "item_profile_parse_failed item_ids=%s error=%s",
                normalized_ids,
                exc,
            )

    async def _runner() -> None:
        try:
            logger.info(
                "item_profile_parse_start requested=%s item_ids=%s",
                len(normalized_ids),
                normalized_ids,
            )
            results = await parse_item_profiles_async(
                normalized_ids,
                limit=limit,
                only_pending=only_pending,
            )
            logger.info(
                "item_profile_parse_done requested=%s parsed=%s item_ids=%s",
                len(normalized_ids),
                len(results),
                normalized_ids,
            )
        except Exception as exc:
            logger.exception(
                "item_profile_parse_failed item_ids=%s error=%s",
                normalized_ids,
                exc,
            )

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        thread = threading.Thread(
            target=_thread_runner,
            name=f"item-profile-parse-thread-{normalized_ids[0]}",
            daemon=True,
        )
        thread.start()
        return

    task = loop.create_task(_runner(), name=f"item-profile-parse-{normalized_ids[0]}")
    _BACKGROUND_PARSE_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_PARSE_TASKS.discard)


def delete_items_with_relations(db: Session, item_ids: list[str]) -> tuple[int, list[str]]:
    normalized_ids = [item_id for item_id in item_ids if item_id]
    if not normalized_ids:
        return 0, []
    last_error: OperationalError | None = None

    for attempt, retry_delay in enumerate((0.0, *_DELETE_RETRY_DELAYS), start=1):
        if retry_delay:
            time.sleep(retry_delay)
        try:
            existing_ids = [
                item_id
                for (item_id,) in db.query(models.Item.id).filter(models.Item.id.in_(normalized_ids)).all()
            ]
            if not existing_ids:
                return 0, []

            db.query(models.ItemProfile).filter(models.ItemProfile.item_id.in_(existing_ids)).delete(
                synchronize_session=False
            )
            db.query(models.ActionLog).filter(models.ActionLog.item_id.in_(existing_ids)).delete(
                synchronize_session=False
            )
            db.query(models.ItemHitLog).filter(models.ItemHitLog.item_id.in_(existing_ids)).delete(
                synchronize_session=False
            )
            deleted_count = db.query(models.Item).filter(models.Item.id.in_(existing_ids)).delete(
                synchronize_session=False
            )
            db.commit()
            return deleted_count, existing_ids
        except OperationalError as exc:
            db.rollback()
            if "database is locked" not in str(exc).lower() or attempt > len(_DELETE_RETRY_DELAYS):
                raise
            last_error = exc

    if last_error:
        raise last_error
    return 0, []
