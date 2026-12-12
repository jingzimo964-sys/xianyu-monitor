from __future__ import annotations

import asyncio
from contextlib import suppress
from datetime import UTC, datetime

from core.auth import ensure_monitor_auth_ready
from database import SessionLocal
from core.item_profile_logic import schedule_item_profile_parsing
from core.item_pipeline import load_refresh_runtime, refresh_items_for_rule
from core.logging_config import get_logger
from core.notifier import push_item_notification, push_monitor_alert_notification
from core.persistence import complete_monitor_run, create_action_log, create_monitor_run, update_item_action_state
from crawler.browser import browser_manager
from crawler.actions import auto_bargain, auto_lock_order
from crawler.parser import SearchRiskControlError
import models

logger = get_logger("monitor")


class AutoActionHaltError(RuntimeError):
    pass


class MonitorService:
    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._is_running = False
        self._stop_requested = False
        self._in_run_once = False
        self._started_at: datetime | None = None
        self._last_run_at: datetime | None = None
        self._last_error: str | None = None
        self._last_summary: dict = {
            "rulesChecked": 0,
            "itemsFetched": 0,
            "newItems": 0,
            "autoBargains": 0,
            "autoLocks": 0,
            "ruleStats": [],
        }
        self._live_progress: dict = self._new_live_progress()

    def _bind_task(self, task: asyncio.Task) -> asyncio.Task:
        self._task = task
        task.add_done_callback(self._clear_finished_task)
        return task

    def _clear_finished_task(self, task: asyncio.Task) -> None:
        if self._task is task:
            self._task = None

    def _new_live_progress(self) -> dict:
        return {
            "active": False,
            "phase": "idle",
            "currentKeyword": "",
            "processedRules": 0,
            "totalRules": 0,
            "currentRuleFetched": 0,
            "currentRuleNewItems": 0,
            "itemsFetched": 0,
            "newItems": 0,
            "autoBargains": 0,
            "autoLocks": 0,
            "lastUpdatedAt": None,
        }

    def _set_live_progress(self, **updates) -> None:
        next_value = {**self._live_progress, **updates}
        next_value["lastUpdatedAt"] = datetime.now(UTC).isoformat()
        self._live_progress = next_value

    def _sync_live_progress_from_summary(self, summary: dict, **updates) -> None:
        self._set_live_progress(
            itemsFetched=int(summary.get("itemsFetched", 0) or 0),
            newItems=int(summary.get("newItems", 0) or 0),
            autoBargains=int(summary.get("autoBargains", 0) or 0),
            autoLocks=int(summary.get("autoLocks", 0) or 0),
            **updates,
        )

    async def start(self) -> dict:
        existing_task = self._task
        if existing_task and not existing_task.done():
            if self._is_running:
                return self.status()
            with suppress(asyncio.CancelledError):
                await existing_task
            if self._task is existing_task:
                self._task = None

        db = SessionLocal()
        try:
            has_active_rules = (
                db.query(models.MonitoringRule)
                .filter(models.MonitoringRule.is_active.is_(True))
                .first()
                is not None
            )
            if has_active_rules:
                ensure_monitor_auth_ready(db)
        finally:
            db.close()

        if has_active_rules:
            await browser_manager.start(force_rebuild=True)

        self._is_running = True
        self._stop_requested = False
        self._started_at = datetime.now(UTC)
        self._live_progress = self._new_live_progress()
        self._set_live_progress(phase="waiting")
        self._bind_task(asyncio.create_task(self._run_loop(), name="xianyu-monitor-loop"))
        logger.info("monitor_started")
        return self.status()

    async def stop(self, *, wait: bool = False) -> dict:
        self._is_running = False
        self._stop_requested = True
        self._started_at = None
        task = self._task
        if task and not task.done():
            if self._in_run_once:
                if wait:
                    with suppress(asyncio.CancelledError):
                        await task
                else:
                    await asyncio.sleep(0)
            else:
                task.cancel()
                if wait:
                    with suppress(asyncio.CancelledError):
                        await task
                else:
                    await asyncio.sleep(0)
                if task.done() and self._task is task:
                    self._task = None
        else:
            self._started_at = None
            self._task = None
        self._set_live_progress(active=False, phase="stopped", currentKeyword="")
        logger.info("monitor_stopped")
        return self.status()

    async def shutdown(self) -> None:
        await self.stop(wait=True)

    def status(self) -> dict:
        is_task_alive = bool(self._task and not self._task.done())
        return {
            "running": self._is_running and is_task_alive,
            "busy": is_task_alive,
            "runOnceActive": (not self._is_running) and self._in_run_once and is_task_alive,
            "stopRequested": self._stop_requested,
            "startedAt": self._started_at.isoformat() if self._started_at else None,
            "lastRunAt": self._last_run_at.isoformat() if self._last_run_at else None,
            "lastError": self._last_error,
            "summary": self._last_summary,
            "liveProgress": self._live_progress,
        }

    async def trigger_run_once(self) -> dict:
        existing_task = self._task
        if existing_task and not existing_task.done():
            return self.status()
        self._stop_requested = False
        self._bind_task(asyncio.create_task(self.run_once(), name="xianyu-monitor-run-once"))
        logger.info("monitor_run_once_triggered")
        return self.status()

    async def run_once(self) -> dict:
        db = SessionLocal()
        summary = {
            "rulesChecked": 0,
            "itemsFetched": 0,
            "newItems": 0,
            "autoBargains": 0,
            "autoLocks": 0,
            "ruleStats": [],
        }
        monitor_run = None
        try:
            self._in_run_once = True
            self._live_progress = self._new_live_progress()
            self._set_live_progress(active=True, phase="starting")
            monitor_run = create_monitor_run(db)
            db.commit()
            db.refresh(monitor_run)
            logger.info("monitor_run_started run_id=%s", monitor_run.id)

            rules = db.query(models.MonitoringRule).filter(models.MonitoringRule.is_active.is_(True)).all()
            summary["rulesChecked"] = len(rules)
            self._sync_live_progress_from_summary(
                summary,
                active=True,
                phase="preparing",
                totalRules=len(rules),
            )
            if not rules:
                complete_monitor_run(monitor_run, summary=summary, status="no_rules")
                db.commit()
                logger.info("monitor_run_no_rules run_id=%s", monitor_run.id)
                self._last_error = None
                self._last_run_at = datetime.now(UTC)
                self._last_summary = summary
                self._sync_live_progress_from_summary(summary, active=False, phase="no_rules")
                return summary

            ensure_monitor_auth_ready(db)
            refresh_stats = {"rules": []}
            refresh_runtime = load_refresh_runtime(db)
            webhook_url = self._load_system_config(db, "webhookUrl")
            halt_error: AutoActionHaltError | None = None
            for index, rule in enumerate(rules, start=1):
                self._sync_live_progress_from_summary(
                    summary,
                    active=True,
                    phase="refreshing",
                    currentKeyword=rule.keyword,
                    processedRules=index - 1,
                    totalRules=len(rules),
                    currentRuleFetched=0,
                    currentRuleNewItems=0,
                )
                rule_new_items, rule_stats = await refresh_items_for_rule(
                    db,
                    rule,
                    new_items_only=True,
                    runtime=refresh_runtime,
                )
                refresh_stats["rules"].append(rule_stats)
                summary["newItems"] += len(rule_new_items)
                summary["itemsFetched"] += int(rule_stats.get("fetched", 0) or 0)
                self._sync_live_progress_from_summary(
                    summary,
                    active=True,
                    phase="refreshed",
                    currentKeyword=rule.keyword,
                    processedRules=index - 1,
                    totalRules=len(rules),
                    currentRuleFetched=int(rule_stats.get("fetched", 0) or 0),
                    currentRuleNewItems=len(rule_new_items),
                )
                db.commit()

                if rule_new_items:
                    logger.info(
                        "monitor_rule_new_items_committed keyword=%s count=%s item_ids=%s",
                        rule.keyword,
                        len(rule_new_items),
                        [item["id"] for item in rule_new_items],
                    )
                    schedule_item_profile_parsing([item["id"] for item in rule_new_items], only_pending=True)

                if halt_error:
                    self._sync_live_progress_from_summary(
                        summary,
                        active=True,
                        phase="halted",
                        currentKeyword=rule.keyword,
                        processedRules=index,
                        totalRules=len(rules),
                    )
                    continue

                rule_halt_error = await self._process_rule_new_items(
                    db,
                    rule,
                    rule_new_items,
                    webhook_url,
                    summary,
                )
                if rule_halt_error:
                    halt_error = rule_halt_error
                    self._sync_live_progress_from_summary(
                        summary,
                        active=True,
                        phase="halted",
                        currentKeyword=rule.keyword,
                        processedRules=index,
                        totalRules=len(rules),
                    )
                else:
                    self._sync_live_progress_from_summary(
                        summary,
                        active=True,
                        phase="refreshing",
                        currentKeyword="",
                        processedRules=index,
                        totalRules=len(rules),
                        currentRuleFetched=0,
                        currentRuleNewItems=0,
                    )

            summary["ruleStats"] = refresh_stats["rules"]

            complete_monitor_run(monitor_run, summary=summary, status="success")
            db.commit()
            logger.info(
                "monitor_run_success run_id=%s rules=%s new_items=%s auto_bargains=%s auto_locks=%s",
                monitor_run.id,
                summary["rulesChecked"],
                summary["newItems"],
                summary["autoBargains"],
                summary["autoLocks"],
            )
            self._last_error = None
            self._last_run_at = datetime.now(UTC)
            self._last_summary = summary
            self._sync_live_progress_from_summary(
                summary,
                active=False,
                phase="completed",
                currentKeyword="",
                processedRules=len(rules),
                totalRules=len(rules),
                currentRuleFetched=0,
                currentRuleNewItems=0,
            )

            if halt_error:
                raise halt_error

            return summary

        except Exception as exc:
            db.rollback()
            if monitor_run and monitor_run.id:
                retry_db = SessionLocal()
                try:
                    failed_run = retry_db.query(models.MonitorRun).filter(models.MonitorRun.id == monitor_run.id).first()
                    if failed_run:
                        complete_monitor_run(failed_run, summary=summary, status="failed", error_message=str(exc))
                        retry_db.commit()
                finally:
                    retry_db.close()
            logger.exception("monitor_run_failed error=%s", exc)
            self._last_error = str(exc)
            self._last_run_at = datetime.now(UTC)
            self._last_summary = summary
            self._sync_live_progress_from_summary(summary, active=False, phase="failed")
            raise
        finally:
            self._in_run_once = False
            db.close()

    async def _run_loop(self) -> None:
        while self._is_running:
            try:
                remaining_runtime_seconds = await self._remaining_runtime_seconds()
                if remaining_runtime_seconds is not None and remaining_runtime_seconds <= 0:
                    await self._finish_auto_stop("达到自动结束时长，已停止自动监控")
                    break

                if remaining_runtime_seconds is None:
                    summary = await self.run_once()
                else:
                    try:
                        summary = await asyncio.wait_for(self.run_once(), timeout=remaining_runtime_seconds)
                    except asyncio.TimeoutError:
                        await self._finish_auto_stop("达到自动结束时长，已终止当前轮次")
                        break
                sleep_seconds = await self._get_poll_interval()
                if not self._is_running:
                    break
                if summary["rulesChecked"] == 0:
                    sleep_seconds = min(sleep_seconds, 5)
                await asyncio.sleep(sleep_seconds)
            except asyncio.CancelledError:
                raise
            except SearchRiskControlError as exc:
                reason = str(exc)
                self._last_error = reason
                logger.warning("monitor_loop_search_risk_auto_stopped reason=%s", reason)
                await self._finish_auto_stop(reason)
                self._last_error = reason
                await self._send_monitor_stop_alert(reason)
                break
            except AutoActionHaltError as exc:
                self._last_error = str(exc)
                logger.warning("monitor_loop_auto_halted reason=%s", exc)
                await asyncio.sleep(5)
            except Exception as exc:
                self._last_error = str(exc)
                logger.exception("monitor_loop_iteration_failed error=%s", exc)
                await asyncio.sleep(5)

    async def _get_poll_interval(self) -> int:
        db = SessionLocal()
        try:
            raw_value = self._load_system_config(db, "pollInterval") or "5"
            return max(3, int(raw_value))
        except ValueError:
            return 5
        finally:
            db.close()

    async def _remaining_runtime_seconds(self) -> float | None:
        if not self._started_at:
            return None
        db = SessionLocal()
        try:
            raw_value = self._load_system_config(db, "monitorAutoStopMinutes") or "0"
            limit_minutes = max(0, int(raw_value))
        except ValueError:
            limit_minutes = 0
        finally:
            db.close()
        if limit_minutes <= 0:
            return None
        elapsed_seconds = (datetime.now(UTC) - self._started_at).total_seconds()
        return limit_minutes * 60 - elapsed_seconds

    async def _finish_auto_stop(self, message: str) -> None:
        db = SessionLocal()
        try:
            latest_running = (
                db.query(models.MonitorRun)
                .filter(models.MonitorRun.status == "running")
                .order_by(models.MonitorRun.id.desc())
                .first()
            )
            if latest_running:
                complete_monitor_run(
                    latest_running,
                    summary={
                        "rulesChecked": latest_running.rules_checked or 0,
                        "itemsFetched": latest_running.items_fetched or 0,
                        "newItems": latest_running.new_items or 0,
                        "autoBargains": latest_running.auto_bargains or 0,
                        "autoLocks": latest_running.auto_locks or 0,
                    },
                    status="auto_stopped",
                    error_message=message,
                )
                db.commit()
        finally:
            db.close()

        self._is_running = False
        self._started_at = None
        self._last_error = None
        self._last_run_at = datetime.now(UTC)
        self._set_live_progress(active=False, phase="stopped", currentKeyword="")
        logger.info("monitor_auto_stopped reason=%s", message)

    async def _send_monitor_stop_alert(self, reason: str) -> None:
        result = await asyncio.to_thread(
            push_monitor_alert_notification,
            "监控已因账号风控自动停止",
            reason,
        )
        if result.delivered:
            logger.info("monitor_stop_alert_sent channel=%s", result.channel)
        else:
            logger.warning("monitor_stop_alert_failed detail=%s", result.detail)

    def _load_system_config(self, db, key: str) -> str:
        entry = db.query(models.SystemConfig).filter(models.SystemConfig.key == key).first()
        return entry.value if entry else ""

    def _build_notification_item_payload(self, db, original_item: dict) -> dict | None:
        from core.item_pipeline import serialize_item
        db_item = db.query(models.Item).filter(models.Item.id == original_item["id"]).first()
        if not db_item:
            return None
        return serialize_item(db_item)

    async def _process_rule_new_items(
        self,
        db,
        rule: models.MonitoringRule,
        new_items: list[dict],
        webhook_url: str,
        summary: dict,
    ) -> AutoActionHaltError | None:
        halt_error: AutoActionHaltError | None = None
        for item in new_items:
            self._sync_live_progress_from_summary(
                summary,
                active=True,
                phase="acting",
                currentKeyword=rule.keyword,
            )
            action_result = await self._handle_item(db, item, rule)
            if action_result == "deleted":
                logger.info("monitor_item_skipped_deleted item_id=%s keyword=%s", item["id"], rule.keyword)
                continue
            if action_result == "bargained":
                summary["autoBargains"] += 1
            elif action_result == "locked":
                summary["autoLocks"] += 1
            elif action_result in {"login_required", "risk_control"}:
                halt_error = AutoActionHaltError(f"执行动作失败，原因: {action_result}")

            # 逐条提交动作结果，避免监控运行时长时间占用 SQLite 写锁，
            # 阻塞手动操作（如标记同行、删除等）直到前端请求超时。
            db.commit()

            # 重新读取商品状态，保证通知卡片数据是最新的
            updated_item = self._build_notification_item_payload(db, item)
            if not updated_item:
                logger.info("monitor_notification_skipped_deleted item_id=%s keyword=%s", item["id"], rule.keyword)
                continue
            self._sync_live_progress_from_summary(
                summary,
                active=True,
                phase="notifying",
                currentKeyword=rule.keyword,
            )

            notification = await asyncio.to_thread(
                push_item_notification,
                updated_item,
                action_result,
                webhook_url,
                self._format_notification(updated_item, action_result),
            )
            if notification.delivered:
                logger.info(
                    "monitor_notification_sent item_id=%s channel=%s action_result=%s keyword=%s",
                    updated_item["id"],
                    notification.channel,
                    action_result,
                    rule.keyword,
                )
            else:
                logger.warning(
                    "monitor_notification_failed item_id=%s action_result=%s detail=%s keyword=%s",
                    updated_item["id"],
                    action_result,
                    notification.detail,
                    rule.keyword,
                )

            self._sync_live_progress_from_summary(
                summary,
                active=True,
                phase="acting",
                currentKeyword=rule.keyword,
            )

            if halt_error:
                break

        return halt_error

    async def _handle_item(self, db, item: dict, rule: models.MonitoringRule) -> str:
        db_item = db.query(models.Item).filter(models.Item.id == item["id"]).first()
        if not db_item:
            return "deleted"

        resolved_action = self._resolve_action(item, rule)

        if resolved_action == "lock":
            result = await auto_lock_order(item["id"])
            action_status = result.status
            update_item_action_state(
                db,
                item["id"],
                action_type="lock",
                status=action_status,
                order_url=result.target_url if result.target_url else None,
            )
            create_action_log(
                db,
                item_id=item["id"],
                keyword=item.get("keyword", ""),
                action_type="lock",
                status="success" if result.success else "failed",
                source="monitor",
                message=result.message,
            )
            if action_status in {"login_required", "risk_control"}:
                return action_status # Return status directly, let caller decide
            return action_status

        if resolved_action == "bargain":
            message = item.get("bargainMessage") or "你好，诚心想要，请问能稍微便宜点吗？"
            result = await auto_bargain(item["id"], message)
            action_status = result.status
            update_item_action_state(
                db,
                item["id"],
                action_type="bargain",
                status=action_status,
                chat_url=result.target_url if result.success else None,
            )
            create_action_log(
                db,
                item_id=item["id"],
                keyword=item.get("keyword", ""),
                action_type="bargain",
                status="success" if result.success else "failed",
                source="monitor",
                message=result.message,
            )
            if action_status in {"login_required", "risk_control"}:
                return action_status
            return action_status

        if resolved_action == "ignore":
            update_item_action_state(db, item["id"], action_type="ignore", status="ignored")
            create_action_log(
                db,
                item_id=item["id"],
                keyword=item.get("keyword", ""),
                action_type="ignore",
                status="success",
                source="monitor",
                message=f"AI建议忽略：{item.get('aiComment') or '风险较高'}",
            )
            return "ignored"

        update_item_action_state(db, item["id"], action_type="notify", status="notified")
        create_action_log(
            db,
            item_id=item["id"],
            keyword=item.get("keyword", ""),
            action_type="notify",
            status="success",
            source="monitor",
            message="监控器命中规则并记录通知事件",
        )
        return "notified"

    def _resolve_action(self, item: dict, rule: models.MonitoringRule) -> str:
        ai_action = item.get("aiAction") or "notify"
        risk_level = item.get("aiRiskLevel") or "medium"
        score = int(item.get("aiScore") or 0)

        if risk_level == "high" or ai_action == "ignore":
            return "ignore"

        lock_strategy = getattr(rule, "lock_strategy", "off") or "off"
        is_colleague = item.get("isColleague", False)
        
        hit_lock = False
        if lock_strategy == "all":
            hit_lock = True
        elif lock_strategy == "personal" and not is_colleague:
            hit_lock = True
        elif lock_strategy == "colleague" and is_colleague:
            hit_lock = True

        if hit_lock:
            return "lock"

        if rule.auto_bargain and ai_action in {"bargain", "lock"} and score >= 70:
            return "bargain"

        return "notify"

    def _format_notification(self, item: dict, action_result: str) -> str:
        return (
            f"关键词: {item['keyword']}\n"
            f"标题: {item['title']}\n"
            f"价格: {item['price']}\n"
            f"评分: {item['aiScore']}\n"
            f"动作结果: {action_result}\n"
            f"链接: {item.get('url') or '无'}"
        )


monitor_service = MonitorService()
