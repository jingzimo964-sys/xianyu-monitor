from __future__ import annotations

import os
import urllib.parse


def normalize_web_url(url: str | None) -> str:
    if not url:
        return ""
    if url.startswith("fleamarket://"):
        item_id = extract_query_param(url, "id")
        if item_id:
            return f"https://www.goofish.com/item?id={item_id}"
    if url.startswith("//"):
        return f"https:{url}"
    return url


def extract_query_param(url: str | None, name: str) -> str:
    if not url:
        return ""
    parsed = urllib.parse.urlparse(url)
    values = urllib.parse.parse_qs(parsed.query).get(name) or [""]
    return values[0].strip()


def build_mobile_item_url(*, item_id: str = "", item_url: str = "") -> str:
    resolved_item_id = (item_id or "").strip() or extract_query_param(item_url, "id")
    if resolved_item_id:
        return f"fleamarket://item?id={resolved_item_id}"
    if (item_url or "").startswith("fleamarket://"):
        return item_url.strip()
    return ""


def get_public_base_url() -> str:
    return os.environ.get("XIANYU_PUBLIC_BASE_URL", "").strip().rstrip("/")


def build_mobile_chat_bridge_url(
    chat_url: str | None,
    *,
    item_id: str = "",
    item_url: str = "",
    public_base_url: str | None = None,
) -> str:
    normalized_chat_url = normalize_web_url(chat_url.strip()) if chat_url else ""
    resolved_item_id = (
        (item_id or "").strip()
        or extract_query_param(normalized_chat_url, "itemId")
        or extract_query_param(normalized_chat_url, "id")
        or extract_query_param(item_url, "id")
    )
    if not resolved_item_id:
        return ""

    resolved_public_base_url = (public_base_url or get_public_base_url()).strip().rstrip("/")
    if not resolved_public_base_url:
        return ""

    params = {"itemId": resolved_item_id}
    peer_user_id = extract_query_param(normalized_chat_url, "peerUserId")
    if peer_user_id:
        params["peerUserId"] = peer_user_id

    normalized_item_url = normalize_web_url(item_url)
    if normalized_chat_url:
        params["chatUrl"] = normalized_chat_url
    if normalized_item_url:
        params["itemUrl"] = normalized_item_url

    item_scheme = build_mobile_item_url(item_id=resolved_item_id, item_url=normalized_item_url)
    if item_scheme:
        params["itemScheme"] = item_scheme

    return f"{resolved_public_base_url}/api/feishu/open/xianyu-chat?{urllib.parse.urlencode(params)}"


def build_mobile_chat_url(chat_url: str | None) -> str:
    if not chat_url:
        return ""
    raw_url = chat_url.strip()
    if raw_url.startswith("fleamarket://"):
        return ""

    normalized_url = normalize_web_url(raw_url)
    item_id = extract_query_param(normalized_url, "itemId") or extract_query_param(normalized_url, "id")
    peer_user_id = extract_query_param(normalized_url, "peerUserId")
    if not item_id:
        return ""

    params = {"itemId": item_id}
    if peer_user_id:
        params["peerUserId"] = peer_user_id
    # Xianyu's public PC bundle only exposes web IM links. The previously
    # guessed fleamarket://im route opens the app update page on mobile.
    return f"https://www.goofish.com/im?{urllib.parse.urlencode(params)}"


def build_mobile_order_url(order_url: str | None) -> str:
    return normalize_web_url(order_url)
