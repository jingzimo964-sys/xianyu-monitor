from __future__ import annotations

import base64
import hashlib
import io
import json
import time
import uuid
from dataclasses import dataclass

import requests

from core.feishu_callback import FeishuRuntimeConfig
from core.logging_config import get_logger
from core.colleague_seller_logic import get_colleague_seller_names, normalize_colleague_seller_name
from core.xianyu_urls import (
    build_mobile_chat_bridge_url,
    build_mobile_chat_url,
    build_mobile_item_url,
    build_mobile_order_url,
    normalize_web_url,
)
from database import SessionLocal
import models

logger = get_logger("feishu")

FEISHU_API_BASE = "https://open.feishu.cn/open-apis"
_TOKEN_CACHE: dict[tuple[str, str], tuple[str, float]] = {}


@dataclass
class NotificationDispatchResult:
    delivered: bool
    channel: str
    detail: str = ""


@dataclass
class FeishuDispatchTarget:
    receive_id_type: str
    receive_id: str
    route: str


def load_feishu_runtime_config() -> FeishuRuntimeConfig:
    db = SessionLocal()
    try:
        config_dict = {
            entry.key: entry.value
            for entry in db.query(models.SystemConfig).filter(
                models.SystemConfig.key.in_(
                    [
                        "feishuEnabled",
                        "feishuAppId",
                        "feishuAppSecret",
                        "feishuReceiveIdType",
                        "feishuReceiveId",
                        "feishuSplitBySellerTypeEnabled",
                        "feishuPersonalSellerChatId",
                        "feishuColleagueSellerChatId",
                        "feishuPersonalSellerCardTemplate",
                        "feishuCardActionPermissionEnabled",
                    ]
                )
            )
        }
        return FeishuRuntimeConfig(
            enabled=str(config_dict.get("feishuEnabled", "false")).lower() == "true",
            app_id=config_dict.get("feishuAppId", "").strip(),
            app_secret=config_dict.get("feishuAppSecret", "").strip(),
            receive_id_type=config_dict.get("feishuReceiveIdType", "chat_id").strip() or "chat_id",
            receive_id=config_dict.get("feishuReceiveId", "").strip(),
            split_by_seller_type_enabled=str(config_dict.get("feishuSplitBySellerTypeEnabled", "false")).lower() == "true",
            personal_seller_chat_id=config_dict.get("feishuPersonalSellerChatId", "").strip(),
            colleague_seller_chat_id=config_dict.get("feishuColleagueSellerChatId", "").strip(),
            personal_seller_card_template=config_dict.get("feishuPersonalSellerCardTemplate", "orange").strip() or "orange",
            card_action_permission_enabled=str(config_dict.get("feishuCardActionPermissionEnabled", "true")).lower() == "true",
        )
    finally:
        db.close()


def push_to_webhook(webhook_url: str, content: str) -> bool:
    if not webhook_url:
        return False
    data = {
        "msg_type": "text",
        "content": {"text": f"🔥 发现好物捡漏！\n{content}"}
    }
    session = requests.Session()
    session.trust_env = False
    try:
        response = session.post(webhook_url, json=data, timeout=10)
        response.raise_for_status()
        return True
    except requests.RequestException as exc:
        logger.warning("webhook_push_failed url=%s error=%s", webhook_url, exc)
        return False
    finally:
        session.close()


def push_item_notification(item: dict, action_result: str, webhook_url: str, fallback_text: str) -> NotificationDispatchResult:
    feishu_config = load_feishu_runtime_config()
    item = _enrich_item_identity(item, config=feishu_config)

    if feishu_config.enabled and feishu_config.can_send_messages:
        try:
            sent, detail = push_item_to_feishu_card(feishu_config, item, action_result)
        except Exception as exc:
            sent, detail = False, f"飞书卡片发送异常: {exc}"
            logger.exception("feishu_card_push_exception item_id=%s error=%s", item.get("id"), exc)
        if sent:
            return NotificationDispatchResult(delivered=True, channel="feishu_card", detail=detail)
        logger.warning("feishu_card_push_failed detail=%s", detail)

    if push_to_webhook(webhook_url, fallback_text):
        return NotificationDispatchResult(delivered=True, channel="webhook_text")

    return NotificationDispatchResult(delivered=False, channel="none", detail="未配置可用的飞书接收目标或 Webhook")


