from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from .config import AppConfig
from .models import SCENE_STATUS_LABELS
from .storage import Storage


RESULT_COLUMNS = ["创建状态", "是否创建成功", "创建失败原因"]


def export_result_excel(batch_id: int, storage: Storage, config: AppConfig) -> Path:
    batch = storage.get_batch(batch_id)
    if not batch:
        raise ValueError("批次不存在")
    upload_path = Path(batch["upload_path"])
    if not upload_path.exists():
        raise FileNotFoundError("原始上传文件不存在，无法导出")

    wb = load_workbook(upload_path)
    ws = choose_sheet1(wb.worksheets)
    headers = ensure_headers(ws, RESULT_COLUMNS)
    scenes = storage.get_scenes(batch_id, limit=100000)
    by_source_row = {int(scene["source_row"]): scene for scene in scenes if int(scene.get("source_row") or 0) > 1}

    for row_idx, scene in by_source_row.items():
        ws.cell(row=row_idx, column=headers["创建状态"], value=SCENE_STATUS_LABELS.get(scene["status"], scene["status"]))
        ws.cell(row=row_idx, column=headers["是否创建成功"], value="是" if scene["status"] in {"success", "skipped"} else "")
        ws.cell(row=row_idx, column=headers["创建失败原因"], value=scene.get("failure_reason") or "")

    config.export_dir.mkdir(parents=True, exist_ok=True)
    target = config.export_dir / f"batch_{batch_id}_result.xlsx"
    wb.save(target)
    wb.close()
    return target


def export_failures_csv(batch_id: int, storage: Storage, config: AppConfig) -> Path:
    batch = storage.get_batch(batch_id)
    if not batch:
        raise ValueError("批次不存在")
    scenes = storage.get_scenes(batch_id, status="failed", limit=100000)
    config.export_dir.mkdir(parents=True, exist_ok=True)
    target = config.export_dir / f"batch_{batch_id}_failures.csv"
    with target.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["序号", "场景名称", "失败类型", "失败原因", "场景类型", "项目业态", "服务阶段"])
        for idx, scene in enumerate(scenes, start=1):
            writer.writerow([
                idx,
                scene.get("name", ""),
                scene.get("failure_type", ""),
                scene.get("failure_reason", ""),
                scene.get("scene_type", ""),
                scene.get("project_format", ""),
                scene.get("phase", ""),
            ])
    return target


def choose_sheet1(worksheets) -> Any:
    for ws in worksheets:
        if "场景清单" in ws.title or ws.title in {"工作表1", "Sheet1"}:
            return ws
    return worksheets[0]


def ensure_headers(ws, required: list[str]) -> dict[str, int]:
    headers: dict[str, int] = {}
    max_col = ws.max_column
    for col in range(1, max_col + 1):
        value = ws.cell(row=1, column=col).value
        if value:
            headers[str(value).strip()] = col
    next_col = max_col + 1
    for name in required:
        if name not in headers:
            headers[name] = next_col
            ws.cell(row=1, column=next_col, value=name)
            next_col += 1
    return headers
