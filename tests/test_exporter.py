from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook, load_workbook

from app.config import AppConfig
from app.excel_exporter import export_result_excel
from app.storage import Storage


class ExporterTests(unittest.TestCase):
    def test_export_result_excel_writes_status_columns(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
            root = Path(tmpdir)
            config = AppConfig(
                project_root=root,
                workstation_dir=root / "workstation",
                data_dir=root / "data",
                upload_dir=root / "data" / "uploads",
                export_dir=root / "data" / "exports",
                db_path=root / "data" / "workstation.sqlite3",
            )
            config.ensure_dirs()
            source = config.upload_dir / "source.xlsx"
            wb = Workbook()
            ws = wb.active
            ws.title = "表一_场景清单"
            ws.append(["场景名称"])
            ws.append(["测试场景"])
            wb.save(source)

            storage = Storage(config.db_path)
            batch_id = storage.create_batch("source.xlsx", str(source), source.stat().st_size, [])
            scene_id = storage.insert_scene(batch_id, {
                "source_row": 2,
                "fields": {"场景名称": "测试场景"},
                "status": "pending",
            })
            storage.update_scene_status(scene_id, "failed", "节点选项不存在", "节点选项不存在")
            target = export_result_excel(batch_id, storage, config)

            out = load_workbook(target)
            sheet = out.active
            headers = [sheet.cell(row=1, column=col).value for col in range(1, sheet.max_column + 1)]
            self.assertIn("创建状态", headers)
            self.assertIn("是否创建成功", headers)
            self.assertIn("创建失败原因", headers)
            fail_reason_col = headers.index("创建失败原因") + 1
            self.assertEqual(sheet.cell(row=2, column=fail_reason_col).value, "节点选项不存在")


if __name__ == "__main__":
    unittest.main()
