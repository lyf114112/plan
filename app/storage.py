from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable

from .models import BATCH_STATUS_LABELS, SCENE_STATUS_LABELS, now_iso


SCHEMA = """
PRAGMA journal_mode=DELETE;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_no TEXT NOT NULL,
    file_name TEXT NOT NULL,
    upload_path TEXT NOT NULL,
    file_size INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'imported',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    total_scenes INTEGER NOT NULL DEFAULT 0,
    pending_count INTEGER NOT NULL DEFAULT 0,
    success_count INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0,
    skipped_count INTEGER NOT NULL DEFAULT 0,
    invalid_count INTEGER NOT NULL DEFAULT 0,
    total_steps INTEGER NOT NULL DEFAULT 0,
    linked_steps INTEGER NOT NULL DEFAULT 0,
    unlinked_steps INTEGER NOT NULL DEFAULT 0,
    result_type_error_count INTEGER NOT NULL DEFAULT 0,
    validation_json TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS scenes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL,
    source_row INTEGER NOT NULL,
    name TEXT NOT NULL,
    scene_type TEXT NOT NULL DEFAULT '',
    business_owner TEXT NOT NULL DEFAULT '',
    business_class TEXT NOT NULL DEFAULT '',
    adapt_source TEXT NOT NULL DEFAULT '',
    service_type TEXT NOT NULL DEFAULT '',
    project_format TEXT NOT NULL DEFAULT '',
    phase TEXT NOT NULL DEFAULT '',
    node TEXT NOT NULL DEFAULT '',
    material TEXT NOT NULL DEFAULT '',
    tool TEXT NOT NULL DEFAULT '',
    work_hours TEXT NOT NULL DEFAULT '',
    completion_time_type TEXT NOT NULL DEFAULT '',
    completion_time_value TEXT NOT NULL DEFAULT '',
    completion_time_unit TEXT NOT NULL DEFAULT '',
    visible_org TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    failure_type TEXT NOT NULL DEFAULT '',
    failure_reason TEXT NOT NULL DEFAULT '',
    fields_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(batch_id) REFERENCES batches(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS steps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL,
    scene_id INTEGER,
    source_row INTEGER NOT NULL,
    scene_name TEXT NOT NULL,
    step_order INTEGER NOT NULL,
    step_text TEXT NOT NULL,
    result_type_text TEXT NOT NULL DEFAULT '',
    result_codes_json TEXT NOT NULL DEFAULT '[]',
    result_labels TEXT NOT NULL DEFAULT '',
    qa_standard TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ok',
    issue TEXT NOT NULL DEFAULT '',
    FOREIGN KEY(batch_id) REFERENCES batches(id) ON DELETE CASCADE,
    FOREIGN KEY(scene_id) REFERENCES scenes(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL,
    scene_id INTEGER,
    level TEXT NOT NULL,
    message TEXT NOT NULL,
    failure_type TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY(batch_id) REFERENCES batches(id) ON DELETE CASCADE,
    FOREIGN KEY(scene_id) REFERENCES scenes(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_scenes_batch_status ON scenes(batch_id, status);
CREATE INDEX IF NOT EXISTS idx_steps_batch_scene ON steps(batch_id, scene_id);
CREATE INDEX IF NOT EXISTS idx_logs_batch_id ON logs(batch_id, id);
"""


