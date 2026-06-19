from __future__ import annotations

from ..automation_error import AutomationError
from .iview_select import IViewSelectAdapter


class NodeFieldAdapter:
    def __init__(self, page):
        self.page = page
        self.select = IViewSelectAdapter(page)

    async def fill_if_present(self, node_value: str) -> bool:
        await self.page.wait_for_timeout(500)
        exists = await self.select.exists("节点")
        node_value = str(node_value or "").strip()
        if not exists:
            return False
        if not node_value:
            raise AutomationError("网页要求填写节点", "网页出现节点字段，但 Excel 节点为空")
        try:
            await self.select.select("节点", node_value, required=True)
            return True
        except AutomationError as exc:
            if exc.failure_type == "下拉选项找不到":
                raise AutomationError("节点选项不存在", f"节点选项不存在：{node_value}") from exc
            raise
