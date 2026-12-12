"""浏览器会话管理接口（未实现）。

开源骨架不包含真实浏览器驱动。部署方需在此实现：
- 启动/复用带登录态的浏览器上下文
- 为 monitor（采集）与 action（操作）分别维护独立 profile
- 关闭与异常回收
"""

from __future__ import annotations

from core.logging_config import get_logger

logger = get_logger("crawler")


class BrowserManager:
    """浏览器管理器占位实现。

    保持与业务层约定的方法签名，启动时仅记录日志，不做任何浏览器操作。
    """

    def __init__(self, profile_namespace: str = "monitor") -> None:
        self.profile_namespace = profile_namespace
        self.is_running = False

    async def start(self, *, force_rebuild: bool = False) -> None:
        logger.warning(
            "adapter_not_implemented action=browser_start profile=%s force_rebuild=%s",
            self.profile_namespace,
            force_rebuild,
        )
        self.is_running = False

    async def stop(self) -> None:
        self.is_running = False


browser_manager = BrowserManager(profile_namespace="monitor")
action_browser_manager = BrowserManager(profile_namespace="action")