class Storage:
    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys=ON")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.executescript(SCHEMA)
            conn.commit()

    def create_batch(self, file_name: str, upload_path: str, file_size: int, validation_items: list[dict[str, str]]) -> int:
        created_at = now_iso()
        batch_no = "BT-" + created_at.replace("-", "").replace(":", "").replace("T", "-")
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO batches (batch_no, file_name, upload_path, file_size, status, created_at, updated_at, validation_json)
                VALUES (?, ?, ?, ?, 'imported', ?, ?, ?)
                """,
                (batch_no, file_name, upload_path, file_size, created_at, created_at, json.dumps(validation_items, ensure_ascii=False)),
            )
            return int(cur.lastrowid)

    def update_batch_status(self, batch_id: int, status: str) -> None:
        with self.connect() as conn:
            conn.execute("UPDATE batches SET status=?, updated_at=? WHERE id=?", (status, now_iso(), batch_id))

    def update_batch_stats(self, batch_id: int, stats: dict[str, int], validation_items: list[dict[str, str]] | None = None) -> None:
        fields = {
            "total_scenes": stats.get("totalScenes", 0),
            "pending_count": stats.get("pendingCount", 0),
            "success_count": stats.get("successCount", 0),
            "failed_count": stats.get("failedCount", 0),
            "skipped_count": stats.get("skippedCount", 0),
            "invalid_count": stats.get("invalidCount", 0),
            "total_steps": stats.get("totalSteps", 0),
            "linked_steps": stats.get("linkedSteps", 0),
            "unlinked_steps": stats.get("unlinkedSteps", 0),
            "result_type_error_count": stats.get("resultTypeErrorCount", 0),
        }
        status = "ready" if fields["pending_count"] > 0 else "completed"
        assignments = ", ".join([f"{key}=?" for key in fields])
        params: list[Any] = list(fields.values()) + [status, now_iso(), batch_id]
        sql = f"UPDATE batches SET {assignments}, status=?, updated_at=? WHERE id=?"
        with self.connect() as conn:
            conn.execute(sql, params)
            if validation_items is not None:
                conn.execute(
                    "UPDATE batches SET validation_json=?, updated_at=? WHERE id=?",
                    (json.dumps(validation_items, ensure_ascii=False), now_iso(), batch_id),
                )

    def insert_scene(self, batch_id: int, scenario: dict[str, Any]) -> int:
        fields = scenario.get("fields", {})
        created_at = now_iso()
        values = (
            batch_id,
            int(scenario.get("source_row") or 0),
            str(fields.get("场景名称") or scenario.get("name") or ""),
            str(fields.get("场景类型") or ""),
            str(fields.get("场景业务归口") or ""),
            str(fields.get("场景业务类") or ""),
            str(fields.get("适配项目来源") or ""),
            str(fields.get("服务项目类型") or ""),
            str(fields.get("项目业态") or ""),
            str(fields.get("服务阶段") or ""),
            str(fields.get("节点") or ""),
            str(fields.get("准备物料") or ""),
            str(fields.get("准备工具") or ""),
            str(fields.get("标准工时") or ""),
            str(fields.get("最晚完成时间类型") or ""),
            str(fields.get("最晚完成时间数值") or ""),
            str(fields.get("最晚完成时间单位") or ""),
            str(fields.get("可见组织") or ""),
            str(fields.get("场景说明") or ""),
            str(scenario.get("status") or "pending"),
            str(scenario.get("failure_type") or ""),
            str(scenario.get("failure_reason") or ""),
            json.dumps(fields, ensure_ascii=False, default=str),
            created_at,
            created_at,
        )
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO scenes (
                    batch_id, source_row, name, scene_type, business_owner, business_class,
                    adapt_source, service_type, project_format, phase, node, material, tool,
                    work_hours, completion_time_type, completion_time_value, completion_time_unit,
                    visible_org, description, status, failure_type, failure_reason, fields_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                values,
            )
            return int(cur.lastrowid)

    def insert_steps(self, batch_id: int, scene_id: int | None, steps: Iterable[dict[str, Any]]) -> None:
        rows = []
        for step in steps:
            rows.append(
                (
                    batch_id,
                    scene_id,
                    int(step.get("source_row") or 0),
                    str(step.get("scene_name") or ""),
                    int(step.get("step_order") or 0),
                    str(step.get("step_text") or ""),
                    str(step.get("result_type_text") or ""),
                    json.dumps(step.get("result_codes") or [], ensure_ascii=False),
                    str(step.get("result_labels") or ""),
                    str(step.get("qa_standard") or ""),
                    str(step.get("status") or "ok"),
                    str(step.get("issue") or ""),
                )
            )
        if not rows:
            return
        with self.connect() as conn:
            conn.executemany(
                """
                INSERT INTO steps (
                    batch_id, scene_id, source_row, scene_name, step_order, step_text,
                    result_type_text, result_codes_json, result_labels, qa_standard, status, issue
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )

    def add_log(self, batch_id: int, level: str, message: str, scene_id: int | None = None, failure_type: str = "") -> int:
        with self.connect() as conn:
            cur = conn.execute(
                "INSERT INTO logs (batch_id, scene_id, level, message, failure_type, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (batch_id, scene_id, level, message, failure_type, now_iso()),
            )
            return int(cur.lastrowid)

    def get_logs_after(self, batch_id: int, after: int = 0, limit: int = 300) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM logs WHERE batch_id=? AND id>? ORDER BY id ASC LIMIT ?",
                (batch_id, after, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_batch(self, batch_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM batches WHERE id=?", (batch_id,)).fetchone()
        if row is None:
            return None
        data = dict(row)
        data["validation"] = json.loads(data.pop("validation_json") or "[]")
        data["status_label"] = BATCH_STATUS_LABELS.get(data["status"], data["status"])
        return data

    def get_latest_batch(self) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT id FROM batches ORDER BY id DESC LIMIT 1").fetchone()
        if row is None:
            return None
        return self.get_batch(int(row["id"]))

    def list_recent_batches(self, limit: int = 8) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM batches ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item.pop("validation_json", None)
            item["status_label"] = BATCH_STATUS_LABELS.get(item["status"], item["status"])
            result.append(item)
        return result

    def _scene_to_dict(self, row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        try:
            data["fields"] = json.loads(data.pop("fields_json") or "{}")
        except json.JSONDecodeError:
            data["fields"] = {}
        data["status_label"] = SCENE_STATUS_LABELS.get(data["status"], data["status"])
        return data

    def get_scene(self, scene_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM scenes WHERE id=?", (scene_id,)).fetchone()
        return self._scene_to_dict(row) if row else None

    def get_scenes(self, batch_id: int, status: str | None = None, limit: int | None = None) -> list[dict[str, Any]]:
        params: list[Any] = [batch_id]
        where = "WHERE batch_id=?"
        if status:
            where += " AND status=?"
            params.append(status)
        sql = f"SELECT * FROM scenes {where} ORDER BY id ASC"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._scene_to_dict(row) for row in rows]

    def get_steps(self, batch_id: int, scene_id: int | None = None, limit: int | None = None) -> list[dict[str, Any]]:
        params: list[Any] = [batch_id]
        where = "WHERE batch_id=?"
        if scene_id is not None:
            where += " AND scene_id=?"
            params.append(scene_id)
        sql = f"SELECT * FROM steps {where} ORDER BY scene_id, step_order, id"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            try:
                item["result_codes"] = json.loads(item.pop("result_codes_json") or "[]")
            except json.JSONDecodeError:
                item["result_codes"] = []
            result.append(item)
        return result

    def update_scene_status(self, scene_id: int, status: str, failure_reason: str = "", failure_type: str = "") -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE scenes SET status=?, failure_reason=?, failure_type=?, updated_at=? WHERE id=?",
                (status, failure_reason, failure_type, now_iso(), scene_id),
            )

    def recalc_batch_counts(self, batch_id: int) -> None:
        with self.connect() as conn:
            counts = {
                row["status"]: row["cnt"]
                for row in conn.execute("SELECT status, COUNT(*) AS cnt FROM scenes WHERE batch_id=? GROUP BY status", (batch_id,)).fetchall()
            }
            total_steps = conn.execute("SELECT COUNT(*) AS cnt FROM steps WHERE batch_id=?", (batch_id,)).fetchone()["cnt"]
            linked_steps = conn.execute("SELECT COUNT(*) AS cnt FROM steps WHERE batch_id=? AND scene_id IS NOT NULL", (batch_id,)).fetchone()["cnt"]
            failed = counts.get("failed", 0)
            pending = counts.get("pending", 0)
            processing = counts.get("processing", 0)
            if processing:
                status = "running"
            elif pending:
                status = "ready"
            elif failed:
                status = "failed_with_errors"
            else:
                status = "completed"
            conn.execute(
                """
                UPDATE batches SET
                  total_scenes=?, pending_count=?, success_count=?, failed_count=?, skipped_count=?, invalid_count=?,
                  total_steps=?, linked_steps=?, unlinked_steps=?, status=?, updated_at=?
                WHERE id=?
                """,
                (
                    sum(counts.values()),
                    pending,
                    counts.get("success", 0),
                    failed,
                    counts.get("skipped", 0),
                    counts.get("invalid", 0),
                    total_steps,
                    linked_steps,
                    max(total_steps - linked_steps, 0),
                    status,
                    now_iso(),
                    batch_id,
                ),
            )

    def reset_processing_to_pending(self, batch_id: int) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE scenes SET status='pending', failure_reason='', failure_type='', updated_at=? WHERE batch_id=? AND status='processing'",
                (now_iso(), batch_id),
            )
        self.recalc_batch_counts(batch_id)

    def reset_failed_to_pending(self, batch_id: int) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                "UPDATE scenes SET status='pending', failure_reason='', failure_type='', updated_at=? WHERE batch_id=? AND status='failed'",
                (now_iso(), batch_id),
            )
            count = cur.rowcount
        self.recalc_batch_counts(batch_id)
        return int(count)

    def get_dashboard(self) -> dict[str, Any]:
        latest = self.get_latest_batch()
        recent = self.list_recent_batches(8)
        if latest:
            stats = {
                "total": latest["total_scenes"],
                "created": latest["success_count"],
                "failed": latest["failed_count"],
                "pending": latest["pending_count"],
                "skipped": latest["skipped_count"],
            }
        else:
            stats = {"total": 0, "created": 0, "failed": 0, "pending": 0, "skipped": 0}
        return {"stats": stats, "latest": latest, "recentBatches": recent}

    def get_batch_payload(self, batch_id: int) -> dict[str, Any] | None:
        batch = self.get_batch(batch_id)
        if not batch:
            return None
        scenes = self.get_scenes(batch_id, limit=20)
        steps = self.get_steps(batch_id, limit=20)
        return {
            "batch": batch,
            "stats": self.stats_from_batch(batch),
            "validationItems": batch.get("validation", []),
            "sheet1Preview": [self.preview_scene(row, idx + 1) for idx, row in enumerate(scenes)],
            "sheet2Preview": [self.preview_step(row, idx + 1) for idx, row in enumerate(steps)],
        }

    def stats_from_batch(self, batch: dict[str, Any]) -> dict[str, int]:
        return {
            "totalScenes": int(batch.get("total_scenes") or 0),
            "pendingCount": int(batch.get("pending_count") or 0),
            "successCount": int(batch.get("success_count") or 0),
            "failedCount": int(batch.get("failed_count") or 0),
            "skippedCount": int(batch.get("skipped_count") or 0),
            "invalidCount": int(batch.get("invalid_count") or 0),
            "totalSteps": int(batch.get("total_steps") or 0),
            "linkedSteps": int(batch.get("linked_steps") or 0),
            "unlinkedSteps": int(batch.get("unlinked_steps") or 0),
            "resultTypeErrorCount": int(batch.get("result_type_error_count") or 0),
        }

    def preview_scene(self, row: dict[str, Any], ordinal: int) -> dict[str, Any]:
        return {
            "id": ordinal,
            "sceneId": row["id"],
            "type": row.get("scene_type", ""),
            "dept": row.get("business_owner", ""),
            "category": row.get("business_class", ""),
            "source": row.get("adapt_source", ""),
            "serviceType": row.get("service_type", ""),
            "format": row.get("project_format", ""),
            "phase": row.get("phase", ""),
            "node": row.get("node") or "-",
            "name": row.get("name", ""),
            "status": SCENE_STATUS_LABELS.get(row.get("status", ""), row.get("status", "")),
            "statusCode": row.get("status", ""),
            "failureReason": row.get("failure_reason", ""),
        }

    def preview_step(self, row: dict[str, Any], ordinal: int) -> dict[str, Any]:
        codes = row.get("result_codes") or []
        return {
            "id": ordinal,
            "stepId": row["id"],
            "sceneName": row.get("scene_name", ""),
            "step": row.get("step_text", ""),
            "resultType": codes[0] if codes else "",
            "resultTypes": codes,
            "resultTypeLabels": row.get("result_labels", ""),
            "qaStandard": row.get("qa_standard", ""),
            "status": row.get("status", ""),
            "issue": row.get("issue", ""),
        }

    def get_queue_payload(self, batch_id: int) -> dict[str, Any] | None:
        batch = self.get_batch(batch_id)
        if not batch:
            return None
        scenes = self.get_scenes(batch_id, limit=1000)
        items = []
        status_map = {"failed": "danger"}
        current_idx = 0
        for idx, scene in enumerate(scenes):
            queue_status = status_map.get(scene["status"], scene["status"])
            if scene["status"] == "processing":
                current_idx = idx
            items.append(
                {
                    "id": idx + 1,
                    "sceneId": scene["id"],
                    "name": scene["name"],
                    "type": scene["scene_type"],
                    "serviceType": scene["service_type"],
                    "format": scene["project_format"],
                    "status": queue_status,
                    "statusCode": scene["status"],
                    "failureReason": scene["failure_reason"],
                    "failureType": scene.get("failure_type") or "创建失败",
                }
            )
        stats = self.stats_from_batch(batch)
        return {"batch": batch, "items": items, "stats": stats, "currentIdx": current_idx}

    def get_failures_payload(self, batch_id: int) -> dict[str, Any] | None:
        batch = self.get_batch(batch_id)
        if not batch:
            return None
        scenes = self.get_scenes(batch_id, status="failed", limit=2000)
        groups: dict[str, list[dict[str, Any]]] = {}
        for scene in scenes:
            key = scene.get("failure_type") or "创建失败"
            groups.setdefault(key, []).append(self.preview_scene(scene, len(groups.get(key, [])) + 1))
        grouped = [
            {"type": key, "count": len(items), "items": items, "description": self.failure_description(key)}
            for key, items in sorted(groups.items(), key=lambda pair: len(pair[1]), reverse=True)
        ]
        return {"batch": batch, "groups": grouped, "total": len(scenes)}

    def failure_description(self, key: str) -> str:
        descriptions = {
            "下拉选项找不到": "网页下拉列表中没有匹配的选项。",
            "级联路径不成立": "选择上级字段后，下级字段没有目标选项。",
            "网页要求填写节点": "网页出现节点字段，但 Excel 节点为空。",
            "节点选项不存在": "网页出现节点字段，但找不到 Excel 节点值。",
            "网页必填缺失": "网页提交后返回必填校验提示。",
            "时间控件不合法": "最晚完成时间类型、数值或单位无法填写。",
            "组织选择失败": "可见组织弹窗打开、选择或确认失败。",
            "步骤填写失败": "步骤行、步骤文本或结果类型勾选失败。",
            "提交失败": "提交后仍停留在新建页或返回其他错误。",
        }
        return descriptions.get(key, "创建过程中返回的失败原因。")

    def get_report_payload(self, batch_id: int) -> dict[str, Any] | None:
        batch = self.get_batch(batch_id)
        if not batch:
            return None
        scenes = self.get_scenes(batch_id, limit=2000)
        stats = self.stats_from_batch(batch)
        details = []
        for idx, scene in enumerate(scenes, start=1):
            details.append(
                {
                    "id": idx,
                    "sceneId": scene["id"],
                    "name": scene["name"],
                    "type": scene["scene_type"],
                    "format": scene["project_format"],
                    "stage": scene["phase"],
                    "status": self.report_status(scene["status"]),
                    "duration": "-",
                    "failureReason": scene["failure_reason"],
                }
            )
        failures = self.get_failures_payload(batch_id) or {"groups": []}
        return {"batch": batch, "stats": stats, "items": details, "failureGroups": failures["groups"]}

    def report_status(self, status: str) -> str:
        return {"success": "success", "failed": "fail", "skipped": "skip", "invalid": "error", "pending": "pending", "processing": "processing"}.get(status, status)
