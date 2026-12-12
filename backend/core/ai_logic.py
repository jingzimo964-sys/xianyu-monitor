from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from json import JSONDecodeError
from typing import Literal

from openai import OpenAI

import models

RecommendedAction = Literal["ignore", "notify", "bargain", "lock"]
RiskLevel = Literal["low", "medium", "high"]

XIAOMI_BASE_URL = "https://token-plan-cn.xiaomimimo.com/v1"
DEFAULT_XIAOMI_MODEL = "mimo-v2.5-pro"
XIAOMI_MODEL_OPTIONS = {
    "mimo-v2.5-pro",
    "mimo-v2.5",
    "mimo-v2.5-tts-voiceclone",
    "mimo-v2.5-tts-voicedesign",
    "mimo-v2.5-tts",
    "mimo-v2-pro",
    "mimo-v2-omni",
    "mimo-v2-tts",
}


@dataclass
class ItemDecision:
    score: int
    comment: str
    recommended_action: RecommendedAction
    risk_level: RiskLevel
    bargain_message: str
    used_ai_model: bool = False


RISK_WORDS = {
    "扩容": 18,
    "碎屏": 22,
    "伊拉克": 20,
    "暗病": 28,
    "维修": 15,
    "进水": 30,
    "id锁": 35,
    "有锁": 28,
    "监管机": 35,
    "资源机": 18,
    "面容坏": 24,
}

POSITIVE_WORDS = {
    "国行": 8,
    "原装": 8,
    "无拆": 10,
    "无修": 10,
    "自用": 5,
    "一手": 6,
    "电池健康": 5,
    "保修": 5,
}


async def evaluate_item(
    item: dict,
    rule: models.MonitoringRule,
    *,
    zhipu_key: str = "",
    zhipu_model: str = DEFAULT_XIAOMI_MODEL,
    deepseek_key: str = "",
) -> ItemDecision:
    if zhipu_key:
        try:
            return await asyncio.to_thread(_evaluate_with_xiaomi, item, rule, zhipu_key, zhipu_model)
        except Exception as exc:
            fallback = evaluate_item_locally(item, rule)
            fallback.comment = f"{fallback.comment}；小米AI暂不可用，已使用本地评分：{exc}"
            return fallback

    if deepseek_key:
        try:
            return await asyncio.to_thread(_evaluate_with_deepseek, item, rule, deepseek_key)
        except Exception as exc:
            fallback = evaluate_item_locally(item, rule)
            fallback.comment = f"{fallback.comment}；AI接口暂不可用，已使用本地评分：{exc}"
            return fallback

    return evaluate_item_locally(item, rule)


def evaluate_item_locally(item: dict, rule: models.MonitoringRule) -> ItemDecision:
    title = str(item.get("title") or "")
    title_lower = title.lower()
    price = float(item.get("price") or 0)
    score = 55
    reasons: list[str] = []

    if rule.max_price:
        ratio = price / rule.max_price
        if ratio <= 0.65:
            score += 28
            reasons.append("价格明显低于上限")
        elif ratio <= 0.82:
            score += 20
            reasons.append("价格处在较优区间")
        elif ratio <= 1:
            score += 8
            reasons.append("价格在可接受范围")
        else:
            score -= 25
            reasons.append("价格超过规则上限")

    if rule.min_price and price < rule.min_price:
        score -= 15
        reasons.append("价格低于规则下限，需警惕异常低价")

    risk_hits = [word for word in RISK_WORDS if word in title_lower]
    for word in risk_hits:
        score -= RISK_WORDS[word]

    if risk_hits:
        reasons.append(f"发现风险词：{'、'.join(risk_hits)}")
    else:
        score += 8
        reasons.append("标题未发现明显风险词")

    positive_hits = [word for word in POSITIVE_WORDS if word in title_lower]
    for word in positive_hits:
        score += POSITIVE_WORDS[word]

    if positive_hits:
        reasons.append(f"发现正向描述：{'、'.join(positive_hits[:4])}")

    exclude_hits = [word for word in _split_words(rule.exclude_words) if word and word in title_lower]
    if exclude_hits:
        score -= 45
        reasons.append(f"命中排除词：{'、'.join(exclude_hits)}")

    score = max(0, min(score, 99))
    risk_level = _risk_level(score, bool(risk_hits or exclude_hits))
    recommended_action = _recommended_action(score, risk_level)
    bargain_message = _build_bargain_message(title, price)
    reasons.append(_action_reason(recommended_action))

    return ItemDecision(
        score=score,
        comment="；".join(reasons),
        recommended_action=recommended_action,
        risk_level=risk_level,
        bargain_message=bargain_message,
        used_ai_model=False,
    )


def _evaluate_with_deepseek(item: dict, rule: models.MonitoringRule, deepseek_key: str) -> ItemDecision:
    client = OpenAI(api_key=deepseek_key, base_url="https://api.deepseek.com")
    return _evaluate_with_openai_compatible(
        client=client,
        model="deepseek-chat",
        item=item,
        rule=rule,
    )


