from __future__ import annotations

import shutil
from collections import defaultdict
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from .config import AppConfig
from .models import (
    REQUIRED_SHEET1_COLUMNS,
    REQUIRED_SHEET2_COLUMNS,
    RESULT_TYPE_LABELS,
    SCENE_FIELDS,
    ImportResult,
    ValidationItem,
    clean_text,
)
from .storage import Storage


class ExcelImportError(ValueError):
    pass


def import_excel_bytes(file_bytes: bytes, file_name: str, storage: Storage, config: AppConfig) -> ImportResult:
    validate_file(file_bytes, file_name, config)
    upload_path = save_upload(file_bytes, file_name, config.upload_dir)
    parsed = parse_excel(upload_path)
    validation_dicts = [item.to_dict() for item in parsed["validation_items"]]
    batch_id = storage.create_batch(file_name=file_name, upload_path=str(upload_path), file_size=len(file_bytes), validation_items=validation_dicts)

    scene_ids: dict[str, int] = {}
    for scenario in parsed["scenarios"]:
        scene_id = storage.insert_scene(batch_id, scenario)
        if scenario["name"] and scenario["name"] not in scene_ids:
            scene_ids[scenario["name"]] = scene_id

    all_steps = []
    for step in parsed["steps"]:
        scene_id = scene_ids.get(step.get("scene_name", ""))
        all_steps.append({**step, "scene_id": scene_id})
    for step in all_steps:
        storage.insert_steps(batch_id, step.get("scene_id"), [step])

    storage.update_batch_stats(batch_id, parsed["stats"], validation_dicts)
    storage.recalc_batch_counts(batch_id)
    payload = storage.get_batch_payload(batch_id)
    if payload is None:
        raise ExcelImportError("导入后无法读取批次数据")
    return ImportResult(
        batch_id=batch_id,
        validation_items=parsed["validation_items"],
        stats=payload["stats"],
        sheet1_preview=payload["sheet1Preview"],
        sheet2_preview=payload["sheet2Preview"],
    )


def validate_file(file_bytes: bytes, file_name: str, config: AppConfig) -> None:
    if not file_name.lower().endswith(".xlsx"):
        raise ExcelImportError("仅支持 .xlsx 文件")
    if len(file_bytes) == 0:
        raise ExcelImportError("上传文件为空")
    if len(file_bytes) > config.max_excel_size:
        raise ExcelImportError("文件超过 10MB 限制")


def save_upload(file_bytes: bytes, file_name: str, upload_dir: Path) -> Path:
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file_name).name.replace("/", "_").replace("\\", "_")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path = upload_dir / f"{stamp}_{safe_name}"
    with path.open("wb") as f:
        f.write(file_bytes)
    return path


def parse_excel(path: Path | str) -> dict[str, Any]:
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:
        raise ExcelImportError(f"无法读取 Excel：{exc}") from exc

    if len(wb.worksheets) < 2:
        wb.close()
        raise ExcelImportError("Excel 至少需要包含表一和表二")

    sheet1, sheet2, sheet_warnings = choose_sheets(wb.worksheets)
    headers1 = read_headers(sheet1)
    headers2 = read_headers(sheet2)
    validation_items = build_initial_validation(headers1, headers2, sheet1.title, sheet2.title, sheet_warnings)

    missing_sheet1 = [col for col in REQUIRED_SHEET1_COLUMNS if col not in headers1]
    missing_sheet2 = [col for col in REQUIRED_SHEET2_COLUMNS if col not in headers2]
    if missing_sheet1 or missing_sheet2:
        wb.close()
        return {
            "validation_items": validation_items,
            "scenarios": [],
            "steps": [],
            "stats": empty_stats(),
        }

    scenarios, name_to_index, missing_name_rows = parse_sheet1(sheet1, headers1)
    steps, step_stats = parse_sheet2(sheet2, headers2, set(name_to_index.keys()))

    steps_by_scene: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for step in steps:
        if step.get("scene_name") in name_to_index:
            steps_by_scene[step["scene_name"]].append(step)

    for scenario in scenarios:
        scenario["steps"] = steps_by_scene.get(scenario["name"], [])

    stats = {
        "totalScenes": len(scenarios),
        "pendingCount": sum(1 for s in scenarios if s["status"] == "pending"),
        "successCount": sum(1 for s in scenarios if s["status"] == "success"),
        "failedCount": sum(1 for s in scenarios if s["status"] == "failed"),
        "skippedCount": sum(1 for s in scenarios if s["status"] == "skipped"),
        "invalidCount": sum(1 for s in scenarios if s["status"] == "invalid"),
        "totalSteps": len(steps),
        "linkedSteps": step_stats["linked_steps"],
        "unlinkedSteps": step_stats["unlinked_steps"],
        "resultTypeErrorCount": step_stats["result_type_error_count"],
        "missingNameRows": missing_name_rows,
    }

    validation_items.extend(build_data_validation(stats, step_stats))
    wb.close()
    return {"validation_items": validation_items, "scenarios": scenarios, "steps": steps, "stats": stats}


