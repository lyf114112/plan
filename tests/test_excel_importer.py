from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook

from app.config import AppConfig
from app.excel_importer import import_excel_bytes, parse_result_codes
from app.storage import Storage


class ExcelImporterTests(unittest.TestCase):
    def make_config(self, root: Path) -> AppConfig:
        return AppConfig(
            project_root=root,
            workstation_dir=root / "workstation",
            data_dir=root / "data",
            upload_dir=root / "data" / "uploads",
            export_dir=root / "data" / "exports",
            db_path=root / "data" / "workstation.sqlite3",
        )

    def workbook_bytes(self) -> bytes:
        wb = Workbook()
        ws1 = wb.active
        ws1.title = "表一_场景清单"
        ws1.append([
            "场景类型", "场景业务归口", "场景业务类", "适配项目来源", "服务项目类型", "项目业态", "服务阶段", "节点",
            "场景名称", "准备物料", "准备工具", "标准工时", "最晚完成时间类型", "最晚完成时间数值", "最晚完成时间单位", "可见组织", "场景说明", "是否创建成功"
        ])
        ws1.append(["总部级非住项目场景", "项目工程", "保养", "通用", "非住项目", "医疗卫生", "正常期", "合同签订", "消防设备保养", "", "", "0", "自定义", "7", "天", "金地智慧服务集团公司", "", ""])
        ws1.append(["总部级非住项目场景", "运营", "会议", "通用", "非住项目", "全部", "正常期", "", "消防演习组织会议", "", "", "0", "自定义", "1", "天", "金地智慧服务集团公司", "", "是"])
        ws2 = wb.create_sheet("表二_场景步骤和步骤结果")
        ws2.append(["场景名称", "步骤", "结果类型", "质检标准"])
        ws2.append(["消防设备保养", "检查灭火器", "0,1,4", "拍照清晰"])
        ws2.append([None, "记录结果", "2", "判断正常"])
        ws2.append(["不存在场景", "孤立步骤", "9", ""])
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            temp_path = Path(tmp.name)
        try:
            wb.save(temp_path)
            return temp_path.read_bytes()
        finally:
            temp_path.unlink(missing_ok=True)

    def test_parse_result_codes(self):
        codes, labels, issues = parse_result_codes("0，2,4")
        self.assertEqual(codes, ["0", "2", "4"])
        self.assertEqual(labels, ["文字", "判断", "拍照"])
        self.assertEqual(issues, [])

    def test_import_excel_creates_batch_and_stats(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
            root = Path(tmpdir)
            config = self.make_config(root)
            config.ensure_dirs()
            storage = Storage(config.db_path)
            result = import_excel_bytes(self.workbook_bytes(), "模板.xlsx", storage, config)

            self.assertEqual(result.stats["totalScenes"], 2)
            self.assertEqual(result.stats["pendingCount"], 1)
            self.assertEqual(result.stats["skippedCount"], 1)
            self.assertEqual(result.stats["totalSteps"], 3)
            self.assertEqual(result.stats["linkedSteps"], 2)
            self.assertEqual(result.stats["unlinkedSteps"], 1)
            self.assertEqual(result.stats["resultTypeErrorCount"], 1)
            self.assertEqual(result.sheet1_preview[0]["name"], "消防设备保养")
            self.assertEqual(result.sheet2_preview[1]["sceneName"], "消防设备保养")


if __name__ == "__main__":
    unittest.main()
