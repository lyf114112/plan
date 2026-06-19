from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass, field
from typing import Any

from .automation_error import AutomationError
from .browser_connector import BrowserConnector
from .config import AppConfig
from .page_navigator import PageNavigator
from .scenario_creator import ScenarioCreator
from .storage import Storage


@dataclass
class BatchRunner:
    batch_id: int
    thread: threading.Thread | None = None
    pause_event: threading.Event = field(default_factory=threading.Event)
    stop_event: threading.Event = field(default_factory=threading.Event)

    def __post_init__(self) -> None:
        self.pause_event.set()


class ExecutionManager:
    def __init__(self, storage: Storage, config: AppConfig):
        self.storage = storage
        self.config = config
        self._runners: dict[int, BatchRunner] = {}
        self._lock = threading.Lock()

    def start(self, batch_id: int) -> dict[str, Any]:
        with self._lock:
            runner = self._runners.get(batch_id)
            if runner and runner.thread and runner.thread.is_alive():
                runner.pause_event.set()
                return {"started": False, "message": "批次已在执行中，已切换为继续执行"}
            self.storage.reset_processing_to_pending(batch_id)
            runner = BatchRunner(batch_id=batch_id)
            thread = threading.Thread(target=self._thread_main, args=(runner,), daemon=True, name=f"batch-{batch_id}-runner")
            runner.thread = thread
            self._runners[batch_id] = runner
            thread.start()
        return {"started": True, "message": "创建任务已启动"}

    def pause(self, batch_id: int) -> dict[str, Any]:
        runner = self._runners.get(batch_id)
        if not runner:
            return {"paused": False, "message": "批次未在执行"}
        runner.pause_event.clear()
        self.storage.update_batch_status(batch_id, "paused")
        self.storage.add_log(batch_id, "warn", "用户已暂停创建任务")
        return {"paused": True, "message": "已暂停"}

    def resume(self, batch_id: int) -> dict[str, Any]:
        runner = self._runners.get(batch_id)
        if not runner:
            return self.start(batch_id)
        runner.pause_event.set()
        self.storage.update_batch_status(batch_id, "running")
        self.storage.add_log(batch_id, "info", "用户已继续创建任务")
        return {"resumed": True, "message": "已继续"}

    def stop(self, batch_id: int) -> dict[str, Any]:
        runner = self._runners.get(batch_id)
        if not runner:
            return {"stopped": False, "message": "批次未在执行"}
        runner.stop_event.set()
        runner.pause_event.set()
        self.storage.add_log(batch_id, "warn", "用户已停止创建任务")
        return {"stopped": True, "message": "正在停止，当前场景处理完后结束"}

    def retry_failed(self, batch_id: int) -> dict[str, Any]:
        count = self.storage.reset_failed_to_pending(batch_id)
        self.storage.add_log(batch_id, "info", f"已将 {count} 个失败场景重置为待创建")
        return {"reset": count, "message": f"已重置 {count} 个失败场景"}

    def _thread_main(self, runner: BatchRunner) -> None:
        try:
            asyncio.run(self._run_batch(runner))
        except Exception as exc:
            self.storage.add_log(runner.batch_id, "fail", f"创建任务异常退出：{exc}")
            self.storage.reset_processing_to_pending(runner.batch_id)
            self.storage.recalc_batch_counts(runner.batch_id)

    async def _run_batch(self, runner: BatchRunner) -> None:
        batch_id = runner.batch_id
        self.storage.update_batch_status(batch_id, "running")
        self.storage.add_log(batch_id, "info", "开始创建队列，准备连接调试 Chrome")
        connector = BrowserConnector(self.config)
        connected = None
        try:
            connected = await connector.connect()
            navigator = PageNavigator(connected.browser, self.config)
            await navigator.find_list_page()
            self.storage.add_log(batch_id, "ok", "已识别计划运营系统场景管理列表页")

            while not runner.stop_event.is_set():
                runner.pause_event.wait()
                pending = self.storage.get_scenes(batch_id, status="pending", limit=1)
                if not pending:
                    break
                scene = pending[0]
                scene_id = int(scene["id"])
                self.storage.update_scene_status(scene_id, "processing")
                self.storage.recalc_batch_counts(batch_id)
                self.storage.add_log(batch_id, "info", f"开始创建场景：{scene['name']}", scene_id=scene_id)
                try:
                    await navigator.close_create_pages()
                    page = await navigator.open_create_page()
                    steps = self.storage.get_steps(batch_id, scene_id=scene_id)

                    async def log(level: str, message: str) -> None:
                        self.storage.add_log(batch_id, level, message, scene_id=scene_id)

                    creator = ScenarioCreator(page, log=log)
                    await creator.create(scene, steps)
                    self.storage.update_scene_status(scene_id, "success")
                    self.storage.add_log(batch_id, "ok", f"场景创建成功：{scene['name']}", scene_id=scene_id)
                    try:
                        await page.close()
                    except Exception:
                        pass
                except AutomationError as exc:
                    self.storage.update_scene_status(scene_id, "failed", exc.message, exc.failure_type)
                    self.storage.add_log(batch_id, "fail", f"创建失败：{exc.message}", scene_id=scene_id, failure_type=exc.failure_type)
                except Exception as exc:
                    self.storage.update_scene_status(scene_id, "failed", str(exc), "提交失败")
                    self.storage.add_log(batch_id, "fail", f"创建异常：{exc}", scene_id=scene_id, failure_type="提交失败")
                finally:
                    self.storage.recalc_batch_counts(batch_id)
                    await asyncio.sleep(0.3)
        except AutomationError as exc:
            self.storage.add_log(batch_id, "fail", exc.message, failure_type=exc.failure_type)
        finally:
            if connected is not None:
                try:
                    await connected.close()
                except Exception:
                    pass
            self.storage.reset_processing_to_pending(batch_id)
            self.storage.recalc_batch_counts(batch_id)
            batch = self.storage.get_batch(batch_id)
            if batch and batch["status"] == "completed":
                self.storage.add_log(batch_id, "ok", "批次创建完成")
            elif runner.stop_event.is_set():
                self.storage.update_batch_status(batch_id, "ready")
                self.storage.add_log(batch_id, "warn", "创建任务已停止")
