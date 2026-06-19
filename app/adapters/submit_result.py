from __future__ import annotations

from ..automation_error import AutomationError


class SubmitResultDetector:
    def __init__(self, page):
        self.page = page

    async def submit(self) -> None:
        page = self.page
        try:
            create_btn = page.locator("button").filter(has_text="立即创建").first
            await create_btn.click(timeout=5000)
            try:
                await page.wait_for_function(
                    """() => {
                        const errors = document.querySelectorAll('.ivu-form-item-error-tip');
                        if (errors.length > 0) return 'error';
                        if (!window.location.hash.includes('createScenes')) return 'navigated';
                        return false;
                    }""",
                    timeout=8000,
                )
            except Exception:
                await page.wait_for_timeout(800)
        except Exception as exc:
            raise AutomationError("提交失败", f"点击立即创建失败：{exc}") from exc

        error_tips = page.locator(".ivu-form-item-error-tip")
        err_count = await error_tips.count()
        if err_count > 0:
            messages = []
            for i in range(min(err_count, 10)):
                text = (await error_tips.nth(i).inner_text()).strip()
                if text:
                    messages.append(text)
            message = "；".join(messages) if messages else "网页返回必填校验错误"
            raise AutomationError("网页必填缺失", message)
        if "createScenes" in page.url:
            raise AutomationError("提交失败", "提交后仍停留在新建场景页，无法确认创建成功")
