from __future__ import annotations

from ..automation_error import AutomationError
from .form_field import FormFieldAdapter
from .iview_select import IViewSelectAdapter


class CompletionTimeAdapter:
    def __init__(self, page):
        self.page = page
        self.select = IViewSelectAdapter(page)
        self.form = FormFieldAdapter(page)

    async def fill(self, type_value: str, number_value: str, unit_value: str) -> None:
        type_value = str(type_value or "自定义").strip() or "自定义"
        unit_value = str(unit_value or "天").strip() or "天"
        number_value = str(number_value or "").strip()
        if not number_value:
            raise AutomationError("时间控件不合法", "最晚完成时间数值为空")
        try:
            as_int = int(float(number_value))
        except ValueError as exc:
            raise AutomationError("时间控件不合法", f"最晚完成时间数值不是整数：{number_value}") from exc
        if as_int < 1 or as_int > 1000:
            raise AutomationError("时间控件不合法", f"最晚完成时间数值应为 1-1000：{as_int}")
        await self.select.select("最晚完成时间", type_value, index=0, required=True)
        await self.form.fill_number("最晚完成时间", str(as_int), required=True)
        await self.select.select("最晚完成时间", unit_value, index=1, required=True)