def push_action_result_notification(
    item: dict,
    *,
    action_type: str,
    success: bool,
    message: str,
    target_url: str = "",
    mobile_target_url: str = "",
) -> NotificationDispatchResult:
    feishu_config = load_feishu_runtime_config()
    if not (feishu_config.enabled and feishu_config.can_send_messages):
        return NotificationDispatchResult(delivered=False, channel="none", detail="飞书通知未启用")
    item = _enrich_item_identity(item, config=feishu_config)

    title = str(item.get("title") or item.get("id") or "闲鱼商品").strip()
    seller_name = str(item.get("sellerName") or "未知").strip()
    item_url = normalize_web_url(str(item.get("url") or "").strip())
    chat_url = normalize_web_url(str(target_url or item.get("chatUrl") or "").strip())
    order_url = normalize_web_url(str(target_url or item.get("orderUrl") or "").strip()) if action_type == "lock" else ""
    mobile_chat_source = str(mobile_target_url or item.get("mobileChatUrl") or chat_url).strip()
    mobile_chat_url = build_mobile_chat_bridge_url(
        mobile_chat_source,
        item_id=str(item.get("id") or "").strip(),
        item_url=item_url,
    ) or build_mobile_chat_url(mobile_chat_source)
    mobile_order_url = build_mobile_order_url(str(mobile_target_url or item.get("mobileOrderUrl") or order_url).strip())

    action_label = {
        "open_chat": "去聊一聊",
        "quick_ask": "快捷问",
        "lock": "锁单",
        "bargain": "砍价",
    }.get(action_type, action_type)

    header_title = f"{action_label}{'成功' if success else '失败'}"
    if action_type == "quick_ask":
        quick_ask_text = _extract_quick_ask_text(message)
        result_content = f"**结果**：已向**{_escape_lark_md(seller_name)}**卖家发送快捷问：{_escape_lark_md(quick_ask_text)}"
    else:
        result_content = f"**商品**：{_escape_lark_md(title)}\n**结果**：{_escape_lark_md(message)}"

    elements = [
        {
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": result_content,
            },
        }
    ]

    if item_url:
        elements.append(
            {
                "tag": "button",
                "type": "default",
                "width": "fill",
                "text": {"tag": "plain_text", "content": "查看原贴"},
                "behaviors": [
                    {
                        "type": "open_url",
                        "default_url": item_url,
                        "pc_url": item_url,
                        "ios_url": build_mobile_item_url(item_id=str(item.get("id") or ""), item_url=item_url) or item_url,
                        "android_url": build_mobile_item_url(item_id=str(item.get("id") or ""), item_url=item_url) or item_url,
                    }
                ],
            }
        )

    if success and action_type in {"open_chat", "quick_ask", "bargain"} and chat_url:
        elements.append(
            {
                "tag": "button",
                "type": "primary_filled",
                "width": "fill",
                "text": {"tag": "plain_text", "content": "打开聊天"},
                "behaviors": (
                    [
                        {
                            "type": "open_url",
                            "default_url": chat_url,
                            "pc_url": chat_url,
                            "ios_url": mobile_chat_url or chat_url,
                            "android_url": mobile_chat_url or chat_url,
                        }
                    ]
                    if not feishu_config.card_action_permission_enabled
                    else [
                        {
                            "type": "callback",
                            "value": {
                                "actionType": "request_private_chat",
                                "itemId": str(item.get("id") or ""),
                                "url": chat_url,
                                "mobileUrl": mobile_chat_url or chat_url,
                            }
                        }
                    ]
                ),
            }
        )

    if success and action_type == "lock" and order_url:
        elements.append(
            {
                "tag": "button",
                "type": "primary_filled",
                "width": "fill",
                "text": {"tag": "plain_text", "content": "查看订单"},
                "behaviors": [
                    {
                        "type": "callback",
                        "value": {
                            "actionType": "request_private_order",
                            "itemId": str(item.get("id") or ""),
                            "url": order_url,
                            "mobileUrl": mobile_order_url or order_url,
                        }
                    }
                ],
            }
        )

    card_payload = {
        "schema": "2.0",
        "config": {"width_mode": "fill"},
        "header": {
            "title": {"tag": "plain_text", "content": header_title},
            "template": "green" if success else "red",
        },
        "body": {
            "direction": "vertical",
            "padding": "12px 12px 12px 12px",
            "vertical_spacing": "12px",
            "elements": elements,
        },
    }

    try:
        response_data = _feishu_api_request(
            feishu_config,
            "POST",
            f"/im/v1/messages?receive_id_type={_resolve_dispatch_target(feishu_config, item).receive_id_type}",
            json_body={
                "receive_id": _resolve_dispatch_target(feishu_config, item).receive_id,
                "msg_type": "interactive",
                "content": json.dumps(card_payload, ensure_ascii=False),
                "uuid": str(uuid.uuid4()),
            },
        )
        return NotificationDispatchResult(
            delivered=True,
            channel="feishu_action_result",
            detail=str(response_data.get("message_id") or ""),
        )
    except Exception as exc:
        logger.warning(
            "feishu_action_result_push_failed item_id=%s action_type=%s error=%s",
            item.get("id"),
            action_type,
            exc,
        )
        return NotificationDispatchResult(delivered=False, channel="none", detail=str(exc))


