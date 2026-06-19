from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from .automation_error import AutomationError
from .config import AppConfig


@dataclass
class ConnectedBrowser:
    playwright: Any
    browser: Any

    async def close(self) -> None:
        try:
            await self.browser.close()
        finally:
            await self.playwright.stop()


class BrowserConnector:
    def __init__(self, config: AppConfig):
        self.config = config

    def status(self) -> dict[str, Any]:
        try:
            with urllib.request.urlopen(self.config.chrome_version_url, timeout=2) as response:
                data = json.loads(response.read().decode("utf-8"))
            ws_url = data.get("webSocketDebuggerUrl")
            return {
                "connected": bool(ws_url),
                "webSocketDebuggerUrl": ws_url,
                "browser": data.get("Browser", ""),
                "message": "Chrome 调试端口可访问" if ws_url else "Chrome 调试端口响应中缺少 webSocketDebuggerUrl",
            }
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            return {
                "connected": False,
                "webSocketDebuggerUrl": "",
                "browser": "",
                "message": f"无法访问 127.0.0.1:9222，请启动调试 Chrome：{exc}",
            }

    async def connect(self) -> ConnectedBrowser:
        status = self.status()
        if not status.get("connected"):
            raise AutomationError("Chrome 连接失败", status.get("message") or "无法连接调试 Chrome")
        from playwright.async_api import async_playwright

        playwright = await async_playwright().start()
        try:
            browser = await playwright.chromium.connect_over_cdp(status["webSocketDebuggerUrl"])
        except Exception:
            await playwright.stop()
            raise
        return ConnectedBrowser(playwright=playwright, browser=browser)

    async def ensure_plan_page(self, browser: Any):
        for context in browser.contexts:
            for page in context.pages:
                if "plan.ienjoys.com" in page.url:
                    return page
        context = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = await context.new_page()
        await page.goto(self.config.plan_url, wait_until="domcontentloaded", timeout=15000)
        return page
