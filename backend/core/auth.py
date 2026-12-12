from __future__ import annotations

import json
from datetime import UTC, datetime
from json import JSONDecodeError
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

import models

PROJECT_ROOT = Path(__file__).resolve().parents[2]
AUTH_FILE = PROJECT_ROOT / "config" / "auth.json"
AUTH_COOKIE_NAMES = {
    "dnk",
    "lgc",
    "munb",
    "sgcookie",
    "tracknick",
    "unb",
    "cookie1",
    "cookie17",
    "cookie21",
}


class AuthStateError(ValueError):
    pass


def load_storage_state_file(path: Path = AUTH_FILE) -> dict[str, Any]:
    if not path.exists():
        raise AuthStateError(f"登录态文件不存在: {path}")

    raw_content = path.read_text(encoding="utf-8").strip()
    if not raw_content:
        raise AuthStateError(f"登录态文件为空: {path}")

    try:
        state = json.loads(raw_content)
    except JSONDecodeError as exc:
        raise AuthStateError(f"登录态文件不是有效 JSON: {path}") from exc

    validate_storage_state(state)
    return state


def save_storage_state_file(state: dict[str, Any], path: Path = AUTH_FILE) -> None:
    validate_storage_state(state)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def validate_storage_state(state: dict[str, Any]) -> None:
    if not isinstance(state, dict):
        raise AuthStateError("登录态内容必须是对象")

    cookies = state.get("cookies")
    if not isinstance(cookies, list):
        raise AuthStateError("登录态缺少 cookies 列表")


def cookies_to_cookie_string(cookies: list[dict[str, Any]]) -> str:
    pairs = []
    for cookie in cookies:
        name = cookie.get("name")
        value = cookie.get("value")
        if name and value is not None:
            pairs.append(f"{name}={value}")
    return "; ".join(pairs)


def summarize_storage_state(state: dict[str, Any]) -> dict[str, Any]:
    cookies = state.get("cookies", [])
    domains = sorted({cookie.get("domain", "") for cookie in cookies if cookie.get("domain")})
    cookie_names = {str(cookie.get("name", "")).lower() for cookie in cookies if cookie.get("name")}
    has_goofish = any("goofish.com" in domain for domain in domains)
    has_taobao = any("taobao.com" in domain for domain in domains)
    has_auth_cookie = any(cookie_name in AUTH_COOKIE_NAMES for cookie_name in cookie_names)
    now_ts = datetime.now(UTC).timestamp()
    expirable_cookies = [cookie for cookie in cookies if isinstance(cookie.get("expires"), (int, float)) and cookie.get("expires", -1) > 0]
    expired_cookie_count = sum(1 for cookie in expirable_cookies if float(cookie.get("expires", 0)) <= now_ts)
    valid_cookie_count = sum(1 for cookie in expirable_cookies if float(cookie.get("expires", 0)) > now_ts)
    nearest_expiry = min(
        (datetime.fromtimestamp(float(cookie["expires"]), UTC) for cookie in expirable_cookies if float(cookie.get("expires", 0)) > now_ts),
        default=None,
    )
    return {
        "cookieCount": len(cookies),
        "expirableCookieCount": len(expirable_cookies),
        "expiredCookieCount": expired_cookie_count,
        "validCookieCount": valid_cookie_count,
        "originCount": len(state.get("origins", [])),
        "domains": domains,
        "hasGoofishCookie": has_goofish,
        "hasTaobaoCookie": has_taobao,
        "hasAuthCookie": has_auth_cookie,
        "nearestExpiryAt": serialize_datetime(nearest_expiry),
        "looksUsable": bool(cookies) and has_auth_cookie and (has_goofish or has_taobao) and (
            len(expirable_cookies) == 0 or valid_cookie_count > 0
        ),
    }


