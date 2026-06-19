from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from .automation_error import AutomationError
from .adapters.completion_time import CompletionTimeAdapter
from .adapters.form_field import FormFieldAdapter
from .adapters.iview_select import IViewSelectAdapter
from .adapters.node_field import NodeFieldAdapter
from .adapters.org_tree import OrgTreeAdapter
from .adapters.step_table import StepTableAdapter
from .adapters.submit_result import SubmitResultDetector

LogFn = Callable[[str, str], Awaitable[None]]


class ScenarioCreator:
    def __init__(self, page, log: LogFn | None = None):
        self.page = page
        self.log = log
        self.select = IViewSelectAdapter(page)
        self.form = FormFieldAdapter(page)
        self.completion_time = CompletionTimeAdapter(page)
        self.node = NodeFieldAdapter(page)
        self.steps = StepTableAdapter(page)
        self.org = OrgTreeAdapter(page)
        self.submitter = SubmitResultDetector(page)

    async def create(self, scene: dict[str, Any], steps: list[dict[str, Any]]) -> None:
        fields = scene.get("fields") or {}
        name = fields.get("场景名称") or scene.get("name") or ""
        await self.info(f"开始创建场景：{name}")

        await self.select_required("场景类型", fields)
        await self.select_required("场景业务归口", fields)
        await self.select_required("场景业务类", fields)
        await self.select_required("适配项目来源", fields)
        await self.select_required("服务项目类型", fields)
        await self.select_required("项目业态", fields)
        await self.select_required("服务阶段", fields)
        await self.node.fill_if_present(fields.get("节点") or "")

        await self.form.fill_text("场景名称", name, required=True)
        await self.form.fill_text("准备物料", fields.get("准备物料") or "", required=False)
        await self.form.fill_text("准备工具", fields.get("准备工具") or "", required=False)
        await self.form.fill_text("标准工时", fields.get("标准工时") or "", required=False)
        await self.completion_time.fill(
            fields.get("最晚完成时间类型") or "自定义",
            fields.get("最晚完成时间数值") or "",
            fields.get("最晚完成时间单位") or "天",
        )
        await self.org.choose(fields.get("可见组织") or "")
        await self.form.fill_textarea("场景说明", fields.get("场景说明") or "", required=False)
        await self.steps.fill_steps(steps)
        await self.submitter.submit()
        await self.info(f"场景创建成功：{name}")

    async def select_required(self, label: str, fields: dict[str, Any]) -> None:
        value = fields.get(label) or ""
        await self.info(f"选择{label}：{value}")
        await self.select.select(label, value, required=True)

    async def info(self, message: str) -> None:
        if self.log:
            await self.log("info", message)