def push_item_to_feishu_card(config: FeishuRuntimeConfig, item: dict, action_result: str) -> tuple[bool, str]:
    if not config.can_send_messages:
        return False, "飞书接收目标未配置"
    item = _enrich_item_identity(item, config=config)
    dispatch_target = _resolve_dispatch_target(config, item)

    image_url = item.get("imageUrl") or item.get("videoCoverUrl")
    image_key = None
    if image_url:
        image_key = _upload_image_from_url(config, image_url, item_id=str(item.get("id") or ""))
        if not image_key:
            logger.warning("feishu_card_send_without_image item_id=%s reason=image_upload_failed", item.get("id"))
    else:
        logger.warning("feishu_card_send_without_image item_id=%s reason=no_image_url", item.get("id"))

    card_payload = _build_item_card(config, item, action_result, image_key=image_key)
    try:
        response_data = _feishu_api_request(
            config,
            "POST",
            f"/im/v1/messages?receive_id_type={dispatch_target.receive_id_type}",
            json_body={
                "receive_id": dispatch_target.receive_id,
                "msg_type": "interactive",
                "content": json.dumps(card_payload, ensure_ascii=False),
                "uuid": str(uuid.uuid4()),
            },
        )
    except Exception as exc:
        return False, f"飞书消息发送异常: {exc}"

    return True, f"{dispatch_target.route}:{str(response_data.get('message_id') or '')}"


def resend_item_to_feishu(item: dict) -> NotificationDispatchResult:
    feishu_config = load_feishu_runtime_config()
    if not feishu_config.enabled:
        return NotificationDispatchResult(delivered=False, channel="none", detail="飞书通知未启用")
    if not feishu_config.can_send_messages:
        return NotificationDispatchResult(delivered=False, channel="none", detail="飞书接收目标未配置")
    try:
        sent, detail = push_item_to_feishu_card(
            feishu_config,
            _enrich_item_identity(item, config=feishu_config),
            str(item.get("status") or "pending"),
        )
    except Exception as exc:
        logger.exception("feishu_item_resend_exception item_id=%s error=%s", item.get("id"), exc)
        return NotificationDispatchResult(delivered=False, channel="none", detail=f"飞书卡片发送异常: {exc}")
    if sent:
        return NotificationDispatchResult(delivered=True, channel="feishu_card", detail=detail)
    return NotificationDispatchResult(delivered=False, channel="none", detail=detail or "飞书卡片发送失败")


