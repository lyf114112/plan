from __future__ import annotations

from ..automation_error import AutomationError
from ..models import RESULT_TYPE_LABELS


class StepTableAdapter:
    def __init__(self, page):
        self.page = page

    async def fill_steps(self, steps: list[dict]) -> None:
        if not steps:
            raise AutomationError("步骤填写失败", "该场景没有关联到任何步骤")
        page = self.page
        rows = page.locator(".step-table-item")
        current_count = await rows.count()
        target_count = len(steps)
        add_btn = page.locator("button").filter(has_text="点击添加步骤").first
        while current_count < target_count:
            try:
                try:
                    await add_btn.click(timeout=3000)
                except Exception:
                    await page.wait_for_timeout(500)
                    await add_btn.click(timeout=3000, force=True)
                await rows.nth(current_count).wait_for(state="attached", timeout=3000)
            except Exception as exc:
                raise AutomationError("步骤填写失败", f"添加步骤行失败，当前 {current_count}，目标 {target_count}：{exc}") from exc
            current_count = await rows.count()
        if current_count < target_count:
            raise AutomationError("步骤填写失败", f"步骤行数量不足，当前 {current_count}，目标 {target_count}")

        for idx, step in enumerate(steps):
            row = rows.nth(idx)
            step_text = str(step.get("step_text") or "").strip()
            if not step_text:
                raise AutomationError("步骤填写失败", f"第 {idx + 1} 个步骤文本为空")
            try:
                await row.locator("textarea").first.fill(step_text, timeout=3000)
            except Exception as exc:
                raise AutomationError("步骤填写失败", f"第 {idx + 1} 个步骤文本填写失败：{exc}") from exc
            for code in step.get("result_codes") or []:
                label = RESULT_TYPE_LABELS.get(str(code))
                if not label:
                    raise AutomationError("步骤填写失败", f"第 {idx + 1} 个步骤结果类型编码无效：{code}")
                try:
                    checkbox = row.locator("label.ivu-checkbox-wrapper").filter(has_text=label).first
                    try:
                        await checkbox.click(timeout=3000)
                    except Exception:
                        await checkbox.click(timeout=3000, force=True)
                except Exception as exc:
                    raise AutomationError("步骤填写失败", f"第 {idx + 1} 个步骤找不到结果类型「{label}」：{exc}") from exc
