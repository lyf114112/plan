from __future__ import annotations

from ..automation_error import AutomationError


class OrgTreeAdapter:
    def __init__(self, page):
        self.page = page

    async def choose(self, org_name: str) -> None:
        org_name = str(org_name or "").strip()
        if not org_name:
            raise AutomationError("组织选择失败", "可见组织为空")
        page = self.page
        try:
            org_btn = page.locator(
                "xpath=//label[contains(text(), '可见组织')]/following-sibling::div//div[contains(@class, 'gem-choose-button-multiple')]"
            ).first
            await org_btn.click(timeout=3000)
            modal = page.locator(".ivu-modal-content").filter(has_text="请选择组织").first
            await modal.wait_for(state="visible", timeout=8000)
            org_li = modal.locator("ul.ztree li").filter(has_text=org_name).first
            await org_li.wait_for(state="visible", timeout=8000)
            checkbox = org_li.locator("span.button.chk").first
            try:
                await checkbox.click(timeout=3000)
            except Exception:
                await org_li.locator("a[treenode_a]").first.click(timeout=3000)
            confirm_btn = modal.locator("button").filter(has_text="确认").first
            await confirm_btn.click(timeout=5000)
            try:
                await modal.wait_for(state="hidden", timeout=3000)
            except Exception:
                await page.wait_for_timeout(500)
            try:
                await page.locator(".ivu-modal-mask:visible").wait_for(state="hidden", timeout=3000)
            except Exception:
                await page.wait_for_timeout(500)
        except AutomationError:
            raise
        except Exception as exc:
            raise AutomationError("组织选择失败", f"选择可见组织「{org_name}」失败：{exc}") from exc