def _upload_image_from_url(config: FeishuRuntimeConfig, image_url: str, *, item_id: str) -> str | None:
    candidate_urls = [image_url]
    if image_url.startswith("http://"):
        candidate_urls.append(image_url.replace("http://", "https://", 1))

    response = None
    download_error = None
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36",
        "Referer": "https://www.goofish.com/",
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    session = requests.Session()
    session.trust_env = False
    try:
        for candidate_url in candidate_urls:
            try:
                response = session.get(candidate_url, headers=headers, timeout=15)
                response.raise_for_status()
                image_url = candidate_url
                break
            except requests.RequestException as exc:
                download_error = exc
        if response is None:
            logger.warning("feishu_image_download_failed url=%s error=%s", image_url, download_error)
            return None
    finally:
        session.close()

    if response is None:
        return None

    content_type = response.headers.get("Content-Type", "").split(";")[0].strip().lower()
    extension = _guess_image_extension(content_type)
    image_bytes = response.content

    try:
        response_data = _feishu_api_request(
            config,
            "POST",
            "/im/v1/images",
            files={
                "image_type": (None, "message"),
                "image": (f"xianyu-item{extension}", io.BytesIO(image_bytes), content_type or "image/jpeg"),
            },
        )
    except Exception as exc:
        content_md5 = base64.b16encode(hashlib.md5(image_bytes).digest()).decode("ascii").lower()
        logger.warning(
            "feishu_image_upload_failed item_id=%s url=%s md5=%s error=%s",
            item_id,
            image_url,
            content_md5,
            exc,
        )
        return None

    return str(response_data.get("image_key") or "") or None


def _feishu_api_request(
    config: FeishuRuntimeConfig,
    method: str,
    path: str,
    *,
    json_body: dict | None = None,
    files: dict | None = None,
    retry_count: int = 3,
) -> dict:
    token = _get_feishu_tenant_access_token(config)
    headers = {
        "Authorization": f"Bearer {token}",
    }
    if json_body is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"

    last_error: Exception | None = None
    for attempt in range(1, retry_count + 1):
        session = requests.Session()
        session.trust_env = False
        try:
            response = session.request(
                method,
                f"{FEISHU_API_BASE}{path}",
                headers=headers,
                json=json_body,
                files=files,
                timeout=20,
            )
            raw_text = response.text
            try:
                payload = response.json()
            except ValueError:
                payload = {}
            if response.status_code >= 400:
                raise RuntimeError(
                    f"http={response.status_code} body={raw_text[:500]}"
                )
            code = int(payload.get("code", -1))
            if code == 0:
                return payload.get("data") or {}
            raise RuntimeError(f"code={code} msg={payload.get('msg')}")
        except (requests.RequestException, RuntimeError) as exc:
            last_error = exc
            logger.warning(
                "feishu_api_request_retry path=%s attempt=%s/%s error=%s",
                path,
                attempt,
                retry_count,
                exc,
            )
            if attempt < retry_count:
                time.sleep(min(attempt, 3))
        finally:
            session.close()

    raise RuntimeError(str(last_error) if last_error else f"飞书接口请求失败: {path}")


def _get_feishu_tenant_access_token(config: FeishuRuntimeConfig) -> str:
    cache_key = (config.app_id, config.app_secret)
    now = time.time()
    cached = _TOKEN_CACHE.get(cache_key)
    if cached and cached[1] > now:
        return cached[0]

    last_error: Exception | None = None
    for attempt in range(1, 4):
        session = requests.Session()
        session.trust_env = False
        try:
            response = session.post(
                f"{FEISHU_API_BASE}/auth/v3/tenant_access_token/internal",
                json={
                    "app_id": config.app_id,
                    "app_secret": config.app_secret,
                },
                timeout=20,
            )
            response.raise_for_status()
            payload = response.json()
            code = int(payload.get("code", -1))
            if code != 0:
                raise RuntimeError(f"code={code} msg={payload.get('msg')}")

            token = str(payload.get("tenant_access_token") or "").strip()
            expire = int(payload.get("expire", 0) or 0)
            if not token:
                raise RuntimeError("飞书 tenant_access_token 为空")

            _TOKEN_CACHE[cache_key] = (token, now + max(expire - 120, 60))
            return token
        except (requests.RequestException, ValueError, RuntimeError) as exc:
            last_error = exc
            logger.warning(
                "feishu_token_request_retry attempt=%s/3 error=%s",
                attempt,
                exc,
            )
            if attempt < 3:
                time.sleep(min(attempt, 3))
        finally:
            session.close()

    raise RuntimeError(str(last_error) if last_error else "飞书 tenant_access_token 获取失败")