def empty_stats() -> dict[str, int]:
    return {
        "totalScenes": 0,
        "pendingCount": 0,
        "successCount": 0,
        "failedCount": 0,
        "skippedCount": 0,
        "invalidCount": 0,
        "totalSteps": 0,
        "linkedSteps": 0,
        "unlinkedSteps": 0,
        "resultTypeErrorCount": 0,
        "missingNameRows": 0,
    }


def choose_sheets(worksheets) -> tuple[Any, Any, list[str]]:
    warnings: list[str] = []
    sheet1 = None
    sheet2 = None
    for ws in worksheets:
        title = ws.title
        if sheet1 is None and ("场景清单" in title or title in {"工作表1", "Sheet1"}):
            sheet1 = ws
        if sheet2 is None and ("步骤" in title or title in {"工作表2", "Sheet2"}):
            sheet2 = ws
    if sheet1 is None:
        sheet1 = worksheets[0]
        warnings.append(f"未按名称找到表一，已使用第一张表：{sheet1.title}")
    if sheet2 is None:
        candidates = [ws for ws in worksheets if ws is not sheet1]
        sheet2 = candidates[0] if candidates else worksheets[1]
        warnings.append(f"未按名称找到表二，已使用第二张表：{sheet2.title}")
    return sheet1, sheet2, warnings


def read_headers(ws) -> dict[str, int]:
    row = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), ())
    headers: dict[str, int] = {}
    for idx, value in enumerate(row, start=1):
        text = clean_text(value)
        if text:
            headers[text] = idx
    return headers


def build_initial_validation(headers1: dict[str, int], headers2: dict[str, int], sheet1_title: str, sheet2_title: str, warnings: list[str]) -> list[ValidationItem]:
    items = [
        ValidationItem(f"检测到表一「{sheet1_title}」", "pass"),
        ValidationItem(f"检测到表二「{sheet2_title}」", "pass"),
    ]
    for warning in warnings:
        items.append(ValidationItem(warning, "warn"))
    for col in REQUIRED_SHEET1_COLUMNS:
        items.append(ValidationItem(f"表一包含「{col}」列", "pass" if col in headers1 else "warn"))
    for col in REQUIRED_SHEET2_COLUMNS:
        items.append(ValidationItem(f"表二包含「{col}」列", "pass" if col in headers2 else "warn"))
    return items


def build_data_validation(stats: dict[str, int], step_stats: dict[str, int]) -> list[ValidationItem]:
    items = [
        ValidationItem(
            f"表二场景名称已向下填充 {step_stats['filled_scene_names']} 行",
            "pass" if step_stats["filled_scene_names"] >= 0 else "warn",
        ),
        ValidationItem(
            f"表二步骤关联到表一 {stats['linkedSteps']} 条，未关联 {stats['unlinkedSteps']} 条",
            "warn" if stats["unlinkedSteps"] else "pass",
        ),
        ValidationItem(
            f"结果类型编码解析异常 {stats['resultTypeErrorCount']} 条",
            "warn" if stats["resultTypeErrorCount"] else "pass",
        ),
        ValidationItem(
            f"是否创建成功 = 是 的记录将跳过 {stats['skippedCount']} 条",
            "pass",
        ),
    ]
    if stats.get("missingNameRows"):
        items.append(ValidationItem(f"表一缺少场景名称 {stats['missingNameRows']} 行，已标记为结构异常", "warn"))
    return items


