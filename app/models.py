from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any


RESULT_TYPE_LABELS: dict[str, str] = {
    "0": "文字",
    "1": "图片",
    "2": "判断",
    "3": "文档",
    "4": "拍照",
    "5": "填写表单",
    "6": "扫码",
}

SCENE_STATUS_LABELS: dict[str, str] = {
    "pending": "待创建",
    "processing": "创建中",
    "success": "创建成功",
    "failed": "创建失败",
    "skipped": "已创建跳过",
    "invalid": "结构异常",
}

BATCH_STATUS_LABELS: dict[str, str] = {
    "imported": "已导入",
    "ready": "待创建",
    "running": "创建中",
    "paused": "已暂停",
    "completed": "已完成",
    "failed_with_errors": "存在失败",
}

REQUIRED_SHEET1_COLUMNS = ["场景名称"]
REQUIRED_SHEET2_COLUMNS = ["场景名称", "步骤", "结果类型"]

SCENE_FIELDS = [
    "场景类型",
    "场景业务归口",
    "场景业务类",
    "适配项目来源",
    "服务项目类型",
    "项目业态",
    "服务阶段",
    "节点",
    "场景名称",
    "准备物料",
    "准备工具",
    "标准工时",
    "最晚完成时间类型",
    "最晚完成时间数值",
    "最晚完成时间单位",
    "可见组织",
    "场景说明",
    "创建状态",
    "是否创建成功",
    "创建失败原因",
]


@dataclass
class ValidationItem:
    label: str
    status: str = "pass"

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass
class ImportResult:
    batch_id: int
    validation_items: list[ValidationItem]
    stats: dict[str, int]
    sheet1_preview: list[dict[str, Any]]
    sheet2_preview: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "validationItems": [item.to_dict() for item in self.validation_items],
            "stats": self.stats,
            "sheet1Preview": self.sheet1_preview,
            "sheet2Preview": self.sheet2_preview,
        }


@dataclass
class ScenarioData:
    source_row: int
    fields: dict[str, Any]
    status: str = "pending"
    failure_reason: str = ""
    steps: list[dict[str, Any]] = field(default_factory=list)

    @property
    def name(self) -> str:
        return str(self.fields.get("场景名称") or "").strip()


@dataclass
class ExecutionEvent:
    level: str
    message: str
    scene_id: int | None = None
    failure_type: str = ""
    created_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    if text.lower() == "none":
        return ""
    return text


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")