def send_feishu_bind_card(account_id: int, account_name: str, bind_token: str) -> bool:
    config = load_feishu_runtime_config()
    if not config.can_send_messages:
        return False
        
    elements = [
        {
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": f"系统发起了一个闲鱼账号绑定请求。\n**账号**：{_escape_lark_md(account_name)}\n\n如果你是该账号的拥有者，请点击下方按钮完成绑定。其他人请勿点击。",
            },
        },
        {
            "tag": "button",
            "text": {"tag": "plain_text", "content": "绑定账号"},
            "type": "primary_filled",
            "width": "fill",
            "behaviors": [
                {
                    "type": "callback",
                    "value": {
                        "actionType": "bind_account",
                        "accountId": account_id,
                        "bindToken": bind_token,
                    }
                }
            ],
        }
    ]

    card_payload = {
        "schema": "2.0",
        "config": {"width_mode": "fill"},
        "header": {
            "title": {"tag": "plain_text", "content": "闲鱼账号飞书绑定"},
            "template": "blue",
        },
        "body": {
            "direction": "vertical",
            "padding": "12px 12px 12px 12px",
            "vertical_spacing": "12px",
            "elements": elements,
        },
    }

    try:
        _feishu_api_request(
            config,
            "POST",
            f"/im/v1/messages?receive_id_type={config.receive_id_type}",
            json_body={
                "receive_id": config.receive_id,
                "msg_type": "interactive",
                "content": json.dumps(card_payload, ensure_ascii=False),
                "uuid": str(uuid.uuid4()),
            },
        )
        return True
    except Exception as exc:
        logger.warning("feishu_bind_card_send_failed account_id=%s error=%s", account_id, exc)
        return False


def send_private_url_card(open_id: str, title: str, url: str, mobile_url: str) -> bool:
    config = load_feishu_runtime_config()
    if not config.can_send_messages:
        return False
        
    elements = [
        {
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": f"这是你请求的专属入口，请点击下方按钮打开：",
            },
        },
        {
            "tag": "button",
            "text": {"tag": "plain_text", "content": title},
            "type": "primary_filled",
            "width": "fill",
            "behaviors": [
                {
                    "type": "open_url",
                    "default_url": url,
                    "pc_url": url,
                    "ios_url": mobile_url or url,
                    "android_url": mobile_url or url,
                }
            ],
        }
    ]

    card_payload = {
        "schema": "2.0",
        "config": {"width_mode": "fill"},
        "header": {
            "title": {"tag": "plain_text", "content": title},
            "template": "blue",
        },
        "body": {
            "direction": "vertical",
            "padding": "12px 12px 12px 12px",
            "vertical_spacing": "12px",
            "elements": elements,
        },
    }

    try:
        _feishu_api_request(
            config,
            "POST",
            f"/im/v1/messages?receive_id_type=open_id",
            json_body={
                "receive_id": open_id,
                "msg_type": "interactive",
                "content": json.dumps(card_payload, ensure_ascii=False),
                "uuid": str(uuid.uuid4()),
            },
        )
        return True
    except Exception as exc:
        logger.warning("feishu_private_url_card_send_failed open_id=%s error=%s", open_id, exc)
        return False


def _guess_image_extension(content_type: str) -> str:
    mapping = {
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "image/gif": ".gif",
        "image/heic": ".heic",
        "image/heif": ".heif",
        "image/bmp": ".bmp",
    }
    return mapping.get(content_type, ".jpg")


def _enrich_item_identity(item: dict, *, config: FeishuRuntimeConfig | None = None) -> dict:
    enriched = dict(item or {})
    if "isColleague" in enriched:
        normalized = normalize_colleague_seller_name(enriched.get("sellerName"))
        enriched["sellerIdentity"] = "同行" if enriched.get("isColleague") else "个人卖家"
        enriched["cardTemplate"] = "grey" if enriched.get("isColleague") else ((config.personal_seller_card_template if config else "") or "orange")
        enriched["sellerDisplayName"] = f"{normalized}（同行）" if enriched.get("isColleague") and normalized else (enriched.get("sellerName") or "未知")
        return enriched

    seller_name = str(enriched.get("sellerName") or "").strip()
    normalized = normalize_colleague_seller_name(seller_name)
    is_colleague = False
    if normalized:
        db = SessionLocal()
        try:
            colleague_names = get_colleague_seller_names(db, [seller_name])
            is_colleague = normalized in colleague_names
        finally:
            db.close()

    enriched["isColleague"] = is_colleague
    enriched["sellerIdentity"] = "同行" if is_colleague else "个人卖家"
    enriched["cardTemplate"] = "grey" if is_colleague else ((config.personal_seller_card_template if config else "") or "orange")
    enriched["sellerDisplayName"] = f"{normalized}（同行）" if is_colleague and normalized else (seller_name or "未知")
    return enriched