def parse_sheet1(ws, headers: dict[str, int]) -> tuple[list[dict[str, Any]], dict[str, int], int]:
    scenarios: list[dict[str, Any]] = []
    name_to_index: dict[str, int] = {}
    missing_name_rows = 0

    for source_row, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if is_empty_row(row):
            continue
        fields = {field: cell_text(row, headers.get(field)) for field in SCENE_FIELDS if field in headers or field in SCENE_FIELDS}
        name = clean_text(fields.get("场景名称"))
        status = "pending"
        failure_type = ""
        failure_reason = clean_text(fields.get("创建失败原因"))
        if not name:
            missing_name_rows += 1
            name = f"第 {source_row} 行未填写场景名称"
            fields["场景名称"] = name
            status = "invalid"
            failure_type = "结构异常"
            failure_reason = "表一缺少场景名称"
        elif clean_text(fields.get("是否创建成功")) == "是":
            status = "skipped"
        scenario = {
            "source_row": source_row,
            "name": name,
            "fields": fields,
            "status": status,
            "failure_type": failure_type,
            "failure_reason": failure_reason if status in {"invalid", "failed"} else "",
        }
        if name not in name_to_index:
            name_to_index[name] = len(scenarios)
        scenarios.append(scenario)
    return scenarios, name_to_index, missing_name_rows


def parse_sheet2(ws, headers: dict[str, int], scene_names: set[str]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    steps: list[dict[str, Any]] = []
    order_by_scene: dict[str, int] = defaultdict(int)
    previous_scene_name = ""
    filled_scene_names = 0
    linked_steps = 0
    unlinked_steps = 0
    result_type_error_count = 0

    for source_row, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if is_empty_row(row):
            continue
        raw_scene = cell_text(row, headers.get("场景名称"))
        scene_name = raw_scene or previous_scene_name
        if not raw_scene and scene_name:
            filled_scene_names += 1
        if scene_name:
            previous_scene_name = scene_name

        step_text = cell_text(row, headers.get("步骤"))
        result_text = cell_text(row, headers.get("结果类型"))
        codes, labels, issues = parse_result_codes(result_text)
        if issues:
            result_type_error_count += 1
        if scene_name in scene_names:
            linked_steps += 1
        else:
            unlinked_steps += 1
        order_by_scene[scene_name] += 1
        qa_standard = cell_text(row, headers.get("质检标准"))
        issue_parts = []
        if not scene_name:
            issue_parts.append("缺少场景名称")
        elif scene_name not in scene_names:
            issue_parts.append("场景名称无法关联表一")
        issue_parts.extend(issues)
        steps.append(
            {
                "source_row": source_row,
                "scene_name": scene_name,
                "step_order": order_by_scene[scene_name],
                "step_text": step_text,
                "result_type_text": result_text,
                "result_codes": codes,
                "result_labels": "、".join(labels),
                "qa_standard": qa_standard,
                "status": "warn" if issue_parts else "ok",
                "issue": "；".join(issue_parts),
            }
        )
    return steps, {
        "filled_scene_names": filled_scene_names,
        "linked_steps": linked_steps,
        "unlinked_steps": unlinked_steps,
        "result_type_error_count": result_type_error_count,
    }


def parse_result_codes(raw: Any) -> tuple[list[str], list[str], list[str]]:
    text = clean_text(raw)
    if not text:
        return [], [], ["结果类型为空"]
    text = text.replace("，", ",").replace("、", ",").replace("；", ",").replace(";", ",")
    parts = [part.strip() for part in text.split(",") if part.strip()]
    codes: list[str] = []
    labels: list[str] = []
    issues: list[str] = []
    for part in parts:
        normalized = normalize_code(part)
        if normalized in RESULT_TYPE_LABELS:
            if normalized not in codes:
                codes.append(normalized)
                labels.append(RESULT_TYPE_LABELS[normalized])
        else:
            issues.append(f"结果类型编码无效：{part}")
    if not codes and not issues:
        issues.append("结果类型为空")
    return codes, labels, issues


def normalize_code(value: str) -> str:
    if value.endswith(".0"):
        value = value[:-2]
    return value.strip()


def is_empty_row(row: tuple[Any, ...]) -> bool:
    return all(clean_text(value) == "" for value in row)


def cell_text(row: tuple[Any, ...], index: int | None) -> str:
    if index is None or index <= 0 or index > len(row):
        return ""
    value = row[index - 1]
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return clean_text(value)


def copy_to_bytes(path: Path | str) -> bytes:
    buffer = BytesIO()
    with Path(path).open("rb") as f:
        shutil.copyfileobj(f, buffer)
    return buffer.getvalue()
