from __future__ import annotations

import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from .browser_connector import BrowserConnector
from .config import AppConfig
from .excel_exporter import export_failures_csv, export_result_excel
from .excel_importer import ExcelImportError, import_excel_bytes
from .execution_manager import ExecutionManager
from .storage import Storage


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


def make_handler(config: AppConfig, storage: Storage, manager: ExecutionManager):
    class WorkstationHandler(BaseHTTPRequestHandler):
        server_version = "WorkstationHTTP/0.1"

        def log_message(self, format: str, *args) -> None:  # keep terminal quiet except explicit print in launcher
            return

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            try:
                if parsed.path.startswith("/api/"):
                    self.handle_api_get(parsed.path, parse_qs(parsed.query))
                else:
                    self.serve_static(parsed.path)
            except ApiError as exc:
                self.send_json({"ok": False, "error": exc.message}, status=exc.status)
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, status=500)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            try:
                if not parsed.path.startswith("/api/"):
                    raise ApiError(404, "接口不存在")
                self.handle_api_post(parsed.path, parse_qs(parsed.query))
            except ApiError as exc:
                self.send_json({"ok": False, "error": exc.message}, status=exc.status)
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, status=500)

        def handle_api_get(self, path: str, query: dict[str, list[str]]) -> None:
            if path == "/api/health":
                self.send_json({"ok": True, "version": "0.1.0"})
                return
            if path == "/api/dashboard":
                self.send_json({"ok": True, "data": storage.get_dashboard()})
                return
            if path == "/api/chrome/status":
                self.send_json({"ok": True, "data": BrowserConnector(config).status()})
                return
            if path == "/api/batches/latest":
                batch = storage.get_latest_batch()
                self.send_json({"ok": True, "data": batch})
                return

            parts = [part for part in path.split("/") if part]
            if len(parts) >= 3 and parts[0] == "api" and parts[1] == "batches":
                batch_id = parse_batch_id(parts[2])
                if len(parts) == 3:
                    payload = storage.get_batch_payload(batch_id)
                    if payload is None:
                        raise ApiError(404, "批次不存在")
                    self.send_json({"ok": True, "data": payload})
                    return
                action = parts[3]
                if action == "queue":
                    payload = storage.get_queue_payload(batch_id)
                    if payload is None:
                        raise ApiError(404, "批次不存在")
                    self.send_json({"ok": True, "data": payload})
                    return
                if action == "logs":
                    after = int((query.get("after") or ["0"])[0] or 0)
                    limit = min(int((query.get("limit") or [str(config.log_keep_in_response)])[0] or config.log_keep_in_response), 1000)
                    self.send_json({"ok": True, "data": storage.get_logs_after(batch_id, after=after, limit=limit)})
                    return
                if action == "report":
                    payload = storage.get_report_payload(batch_id)
                    if payload is None:
                        raise ApiError(404, "批次不存在")
                    self.send_json({"ok": True, "data": payload})
                    return
                if action == "failures":
                    if len(parts) == 5 and parts[4] == "csv":
                        self.send_file(export_failures_csv(batch_id, storage, config), download_name=f"batch_{batch_id}_failures.csv")
                    else:
                        payload = storage.get_failures_payload(batch_id)
                        if payload is None:
                            raise ApiError(404, "批次不存在")
                        self.send_json({"ok": True, "data": payload})
                    return
                if action == "export.xlsx":
                    self.send_file(export_result_excel(batch_id, storage, config), download_name=f"batch_{batch_id}_result.xlsx")
                    return

            raise ApiError(404, "接口不存在")

        def handle_api_post(self, path: str, query: dict[str, list[str]]) -> None:
            if path == "/api/import":
                length = int(self.headers.get("Content-Length", "0") or 0)
                if length <= 0:
                    raise ApiError(400, "上传内容为空")
                if length > config.max_excel_size:
                    raise ApiError(400, "文件超过 10MB 限制")
                file_name = self.headers.get("X-File-Name") or (query.get("filename") or ["upload.xlsx"])[0]
                file_name = unquote(file_name)
                payload = self.rfile.read(length)
                try:
                    result = import_excel_bytes(payload, file_name, storage, config)
                except ExcelImportError as exc:
                    raise ApiError(400, str(exc)) from exc
                self.send_json({"ok": True, "data": result.to_dict()})
                return

            parts = [part for part in path.split("/") if part]
            if len(parts) == 4 and parts[0] == "api" and parts[1] == "batches":
                batch_id = parse_batch_id(parts[2])
                action = parts[3]
                if action == "start":
                    self.send_json({"ok": True, "data": manager.start(batch_id)})
                    return
                if action == "pause":
                    self.send_json({"ok": True, "data": manager.pause(batch_id)})
                    return
                if action == "resume":
                    self.send_json({"ok": True, "data": manager.resume(batch_id)})
                    return
                if action == "stop":
                    self.send_json({"ok": True, "data": manager.stop(batch_id)})
                    return
                if action == "retry-failed":
                    self.send_json({"ok": True, "data": manager.retry_failed(batch_id)})
                    return
            raise ApiError(404, "接口不存在")

        def serve_static(self, path: str) -> None:
            if path in {"", "/"}:
                self.send_response(302)
                self.send_header("Location", "/workstation/index.html")
                self.end_headers()
                return
            if not path.startswith("/workstation/"):
                raise ApiError(404, "文件不存在")
            relative = unquote(path).lstrip("/")
            full_path = (config.project_root / relative).resolve()
            workstation_root = config.workstation_dir.resolve()
            if workstation_root not in full_path.parents and full_path != workstation_root:
                raise ApiError(403, "禁止访问")
            if not full_path.exists() or not full_path.is_file():
                raise ApiError(404, "文件不存在")
            self.send_file(full_path)

        def send_json(self, payload: dict[str, Any], status: int = 200) -> None:
            body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def send_file(self, path: Path, download_name: str | None = None) -> None:
            if not path.exists() or not path.is_file():
                raise ApiError(404, "文件不存在")
            content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            body = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            if download_name:
                self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{download_name}")
            self.end_headers()
            self.wfile.write(body)

    return WorkstationHandler


def parse_batch_id(value: str) -> int:
    try:
        return int(value)
    except ValueError as exc:
        raise ApiError(400, "批次 ID 不合法") from exc


def create_server(config: AppConfig, storage: Storage, manager: ExecutionManager) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((config.host, config.port), make_handler(config, storage, manager))