def _resolve_dispatch_target(config: FeishuRuntimeConfig, item: dict) -> FeishuDispatchTarget:
    if (
        config.split_by_seller_type_enabled
        and config.receive_id_type == "chat_id"
    ):
        if item.get("isColleague") and config.colleague_seller_chat_id:
            return FeishuDispatchTarget(receive_id_type="chat_id", receive_id=config.colleague_seller_chat_id, route="colleague_group")
        if (not item.get("isColleague")) and config.personal_seller_chat_id:
            return FeishuDispatchTarget(receive_id_type="chat_id", receive_id=config.personal_seller_chat_id, route="personal_group")

    return FeishuDispatchTarget(
        receive_id_type=config.receive_id_type,
        receive_id=config.receive_id,
        route="default_group",
    )


def _build_item_card(config: FeishuRuntimeConfig, item: dict, _action_result: str, *, image_key: str | None) -> dict:
    title = str(item.get("title") or "发现闲鱼商品").strip()
    price = item.get("price") or "未知"
    seller = str(item.get("sellerDisplayName") or item.get("sellerName") or "未知").strip()
    seller_identity = str(item.get("sellerIdentity") or ("同行" if item.get("isColleague") else "个人卖家")).strip()
    identity_tag_color = "carmine" if seller_identity == "个人卖家" else "blue"
    keyword = str(item.get("keyword") or "无").strip()
    item_url = normalize_web_url(str(item.get("url") or "").strip())
    item_id = str(item.get("id") or "").strip()
    publish_time = str(item.get("publishTime") or "未知").strip()
    item_status = str(item.get("status") or "pending").strip().lower()
    chat_url = normalize_web_url(str(item.get("chatUrl") or "").strip())
    order_url = normalize_web_url(str(item.get("orderUrl") or "").strip())
    mobile_item_url = build_mobile_item_url(item_id=item_id, item_url=item_url)
    mobile_chat_source = str(item.get("mobileChatUrl") or "").strip() or chat_url or item_url
    mobile_chat_url = build_mobile_chat_bridge_url(
        mobile_chat_source,
        item_id=item_id,
        item_url=item_url,
    ) or build_mobile_chat_url(mobile_chat_source)
    mobile_order_url = build_mobile_order_url(str(item.get("mobileOrderUrl") or "").strip() or order_url)
    resolved_chat_url = chat_url or mobile_chat_url

    elements: list[dict] = []
    if image_key:
        elements.append(
            {
                "tag": "img",
                "img_key": image_key,
                "alt": {"tag": "plain_text", "content": title},
                "title": {"tag": "plain_text", "content": "商品图片"},
                "scale_type": "crop_center",
                "size": "120px 120px",
                "corner_radius": "8px",
                "preview": True,
            }
        )

    elements.extend(
        [
            {
                "tag": "div",
                "text": {
                    "tag": "lark_md",
                    "content": f"**标题**：{_escape_lark_md(title)}",
                    "text_size": "medium",
                },
            },
            {
                "tag": "div",
                "text": {
                    "tag": "plain_text",
                    "content": f"卖家：{seller}",
                    "text_size": "medium",
                    "text_color": "blue",
                },
            },
            {
                "tag": "div",
                "text": {
                    "tag": "plain_text",
                    "content": f"价格：{price}",
                    "text_size": "medium",
                    "text_color": "red",
                },
            },
            {
                "tag": "div",
                "text": {
                    "tag": "plain_text",
                    "content": f"发布时间：{publish_time}",
                    "text_size": "medium",
                    "text_color": "grey",
                },
            },
        ]
    )

    first_row_buttons: list[dict] = []
    if item_url:
        first_row_buttons.append(
            {
                "tag": "button",
                "type": "default",
                "width": "fill",
                "size": "small",
                "text": {"tag": "plain_text", "content": "查看原贴"},
                "behaviors": [
                    {
                        "type": "open_url",
                        "default_url": item_url,
                        "pc_url": item_url,
                        "ios_url": mobile_item_url or item_url,
                        "android_url": mobile_item_url or item_url,
                    }
                ],
            }
        )

    if item_status == "locked" and order_url:
        first_row_buttons.append(
            {
                "tag": "button",
                "type": "primary_filled",
                "width": "fill",
                "size": "small",
                "text": {"tag": "plain_text", "content": "查看订单"},
                "behaviors": [
                    {
                        "type": "callback",
                        "value": {
                            "actionType": "request_private_order",
                            "itemId": item.get("id", ""),
                            "url": order_url,
                            "mobileUrl": mobile_order_url or order_url,
                        }
                    }
                ],
            }
        )
    else:
        first_row_buttons.append(
            {
                "tag": "button",
                "type": "danger",
                "width": "fill",
                "size": "small",
                "text": {"tag": "plain_text", "content": "锁单"},
                "behaviors": [
                    {
                        "type": "callback",
                        "value": {"actionType": "lock", "itemId": item.get("id", "")},
                    }
                ],
            }
        )

    if resolved_chat_url:
        first_row_buttons.append(
            {
                "tag": "button",
                "type": "primary_filled",
                "width": "fill",
                "size": "small",
                "text": {"tag": "plain_text", "content": "去聊一聊"},
                "behaviors": (
                    [
                        {
                            "type": "open_url",
                            "default_url": resolved_chat_url,
                            "pc_url": resolved_chat_url,
                            "ios_url": mobile_chat_url or resolved_chat_url,
                            "android_url": mobile_chat_url or resolved_chat_url,
                        }
                    ]
                    if not config.card_action_permission_enabled
                    else [
                        {
                            "type": "callback",
                            "value": {
                                "actionType": "request_private_chat",
                                "itemId": item.get("id", ""),
                                "url": resolved_chat_url,
                                "mobileUrl": mobile_chat_url or resolved_chat_url,
                            }
                        }
                    ]
                ),
            }
        )

    quick_ask_options = ["还在吗？", "价格还能少吗？", "最低价多少？"]
    second_row_buttons = []
    for question in quick_ask_options:
        second_row_buttons.append(
            {
                "tag": "button",
                "type": "default",
                "width": "fill",
                "size": "small",
                "text": {"tag": "plain_text", "content": question},
                "behaviors": [
                    {
                        "type": "callback",
                        "value": {
                            "actionType": "quick_ask",
                            "itemId": item.get("id", ""),
                            "customMessage": question,
                        },
                    }
                ],
            }
        )

    if first_row_buttons:
        elements.append(_build_button_row(first_row_buttons[:3]))
    if second_row_buttons:
        elements.append(_build_button_row(second_row_buttons[:3]))

    return {
        "schema": "2.0",
        "config": {
            "enable_forward": True,
            "enable_forward_interaction": False,
            "width_mode": "fill",
            "summary": {
                "content": f"闲鱼新商品：{title} | {price}",
            },
        },
        "card_link": (
            {
                "url": item_url,
                "pc_url": item_url,
                "ios_url": mobile_item_url or item_url,
                "android_url": mobile_item_url or item_url,
            }
            if item_url
            else {}
        ),
        "header": {
            "title": {"tag": "plain_text", "content": "闲鱼捡漏通知"},
            "subtitle": {"tag": "plain_text", "content": f"关键词：{keyword}"},
            "text_tag_list": [
                {
                    "tag": "text_tag",
                    "text": {"tag": "plain_text", "content": seller_identity},
                    "color": identity_tag_color,
                }
            ],
            "template": str(item.get("cardTemplate") or "blue").strip() or "blue",
        },
        "body": {
            "direction": "vertical",
            "padding": "12px 12px 12px 12px",
            "vertical_spacing": "12px",
            "elements": elements,
        },
    }
