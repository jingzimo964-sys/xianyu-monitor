from __future__ import annotations

import asyncio
import os
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
import requests

from core.action_executor import execute_item_action
from core.auth import ensure_utc_datetime
from core.logging_config import get_logger
from database import SessionLocal
import models

try:
    import lark_oapi as lark
    import lark_oapi.ws.client as lark_ws_client
    from lark_oapi.event.callback.model.p2_card_action_trigger import (
        P2CardActionTrigger,
        P2CardActionTriggerResponse,
    )

    LARK_AVAILABLE = True
except ImportError:
    lark = None
    lark_ws_client = None
    P2CardActionTrigger = Any
    P2CardActionTriggerResponse = Any
    LARK_AVAILABLE = False

logger = get_logger("feishu")

_PROXY_ENV_KEYS = (
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
)


@dataclass
class FeishuRuntimeConfig:
    enabled: bool = False
    app_id: str = ""
    app_secret: str = ""
    receive_id_type: str = "chat_id"
    receive_id: str = ""
    split_by_seller_type_enabled: bool = False
    personal_seller_chat_id: str = ""
    colleague_seller_chat_id: str = ""
    personal_seller_card_template: str = "orange"
    card_action_permission_enabled: bool = True

    @property
    def configured(self) -> bool:
        return bool(self.app_id and self.app_secret)

    @property
    def can_send_messages(self) -> bool:
        return self.configured and bool(self.receive_id.strip())