def _evaluate_with_xiaomi(item: dict, rule: models.MonitoringRule, zhipu_key: str, zhipu_model: str) -> ItemDecision:
    client = OpenAI(api_key=zhipu_key, base_url=XIAOMI_BASE_URL)
    return _evaluate_with_openai_compatible(
        client=client,
        model=normalize_xiaomi_model_name(zhipu_model),
        item=item,
        rule=rule,
    )


def normalize_xiaomi_model_name(model_name: str | None) -> str:
    normalized = (model_name or "").strip().lower()
    if normalized in XIAOMI_MODEL_OPTIONS:
        return normalized
    return DEFAULT_XIAOMI_MODEL


def _evaluate_with_openai_compatible(*, client: OpenAI, model: str, item: dict, rule: models.MonitoringRule) -> ItemDecision:
    prompt = {
        "item": {
            "title": item.get("title", ""),
            "price": item.get("price", 0),
            "keyword": item.get("keyword") or rule.keyword,
            "url": item.get("url", ""),
        },
        "rule": {
            "keyword": rule.keyword,
            "minPrice": rule.min_price,
            "maxPrice": rule.max_price,
            "excludeWords": rule.exclude_words,
            "autoBargain": rule.auto_bargain,
            "autoLock": rule.auto_lock,
        },
        "instructions": "请评估闲鱼商品捡漏价值和交易风险，只返回JSON。",
        "score_rubric": {
            "90-99": "价格明显低于市场/规则上限，风险低，可考虑锁单",
            "72-89": "价格较好且风险可控，建议先砍价",
            "55-71": "普通命中，仅通知人工查看",
            "0-54": "风险高、命中排除词、价格异常或信息不足，建议忽略",
        },
        "schema": {
            "score": "0-99 integer",
            "comment": "简短中文理由，80字以内",
            "recommended_action": "ignore|notify|bargain|lock",
            "risk_level": "low|medium|high",
            "bargain_message": "给卖家的自然中文砍价话术，40字以内",
        },
    }
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": "你是二手商品风控和捡漏决策助手。必须输出合法JSON对象，不要输出Markdown，不要解释。"},
            {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
        ],
        temperature=0.2,
        max_tokens=300,
        response_format={"type": "json_object"},
    )
    message = response.choices[0].message
    content = message.content or getattr(message, "reasoning_content", "") or "{}"
    try:
        data = json.loads(content)
    except JSONDecodeError:
        data = _extract_json_object(content)

    return _decision_from_mapping(data)


def _decision_from_mapping(data: dict) -> ItemDecision:
    required_fields = {"score", "comment", "recommended_action", "risk_level", "bargain_message"}
    if not data or not required_fields.intersection(data):
        raise ValueError("AI响应缺少决策字段")

    score = int(data.get("score", 0))
    recommended_action = str(data.get("recommended_action", "notify")).lower()
    risk_level = str(data.get("risk_level", "medium")).lower()
    if recommended_action not in {"ignore", "notify", "bargain", "lock"}:
        recommended_action = "notify"
    if risk_level not in {"low", "medium", "high"}:
        risk_level = "medium"

    return ItemDecision(
        score=max(0, min(score, 99)),
        comment=str(data.get("comment") or "AI已完成评分"),
        recommended_action=recommended_action,  # type: ignore[arg-type]
        risk_level=risk_level,  # type: ignore[arg-type]
        bargain_message=str(data.get("bargain_message") or "你好，诚心想要，请问可以优惠一些吗？"),
        used_ai_model=True,
    )


def _extract_json_object(content: str) -> dict:
    start = content.find("{")
    end = content.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("AI响应不是JSON")
    return json.loads(content[start : end + 1])


def _split_words(raw_value: str | None) -> list[str]:
    if not raw_value:
        return []
    return [word.strip().lower() for word in raw_value.split(",") if word.strip()]


def _risk_level(score: int, has_risk_hit: bool) -> RiskLevel:
    if score < 50 or has_risk_hit:
        return "high" if score < 55 else "medium"
    if score >= 82:
        return "low"
    return "medium"


def _recommended_action(score: int, risk_level: RiskLevel) -> RecommendedAction:
    if risk_level == "high" or score < 55:
        return "ignore"
    if score >= 90 and risk_level == "low":
        return "lock"
    if score >= 72:
        return "bargain"
    return "notify"


def _action_reason(action: RecommendedAction) -> str:
    return {
        "ignore": "建议忽略或人工复核",
        "notify": "建议仅通知",
        "bargain": "建议先砍价",
        "lock": "建议可考虑锁单",
    }[action]


def _build_bargain_message(title: str, price: float) -> str:
    if price:
        target = max(1, int(price * 0.92))
        return f"你好，诚心想要，{target}元方便出吗？可以的话我尽快拍。"
    if title:
        return "你好，诚心想要，请问还能优惠一点吗？合适我尽快拍。"
    return "你好，诚心想要，请问可以优惠一些吗？"
