from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from app.config import AppConfig
from app.execution_manager import ExecutionManager
from app.http_server import create_server
from app.storage import Storage


class HttpServerTests(unittest.TestCase):
    def test_health_endpoint(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
            root = Path(tmpdir)
            config = AppConfig(
                host="127.0.0.1",
                port=0,
                project_root=Path(__file__).resolve().parents[1],
                workstation_dir=Path(__file__).resolve().parents[1] / "workstation",
                data_dir=root / "data",
                upload_dir=root / "data" / "uploads",
                export_dir=root / "data" / "exports",
                db_path=root / "data" / "workstation.sqlite3",
            )
            config.ensure_dirs()
            storage = Storage(config.db_path)
            manager = ExecutionManager(storage, config)
            server = create_server(config, storage, manager)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/api/health"
                with urllib.request.urlopen(url, timeout=5) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                self.assertTrue(payload["ok"])
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