class FeishuCallbackService:
    def __init__(self) -> None:
        self._config = FeishuRuntimeConfig()
        self._client = None
        self._thread: threading.Thread | None = None
        self._app_loop: asyncio.AbstractEventLoop | None = None
        self._sdk_loop: asyncio.AbstractEventLoop | None = None
        self._started_at: datetime | None = None
        self._last_error: str | None = None
        self._stop_requested = False
        self._pending_actions: set[tuple[str, str, str]] = set()
        self._pending_actions_lock = threading.Lock()

    async def startup(self) -> None:
        self._app_loop = asyncio.get_running_loop()
        await self.reload()

    async def shutdown(self) -> None:
        await self.stop()

    def request_reload(self) -> bool:
        if not self._app_loop:
            return False
        self._app_loop.call_soon_threadsafe(asyncio.create_task, self.reload())
        return True

    async def reload(self) -> dict[str, Any]:
        await self.stop()
        self._config = self._load_runtime_config()

        if not self._config.enabled:
            self._last_error = None
            logger.info("feishu_callback_disabled")
            return self.status()

        if not LARK_AVAILABLE:
            self._last_error = "未安装 lark-oapi，无法启动飞书长连接回调"
            logger.warning("feishu_callback_sdk_missing")
            return self.status()

        if not self._config.configured:
            self._last_error = "飞书已启用，但 App ID 或 App Secret 未配置"
            logger.warning("feishu_callback_missing_credentials")
            return self.status()

        event_handler = (
            lark.EventDispatcherHandler.builder("", "")
            .register_p2_card_action_trigger(self._handle_card_action)
            .build()
        )
        self._client = lark.ws.Client(
            self._config.app_id,
            self._config.app_secret,
            event_handler=event_handler,
            log_level=lark.LogLevel.INFO,
        )

        self._stop_requested = False
        self._started_at = datetime.now(UTC)
        self._last_error = None
        self._thread = threading.Thread(
            target=self._run_client,
            name="feishu-callback-ws",
            daemon=True,
        )
        self._thread.start()
        logger.info("feishu_callback_starting")
        return self.status()

    async def stop(self) -> dict[str, Any]:
        self._stop_requested = True

        if self._client and self._sdk_loop and self._sdk_loop.is_running():
            self._client._auto_reconnect = False
            try:
                future = asyncio.run_coroutine_threadsafe(self._client._disconnect(), self._sdk_loop)
                future.result(timeout=5)
            except Exception as exc:
                if str(exc):
                    logger.warning("feishu_callback_disconnect_failed error=%s", exc)
            try:
                self._sdk_loop.call_soon_threadsafe(self._sdk_loop.stop)
            except Exception as exc:
                logger.warning("feishu_callback_loop_stop_failed error=%s", exc)

        if self._thread and self._thread.is_alive():
            await asyncio.to_thread(self._thread.join, 5)

        self._thread = None
        self._client = None
        self._sdk_loop = None
        self._started_at = None
        return self.status()

    def status(self) -> dict[str, Any]:
        return {
            "enabled": self._config.enabled,
            "configured": self._config.configured,
            "canSendMessages": self._config.can_send_messages,
            "receiveIdType": self._config.receive_id_type,
            "receiveIdConfigured": bool(self._config.receive_id),
            "running": bool(self._thread and self._thread.is_alive()),
            "startedAt": self._started_at.isoformat() if self._started_at else None,
            "lastError": self._last_error,
        }

    def _run_client(self) -> None:
        try:
            self._sdk_loop = asyncio.new_event_loop()
            lark_ws_client.loop = self._sdk_loop
            asyncio.set_event_loop(self._sdk_loop)
            with _without_proxy_env(), _patch_lark_requests_no_proxy():
                self._client.start()
        except RuntimeError as exc:
            if self._stop_requested and "Event loop stopped before Future completed" in str(exc):
                logger.info("feishu_callback_stopped")
            else:
                self._last_error = str(exc)
                logger.exception("feishu_callback_runtime_failed error=%s", exc)
        except Exception as exc:
            self._last_error = str(exc)
            logger.exception("feishu_callback_client_failed error=%s", exc)
        finally:
            if self._sdk_loop and not self._sdk_loop.is_closed():
                self._sdk_loop.close()

    def _handle_card_action(self, data: P2CardActionTrigger) -> P2CardActionTriggerResponse:
        try:
            value = self._extract_action_value(data)
            action_type = str(value.get("actionType") or value.get("action_type") or "").strip().lower()
            item_id = str(value.get("itemId") or value.get("item_id") or "").strip()
            custom_message = str(value.get("customMessage") or value.get("custom_message") or "").strip()
            open_id = self._extract_open_id(data)

            logger.info(
                "feishu_callback_action_received item_id=%s action_type=%s payload=%s open_id=%s",
                item_id,
                action_type,
                value,
                open_id,
            )

            if action_type == "bind_account":
                # 飞书回调里数字可能被转成了字符串，这里强转一下
                try:
                    account_id = int(value.get("accountId")) if value.get("accountId") else None
                except (ValueError, TypeError):
                    account_id = None
                bind_token = value.get("bindToken")
                return self._handle_bind_account(account_id, bind_token, open_id)

            if action_type not in {"lock", "open_chat", "quick_ask", "request_private_chat", "request_private_order"} or not item_id:
                return self._toast_response("warning", "卡片动作缺少有效的商品 ID 或操作类型")

            permission_error = self._validate_card_action_permission(open_id=open_id, action_type=action_type)
            if permission_error:
                return permission_error

            if action_type in {"request_private_chat", "request_private_order"}:
                url = str(value.get("url") or "").strip()
                mobile_url = str(value.get("mobileUrl") or "").strip()
                title = "打开聊天" if action_type == "request_private_chat" else "查看订单"
                if not open_id:
                    return self._toast_response("warning", "暂时无法识别当前点击人，请稍后重试或联系管理员检查飞书回调配置")
                if not url and not mobile_url:
                    return self._toast_response("warning", "当前卡片缺少可打开的链接，请等待下一条通知或联系管理员")

                from core.notifier import send_private_url_card

                success = send_private_url_card(open_id, title, url, mobile_url)
                if success:
                    return self._toast_response("success", "专属入口已私发给你，请查看飞书私聊")
                return self._toast_response("error", "专属入口发送失败，请稍后重试；若持续失败，请联系管理员检查飞书应用配置")

            if not self._app_loop:
                logger.warning("feishu_callback_no_app_loop item_id=%s action_type=%s", item_id, action_type)
                return self._toast_response("warning", "服务尚未准备好，请稍后重试")

            action_label = {
                "lock": "锁单",
                "open_chat": "去聊一聊",
                "quick_ask": "快捷问",
            }.get(action_type, "操作")
            action_key = (item_id, action_type, custom_message)
            with self._pending_actions_lock:
                if action_key in self._pending_actions:
                    return self._toast_response("warning", f"{action_label}任务执行中，请稍后查看结果")
                self._pending_actions.add(action_key)

            future = asyncio.run_coroutine_threadsafe(
                self._dispatch_card_action(item_id=item_id, action_type=action_type, custom_message=custom_message),
                self._app_loop,
            )
            future.add_done_callback(
                lambda fut, key=action_key: self._consume_dispatch_result(fut, action_key=key)
            )
            return self._toast_response("info", f"{action_label}任务已提交，请稍后查看系统日志")
        except Exception as exc:
            self._last_error = str(exc)
            logger.exception("feishu_callback_handle_action_failed error=%s", exc)
            return self._toast_response("error", "操作处理失败，但不会影响当前运行任务，请稍后重试")

    def _validate_card_action_permission(
        self,
        *,
        open_id: str,
        action_type: str,
    ) -> P2CardActionTriggerResponse | None:
        if not self._config.card_action_permission_enabled:
            return None

        db = SessionLocal()
        try:
            from core.auth import get_active_account

            active_account = get_active_account(db)
            if not active_account:
                return self._toast_response("warning", "当前没有可用的激活账号，暂时无法执行此操作")

            if not active_account.feishu_open_id:
                return self._toast_response("warning", "当前账号尚未绑定飞书 owner，请先在账号中心完成绑定")

            if not open_id:
                return self._toast_response("warning", "暂时无法识别当前点击人，请稍后重试或联系管理员检查飞书回调配置")

            if active_account.feishu_open_id != open_id:
                owner_name = active_account.feishu_user_name or active_account.feishu_open_id
                action_label = "打开专属入口" if action_type in {"request_private_chat", "request_private_order"} else "执行该操作"
                return self._toast_response("warning", f"当前权限控制已开启，该账号绑定给 {owner_name}，仅 owner 可{action_label}")
            return None
        except Exception as exc:
            logger.exception("feishu_callback_permission_check_failed action_type=%s error=%s", action_type, exc)
            return self._toast_response("error", "权限校验失败，请稍后重试；当前运行中的任务不会受影响")
        finally:
            db.close()

    def _toast_response(self, toast_type: str, content: str) -> P2CardActionTriggerResponse:
        return P2CardActionTriggerResponse({"toast": {"type": toast_type, "content": content}})

    def _extract_action_value(self, data: P2CardActionTrigger) -> dict[str, Any]:
        event = getattr(data, "event", None)
        action = getattr(event, "action", None)
        value = getattr(action, "value", None)
        if isinstance(value, dict):
            return value
        return {}

    def _extract_open_id(self, data: P2CardActionTrigger) -> str:
        try:
            event = getattr(data, "event", None)
            if not event:
                return ""
            operator = getattr(event, "operator", None)
            if not operator:
                return ""

            # lark-oapi 的 P2CardActionTriggerData 为 event.operator.open_id
            open_id = str(getattr(operator, "open_id", "") or "").strip()
            if open_id:
                return open_id

            # 兼容其他可能的事件对象结构，避免因 SDK 差异导致绑定失败
            operator_id = getattr(operator, "operator_id", None)
            if operator_id:
                open_id = str(getattr(operator_id, "open_id", "") or "").strip()
                if open_id:
                    return open_id

            return ""
        except Exception:
            return ""

    def _handle_bind_account(self, account_id: int | None, bind_token: str | None, open_id: str) -> P2CardActionTriggerResponse:
        if not account_id or not bind_token:
            return P2CardActionTriggerResponse({"toast": {"type": "error", "content": "绑定参数不完整 (缺少 accountId 或 bindToken)"}})
        if not open_id:
            return P2CardActionTriggerResponse({"toast": {"type": "error", "content": "无法获取操作人的 open_id，请检查飞书事件回调配置"}})

        db = SessionLocal()
        try:
            account = db.query(models.Account).filter(models.Account.id == account_id).first()
            if not account:
                return P2CardActionTriggerResponse({"toast": {"type": "error", "content": "账号不存在"}})
                
            if account.feishu_bind_token != bind_token:
                return P2CardActionTriggerResponse({"toast": {"type": "error", "content": "绑定口令无效或已过期"}})
                
            expires_at = ensure_utc_datetime(account.feishu_bind_token_expires_at)
            if not expires_at or expires_at < datetime.now(UTC):
                return P2CardActionTriggerResponse({"toast": {"type": "error", "content": "绑定请求已过期，请在账号中心重新发起"}})
                
            account.feishu_open_id = open_id
            account.feishu_user_name = open_id # 暂时用 open_id 作为名字
            account.feishu_bind_token = None
            account.feishu_bind_token_expires_at = None
            db.commit()
            
            return P2CardActionTriggerResponse({"toast": {"type": "success", "content": f"绑定成功！此闲鱼账号后续仅限你操作"}})
        except Exception as exc:
            db.rollback()
            logger.exception("feishu_callback_bind_account_error account_id=%s error=%s", account_id, exc)
            return P2CardActionTriggerResponse({"toast": {"type": "error", "content": "系统内部错误，绑定失败"}})
        finally:
            db.close()

    def _consume_dispatch_result(self, future, action_key: tuple[str, str, str] | None = None) -> None:
        if action_key is not None:
            with self._pending_actions_lock:
                self._pending_actions.discard(action_key)
        try:
            future.result()
        except Exception as exc:
            self._last_error = str(exc)
            logger.exception("feishu_callback_dispatch_failed error=%s", exc)

    async def _dispatch_card_action(self, *, item_id: str, action_type: str, custom_message: str = "") -> None:
        db = SessionLocal()
        try:
            result = await execute_item_action(
                db,
                item_id,
                action_type,
                source="feishu_card",
                custom_message=custom_message,
            )
            db.commit()
            item = db.query(models.Item).filter(models.Item.id == item_id).first()
            if result.success:
                logger.info(
                    "feishu_callback_action_success item_id=%s action_type=%s status=%s",
                    item_id,
                    action_type,
                    result.status,
                )
                if action_type != "open_chat":
                    self._notify_action_result(item, result)
            else:
                logger.warning(
                    "feishu_callback_action_failed item_id=%s action_type=%s status=%s message=%s",
                    item_id,
                    action_type,
                    result.status,
                    result.message,
                )
                if action_type != "open_chat":
                    self._notify_action_result(item, result)
        except Exception as exc:
            db.rollback()
            self._last_error = str(exc)
            logger.exception(
                "feishu_callback_action_exception item_id=%s action_type=%s error=%s",
                item_id,
                action_type,
                exc,
            )
            raise
        finally:
            db.close()

    def _notify_action_result(self, item: models.Item | None, result) -> None:
        try:
            from core.notifier import push_action_result_notification

            item_payload = {
                "id": item.id if item else result.item_id,
                "title": item.title if item else result.item_id,
                "sellerName": item.seller_name if item else "",
                "chatUrl": item.chat_url if item else result.target_url,
                "mobileChatUrl": result.mobile_target_url,
                "orderUrl": item.order_url if item else "",
                "mobileOrderUrl": result.mobile_target_url if result.action_type == "lock" else "",
                "url": getattr(item, "url", "") if item else "",
            }
            push_action_result_notification(
                item_payload,
                action_type=result.action_type,
                success=result.success,
                message=result.message,
                target_url=result.target_url,
                mobile_target_url=result.mobile_target_url,
            )
        except Exception as exc:
            logger.warning(
                "feishu_callback_result_notify_failed item_id=%s action_type=%s error=%s",
                result.item_id,
                result.action_type,
                exc,
            )

    def _load_runtime_config(self) -> FeishuRuntimeConfig:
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


feishu_callback_service = FeishuCallbackService()


@contextmanager
def _without_proxy_env():
    previous = {key: os.environ.pop(key, None) for key in _PROXY_ENV_KEYS}
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is not None:
                os.environ[key] = value


@contextmanager
def _patch_lark_requests_no_proxy():
    original_post = lark_ws_client.requests.post

    def no_proxy_post(url, **kwargs):
        session = requests.Session()
        session.trust_env = False
        try:
            return session.post(url, **kwargs)
        finally:
            session.close()

    lark_ws_client.requests.post = no_proxy_post
    try:
        yield
    finally:
        lark_ws_client.requests.post = original_post
