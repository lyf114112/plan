from __future__ import annotations

from ..automation_error import AutomationError


class IViewSelectAdapter:
    def __init__(self, page):
        self.page = page

    async def select(self, label_text: str, option_text: str, index: int = 0, required: bool = True) -> bool:
        option_text = str(option_text or "").strip()
        if not option_text:
            if required:
                raise AutomationError("网页必填缺失", f"字段「{label_text}」未提供下拉值")
            return False
        page = self.page
        try:
            await self._wait_old_panels_closed()
            dropdown_input = page.locator(
                f"xpath=//label[contains(text(), '{label_text}')]/following-sibling::div//div[contains(@class, 'ivu-select-selection')]"
            ).nth(index)
            await dropdown_input.click(timeout=5000)
            await page.wait_for_timeout(300)
            if await page.locator(".ivu-select-dropdown:visible").count() == 0:
                await dropdown_input.click(timeout=5000)
                await page.wait_for_timeout(300)
            panel = await self._wait_panel_with_options(label_text, option_text)
            options = panel.locator("li.ivu-select-item")
            count = await options.count()
            for i in range(count):
                opt = options.nth(i)
                text = (await opt.inner_text()).strip()
                if text == option_text or option_text in text:
                    try:
                        await opt.click(timeout=3000)
                    except Exception:
                        await opt.click(timeout=3000, force=True)
                    try:
                        await page.locator(".ivu-select-dropdown:visible").first.wait_for(state="hidden", timeout=3000)
                    except Exception:
                        await page.wait_for_timeout(300)
                    await page.wait_for_timeout(300)
                    return True
            await page.mouse.click(0, 0)
            raise AutomationError("下拉选项找不到", f"字段「{label_text}」找不到选项「{option_text}」")
        except AutomationError:
            raise
        except Exception as exc:
            raise AutomationError("下拉选项找不到", f"字段「{label_text}」选择「{option_text}」失败：{exc}") from exc

    async def exists(self, label_text: str) -> bool:
        count = await self.page.locator(f"xpath=//label[contains(text(), '{label_text}')]").count()
        return count > 0

    async def _wait_old_panels_closed(self) -> None:
        for _ in range(10):
            if await self.page.locator(".ivu-select-dropdown:visible").count() == 0:
                return
            await self.page.wait_for_timeout(150)
        try:
            await self.page.keyboard.press("Escape")
            await self.page.wait_for_timeout(200)
        except Exception:
            pass

    async def _wait_panel_with_options(self, label_text: str, option_text: str):
        page = self.page
        last_panel = None
        saw_options = False
        for _ in range(40):
            await page.wait_for_timeout(250)
            panels = page.locator(".ivu-select-dropdown:visible")
            if await panels.count() == 0:
                continue
            last_panel = panels.last
            options = last_panel.locator("li.ivu-select-item")
            count = await options.count()
            if count == 0:
                continue
            saw_options = True
            for i in range(count):
                text = (await options.nth(i).inner_text()).strip()
                if text == option_text or option_text in text:
                    return last_panel
        if saw_options and last_panel is not None:
            return last_panel
        raise AutomationError("下拉选项找不到", f"字段「{label_text}」下拉面板未出现或无选项，目标值「{option_text}」")