def serialize_datetime(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def ensure_utc_datetime(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def infer_login_status(summary: dict[str, Any]) -> str:
    if summary["looksUsable"]:
        return "valid"
    if summary["cookieCount"] and summary["expirableCookieCount"] and summary["validCookieCount"] == 0:
        return "expired"
    if summary["cookieCount"]:
        return "unknown"
    return "invalid"


def serialize_account(account: models.Account) -> dict[str, Any]:
    has_storage_state = bool(account.storage_state_json)
    has_cookie = bool(account.cookie_str)
    summary = None
    state = get_account_storage_state(account)
    feishu_bind_expires_at = ensure_utc_datetime(account.feishu_bind_token_expires_at)
    if state:
        summary = summarize_storage_state(state)
    return {
        "id": account.id,
        "name": account.name,
        "isActive": account.is_active,
        "loginStatus": account.login_status,
        "statusMessage": account.status_message or "",
        "riskLevel": account.risk_level or "unknown",
        "hasStorageState": has_storage_state,
        "hasCookie": has_cookie,
        "cookieCount": summary["cookieCount"] if summary else 0,
        "expiredCookieCount": summary["expiredCookieCount"] if summary else 0,
        "validCookieCount": summary["validCookieCount"] if summary else 0,
        "nearestExpiryAt": summary["nearestExpiryAt"] if summary else None,
        "looksUsable": summary["looksUsable"] if summary else False,
        "feishuBound": bool(account.feishu_open_id),
        "feishuUser": account.feishu_user_name,
        "feishuBindPending": bool(account.feishu_bind_token)
        and feishu_bind_expires_at
        and feishu_bind_expires_at > datetime.now(UTC),
        "lastUsed": serialize_datetime(account.last_used),
        "lastCheckedAt": serialize_datetime(account.last_checked_at),
        "createdAt": serialize_datetime(account.created_at),
        "updatedAt": serialize_datetime(account.updated_at),
    }


def upsert_account_from_storage_state(
    db: Session,
    state: dict[str, Any],
    *,
    name: str = "默认账号",
    account_id: int | None = None,
    is_active: bool = True,
) -> models.Account:
    validate_storage_state(state)
    now = datetime.now(UTC)
    storage_state_json = json.dumps(state, ensure_ascii=False)
    cookie_str = cookies_to_cookie_string(state.get("cookies", []))
    summary = summarize_storage_state(state)
    login_status = infer_login_status(summary)

    normalized_name = name.strip() or "默认账号"
    account = None
    if account_id is not None:
        account = db.query(models.Account).filter(models.Account.id == account_id).first()
        if not account:
            raise AuthStateError(f"目标账号不存在，无法覆盖更新: {account_id}")
    if account is None:
        account = db.query(models.Account).filter(models.Account.name == normalized_name).first()
    if account:
        account.name = normalized_name
        account.cookie_str = cookie_str
        account.storage_state_json = storage_state_json
        account.login_status = login_status
        account.status_message = "Cookie 登录态结构检测通过" if login_status == "valid" else "Cookie 登录态结构需要复核"
        account.risk_level = "unknown"
        account.is_active = is_active
        account.updated_at = now
    else:
        account = models.Account(
            name=normalized_name,
            cookie_str=cookie_str,
            storage_state_json=storage_state_json,
            login_status=login_status,
            status_message="Cookie 登录态结构检测通过" if login_status == "valid" else "Cookie 登录态结构需要复核",
            risk_level="unknown",
            is_active=is_active,
            created_at=now,
            updated_at=now,
        )
        db.add(account)

    return account


def import_auth_file_to_db(db: Session, *, name: str = "默认账号", is_active: bool = True) -> models.Account:
    state = load_storage_state_file()
    account = upsert_account_from_storage_state(db, state, name=name, is_active=is_active)
    db.commit()
    db.refresh(account)
    return account


def auto_import_auth_file_account(
    db: Session,
    *,
    name: str = "自动导入账号",
    refresh_existing: bool = True,
) -> models.Account | None:
    try:
        state = load_storage_state_file()
    except AuthStateError:
        return None

    summary = summarize_storage_state(state)
    if not summary["looksUsable"]:
        return None

    storage_state_json = json.dumps(state, ensure_ascii=False)
    cookie_str = cookies_to_cookie_string(state.get("cookies", []))

    existing = (
        db.query(models.Account)
        .filter(
            (models.Account.storage_state_json == storage_state_json)
            | (models.Account.cookie_str == cookie_str)
        )
        .first()
    )
    if existing:
        if refresh_existing:
            refresh_account_health(db, existing)
            db.commit()
            db.refresh(existing)
        return existing

    active_exists = get_active_account(db) is not None
    account = upsert_account_from_storage_state(db, state, name=name, is_active=not active_exists)
    db.commit()
    db.refresh(account)
    return account


def get_active_account(db: Session) -> models.Account | None:
    return (
        db.query(models.Account)
        .filter(models.Account.is_active.is_(True))
        .order_by(models.Account.updated_at.desc())
        .first()
    )


def has_usable_account(account: models.Account | None) -> bool:
    if not account:
        return False
    state = get_account_storage_state(account)
    if state:
        return summarize_storage_state(state)["looksUsable"]
    return False


def ensure_monitor_auth_ready(db: Session, *, name: str = "默认账号") -> models.Account:
    account = get_active_account(db)
    if has_usable_account(account):
        return account

    if account:
        refresh_account_health(db, account)
        db.commit()
        db.refresh(account)
        if has_usable_account(account):
            return account
        detail = account.status_message or "请前往账号中心重新登录后再启动自动监控"
        raise AuthStateError(f"当前激活账号“{account.name}”不可用：{detail}")

    try:
        state = load_storage_state_file()
    except AuthStateError as exc:
        raise AuthStateError("未检测到可用登录态，请前往账号中心重新登录闲鱼账号") from exc

    summary = summarize_storage_state(state)
    if not summary["looksUsable"]:
        raise AuthStateError("当前登录态未在闲鱼网页端真正生效，请前往账号中心重新登录闲鱼账号")

    account = upsert_account_from_storage_state(db, state, name=name, is_active=True)
    db.commit()
    db.refresh(account)
    return account


def get_account_storage_state(account: models.Account) -> dict[str, Any] | None:
    if not account.storage_state_json:
        return None
    try:
        state = json.loads(account.storage_state_json)
        validate_storage_state(state)
        return state
    except (JSONDecodeError, AuthStateError):
        return None


def refresh_account_health(db: Session, account: models.Account) -> models.Account:
    state = get_account_storage_state(account)
    if state:
        summary = summarize_storage_state(state)
        status = infer_login_status(summary)
    elif account.cookie_str:
        status = "unknown"
    else:
        status = "invalid"
    now = datetime.now(UTC)
    account.login_status = status
    account.status_message = {
        "valid": "Cookie 登录态结构检测通过，建议使用深度检测确认网页端状态",
        "expired": "Cookie 已过期，请重新登录",
        "unknown": "存在 Cookie，但无法仅凭本地结构确认网页登录态",
        "invalid": "未检测到可用 Cookie 或 storage state",
    }.get(status, "账号状态待确认")
    if not account.risk_level:
        account.risk_level = "unknown"
    account.last_checked_at = now
    account.updated_at = now
    db.flush()
    return account


def refresh_all_account_health(db: Session) -> list[models.Account]:
    accounts = db.query(models.Account).order_by(models.Account.updated_at.desc()).all()
    for account in accounts:
        refresh_account_health(db, account)
    db.commit()
    return accounts


def activate_account_record(db: Session, account: models.Account) -> models.Account:
    db.query(models.Account).update({models.Account.is_active: False})
    account.is_active = True
    account.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(account)
    return account


def rotate_active_account(db: Session) -> models.Account | None:
    accounts = refresh_all_account_health(db)
    eligible = [account for account in accounts if account.login_status in {"valid", "unknown"} and (account.storage_state_json or account.cookie_str)]
    if not eligible:
        return None

    current = next((account for account in eligible if account.is_active), None)
    if current is None:
        return activate_account_record(db, eligible[0])

    current_index = eligible.index(current)
    next_account = eligible[(current_index + 1) % len(eligible)]
    return activate_account_record(db, next_account)


def mark_account_used(db: Session, account: models.Account) -> None:
    now = datetime.now(UTC)
    account.last_used = now
    account.updated_at = now
    db.commit()


def update_account_status(
    db: Session,
    account: models.Account,
    status: str,
    *,
    message: str | None = None,
    risk_level: str | None = None,
) -> None:
    now = datetime.now(UTC)
    account.login_status = status
    if message is not None:
        account.status_message = message
    if risk_level is not None:
        account.risk_level = risk_level
    account.last_checked_at = now
    account.updated_at = now
    db.commit()


def delete_account_record(db: Session, account: models.Account) -> models.Account | None:
    was_active = account.is_active
    account_id = account.id
    db.delete(account)
    db.commit()

    if not was_active:
        return None

    replacement = (
        db.query(models.Account)
        .filter(models.Account.id != account_id)
        .order_by(models.Account.updated_at.desc())
        .first()
    )
    if replacement:
        return activate_account_record(db, replacement)
    return None
