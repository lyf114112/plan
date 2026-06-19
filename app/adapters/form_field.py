from __future__ import annotations

from ..automation_error import AutomationError


class FormFieldAdapter:
    def __init__(self, page):
        self.page = page

    async def fill_text(self, label_text: str, value: str, required: bool = False) -> bool:
        value = str(value or "").strip()
        if not value:
            if required:
                raise AutomationError("网页必填缺失", f"字段「{label_text}」为空")
            return False
        locator = self.page.locator(
            f"xpath=//label[contains(text(), '{label_text}')]/following-sibling::div//input[@type='text']"
        ).first
        try:
            await locator.fill(value, timeout=3000)
            return True
        except Exception as exc:
            raise AutomationError("网页必填缺失", f"填写字段「{label_text}」失败：{exc}") from exc

    async def fill_textarea(self, label_text: str, value: str, required: bool = False) -> bool:
        value = str(value or "").strip()
        if not value:
            if required:
                raise AutomationError("网页必填缺失", f"字段「{label_text}」为空")
            return False
        locator = self.page.locator(
            f"xpath=//label[contains(text(), '{label_text}')]/following-sibling::div//textarea"
        ).first
        try:
            await locator.fill(value, timeout=3000)
            return True
        except Exception as exc:
            raise AutomationError("网页必填缺失", f"填写文本域「{label_text}」失败：{exc}") from exc

    async def fill_number(self, label_text: str, value: str, required: bool = False) -> bool:
        value = str(value or "").strip()
        if not value:
            if required:
                raise AutomationError("时间控件不合法", f"字段「{label_text}」数字值为空")
            return False
        locator = self.page.locator(
            f"xpath=//label[contains(text(), '{label_text}')]/following-sibling::div//input[contains(@class, 'ivu-input-number-input')]"
        ).first
        try:
            await locator.fill(value, timeout=3000)
            return True
        except Exception as exc:
            raise AutomationError("时间控件不合法", f"填写数字字段「{label_text}」失败：{exc}") from exc