def _escape_lark_md(text: str) -> str:
    return text.replace("\n", " ").strip()


def _extract_quick_ask_text(message: str) -> str:
    normalized = (message or "").strip()
    prefix = "已向卖家发送快捷问："
    if normalized.startswith(prefix):
        return normalized[len(prefix):].strip() or normalized
    return normalized


def _build_button_row(buttons: list[dict]) -> dict:
    return {
        "tag": "column_set",
        "horizontal_spacing": "8px",
        "columns": [
            {
                "tag": "column",
                "width": "weighted",
                "weight": 1,
                "elements": [button],
            }
            for button in buttons
        ],
    }


from datetime import datetime
def push_account_alert_notification(
    account_name: str,
    login_status: str,
    status_message: str,
    risk_level: str = "unknown",
) -> NotificationDispatchResult:
    feishu_config = load_feishu_runtime_config()
    if not (feishu_config.enabled and feishu_config.can_send_messages):
        return NotificationDispatchResult(delivered=False, channel="none", detail="飞书通知未启用")
    status_config = {
        "expired": {"title": "账号登录态已过期", "color": "red", "level": "高危"},
        "risk_control": {"title": "账号触发风控", "color": "orange", "level": "中危"},
        "invalid": {"title": "账号登录态无效", "color": "red", "level": "高危"},
        "unknown": {"title": "账号状态异常", "color": "yellow", "level": "低危"},
    }.get(login_status, {"title": "账号状态告警", "color": "grey", "level": "未知"})
    card_payload = {
        "schema": "2.0",
        "config": {"width_mode": "fill"},
        "header": {
            "title": {"tag": "plain_text", "content": f"⚠️ {status_config['title']}"},
            "template": status_config["color"],
        },
        "body": {
            "direction": "vertical",
            "padding": "12px 12px 12px 12px",
            "vertical_spacing": "12px",
            "elements": [
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": (
                            f"**账号**：{account_name}\n"
                            f"**告警级别**：{status_config['level']}\n"
                            f"**状态**：{login_status}\n"
                            f"**详情**：{status_message or '无'}\n"
                            f"**检测时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
                        ),
                    },
                },
                {"tag": "hr"},
                {
                    "tag": "div",
                    "text": {
                        "tag": "plain_text",
                        "content": "请尽快前往账号中心检查账号状态，必要时重新登录。",
                        "text_size": "small",
                        "text_color": "grey",
                    },
                },
            ],
        },
    }
    try:
        response_data = _feishu_api_request(
            feishu_config,
            "POST",
            f"/im/v1/messages?receive_id_type={feishu_config.receive_id_type}",
            json_body={
                "receive_id": feishu_config.receive_id,
                "msg_type": "interactive",
                "content": json.dumps(card_payload, ensure_ascii=False),
                "uuid": str(uuid.uuid4()),
            },
        )
        return NotificationDispatchResult(delivered=True, channel="feishu_account_alert", detail=str(response_data.get("message_id") or ""))
    except Exception as exc:
        return NotificationDispatchResult(delivered=False, channel="none", detail=str(exc))


