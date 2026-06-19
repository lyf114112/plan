from __future__ import annotations

from typing import Any

from .automation_error import AutomationError
from .config import AppConfig


class PageNavigator:
    def __init__(self, browser: Any, config: AppConfig):
        self.browser = browser
        self.config = config

    async def find_list_page(self):
        for context in self.browser.contexts:
            for page in context.pages:
                if await self._is_list_page(page):
                    return page
        plan_page = await self._get_or_open_plan_page()
        try:
            await plan_page.goto(f"{self.config.plan_url}/#/scenes", wait_until="domcontentloaded", timeout=15000)
        except Exception:
            pass
        if await self._is_list_page(plan_page):
            return plan_page
        raise AutomationError("Chrome 连接失败", "未找到场景管理列表页，请在调试 Chrome 中登录并进入 场景和计划 > 场景管理")

    async def open_create_page(self):
        list_page = await self.find_list_page()
        try:
            await list_page.locator("button").filter(has_text="新建场景").first.click(timeout=5000)
        except Exception as exc:
            raise AutomationError("提交失败", f"点击新建场景失败：{exc}") from exc
        for _ in range(40):
            for context in self.browser.contexts:
                for page in context.pages:
                    if await self._is_create_page(page):
                        return page
            await list_page.wait_for_timeout(250)
        raise AutomationError("提交失败", "点击新建场景后未识别到新建场景页面")

    async def close_create_pages(self) -> None:
        for context in self.browser.contexts:
            for page in list(context.pages):
                if "createScenes" in page.url:
                    try:
                        await page.close()
                    except Exception:
                        pass

    async def _get_or_open_plan_page(self):
        for context in self.browser.contexts:
            for page in context.pages:
                if "plan.ienjoys.com" in page.url:
                    return page
        context = self.browser.contexts[0] if self.browser.contexts else await self.browser.new_context()
        page = await context.new_page()
        await page.goto(self.config.plan_url, wait_until="domcontentloaded", timeout=15000)
        return page

    async def _is_list_page(self, page) -> bool:
        if "scenes" not in page.url or "createScenes" in page.url:
            return False
        try:
            return await page.locator("button").filter(has_text="新建场景").count() > 0
        except Exception:
            return False

    async def _is_create_page(self, page) -> bool:
        if "createScenes" not in page.url:
            return False
        try:
            if await page.locator("button").filter(has_text="立即创建").count() == 0:
                return False
            required_labels = ["场景类型", "场景业务归口", "场景业务类", "适配项目来源", "服务项目类型", "项目业态", "场景名称", "可见组织"]
            for label in required_labels:
                if await page.locator(f"xpath=//label[contains(text(), '{label}')]").count() == 0:
                    return False
            return True
        except Exception:
            return False
