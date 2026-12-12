from __future__ import annotations

import asyncio
import json
from json import JSONDecodeError
from typing import Callable

IM_HOME_URL = "https://www.goofish.com/im"
IM_LOGINUSER_API = "mtop.taobao.idlemessage.pc.loginuser.get"
IM_LOGIN_TEXT_MARKERS = (
    "请先登录",
    "扫码登录",
    "登录后可以",
    "账号登录",
    "短信登录",
)


def is_im_login_payload_ready(payload: dict) -> bool:
    ret = [str(entry) for entry in (payload.get("ret") or [])]
    if any("FAIL_" in entry for entry in ret):
        return False

    data = payload.get("data") or {}
    if not isinstance(data, dict):
        return False

    return bool(data.get("userId") or data.get("mainUserId") or data)


async def wait_for_im_login_ready(
    context,
    *,
    timeout_seconds: float = 45,
    logger=None,
    on_progress: Callable[[str], None] | None = None,
) -> bool:
    page = await context.new_page()
    loop = asyncio.get_running_loop()
    deadline = loop.time() + max(5, timeout_seconds)
    attempt = 0

    def report(message: str) -> None:
        if callable(on_progress):
            on_progress(message)

    try:
        attempt += 1
        report("网页登录成功，正在检测 IM 登录态")
        try:
            await page.goto(IM_HOME_URL, wait_until="domcontentloaded", timeout=30000)
        except Exception as exc:
            if logger:
                logger.warning("im_login_page_open_failed attempt=%s error=%s", attempt, exc)
            return False

        while loop.time() < deadline:
            timeout_ms = max(800, int((deadline - loop.time()) * 1000))
            try:
                response = await page.wait_for_response(
                    lambda resp: IM_LOGINUSER_API in resp.url,
                    timeout=min(timeout_ms, 5000),
                )
                payload = json.loads(await response.text())
                if is_im_login_payload_ready(payload):
                    if logger:
                        logger.info("im_login_ready attempt=%s payload=%s", attempt, payload)
                    return True
                if logger:
                    logger.info("im_login_not_ready attempt=%s payload=%s", attempt, payload)
            except JSONDecodeError as exc:
                if logger:
                    logger.warning("im_login_payload_decode_failed attempt=%s error=%s", attempt, exc)
            except Exception as exc:
                if logger:
                    logger.warning("im_login_wait_response_failed attempt=%s error=%s", attempt, exc)

            try:
                body_text = await page.locator("body").inner_text(timeout=2000)
            except Exception:
                body_text = ""
            if any(marker in body_text for marker in IM_LOGIN_TEXT_MARKERS):
                report("请在浏览器窗口中完成 IM 登录确认")

            await asyncio.sleep(1.2)
        return False
    finally:
        await page.close()