def push_monitor_alert_notification(
    title: str,
    message: str,
    *,
    color: str = "orange",
) -> NotificationDispatchResult:
    feishu_config = load_feishu_runtime_config()
    if not (feishu_config.enabled and feishu_config.can_send_messages):
        return NotificationDispatchResult(delivered=False, channel="none", detail="飞书通知未启用")

    card_payload = {
        "schema": "2.0",
        "config": {"width_mode": "fill"},
        "header": {
            "title": {"tag": "plain_text", "content": title},
            "template": color,
        },
        "body": {
            "direction": "vertical",
            "padding": "12px 12px 12px 12px",
            "vertical_spacing": "12px",
            "elements": [
                {
                    "tag": "div",
                    "text": {
                        "tag": "lark_md",
                        "content": (
                            f"{message.strip() or '监控状态异常，请尽快检查。'}\n\n"
                            f"**时间**：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
                        ),
                    },
                },
                {"tag": "hr"},
                {
                    "tag": "div",
                    "text": {
                        "tag": "plain_text",
                        "content": "请前往监控面板和账号中心检查当前运行状态。",
                        "text_size": "small",
                        "text_color": "grey",
                    },
                },
            ],
        },
    }
    try:
        response_data = _feishu_api_request(
            feishu_config,
            "POST",
            f"/im/v1/messages?receive_id_type={feishu_config.receive_id_type}",
            json_body={
                "receive_id": feishu_config.receive_id,
                "msg_type": "interactive",
                "content": json.dumps(card_payload, ensure_ascii=False),
                "uuid": str(uuid.uuid4()),
            },
        )
        return NotificationDispatchResult(delivered=True, channel="feishu_monitor_alert", detail=str(response_data.get("message_id") or ""))
    except Exception as exc:
        return NotificationDispatchResult(delivered=False, channel="none", detail=str(exc))
