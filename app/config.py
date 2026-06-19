from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class AppConfig:
    host: str = os.environ.get("WORKSTATION_HOST", "127.0.0.1")
    port: int = int(os.environ.get("WORKSTATION_PORT", "8765"))
    project_root: Path = PROJECT_ROOT
    workstation_dir: Path = PROJECT_ROOT / "workstation"
    data_dir: Path = PROJECT_ROOT / "data"
    upload_dir: Path = PROJECT_ROOT / "data" / "uploads"
    export_dir: Path = PROJECT_ROOT / "data" / "exports"
    db_path: Path = PROJECT_ROOT / "data" / "workstation.sqlite3"
    chrome_version_url: str = os.environ.get("CHROME_CDP_VERSION_URL", "http://127.0.0.1:9222/json/version")
    plan_url: str = os.environ.get("PLAN_SYSTEM_URL", "https://plan.ienjoys.com")
    max_excel_size: int = 10 * 1024 * 1024
    log_keep_in_response: int = 300

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.export_dir.mkdir(parents=True, exist_ok=True)


def get_config() -> AppConfig:
    cfg = AppConfig()
    cfg.ensure_dirs()
    return cfg
