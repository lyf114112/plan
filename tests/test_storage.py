from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.storage import Storage


class StorageTests(unittest.TestCase):
    def test_scene_status_and_dashboard(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
            storage = Storage(Path(tmpdir) / "test.sqlite3")
            batch_id = storage.create_batch("demo.xlsx", str(Path(tmpdir) / "demo.xlsx"), 10, [])
            scene_id = storage.insert_scene(batch_id, {
                "source_row": 2,
                "fields": {"场景名称": "测试场景", "场景类型": "总部级非住项目场景"},
                "status": "pending",
            })
            storage.insert_steps(batch_id, scene_id, [{
                "source_row": 2,
                "scene_name": "测试场景",
                "step_order": 1,
                "step_text": "执行步骤",
                "result_codes": ["0"],
                "result_labels": "文字",
            }])
            storage.recalc_batch_counts(batch_id)
            batch = storage.get_batch(batch_id)
            self.assertEqual(batch["pending_count"], 1)

            storage.update_scene_status(scene_id, "failed", "字段缺失", "网页必填缺失")
            storage.add_log(batch_id, "fail", "字段缺失", scene_id=scene_id, failure_type="网页必填缺失")
            storage.recalc_batch_counts(batch_id)
            payload = storage.get_queue_payload(batch_id)
            self.assertEqual(payload["stats"]["failedCount"], 1)
            self.assertEqual(payload["items"][0]["status"], "danger")
            self.assertEqual(storage.get_dashboard()["stats"]["failed"], 1)


if __name__ == "__main__":
    unittest.main()
