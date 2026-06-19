from __future__ import annotations

import argparse
import threading
import webbrowser

from app.config import get_config
from app.execution_manager import ExecutionManager
from app.http_server import create_server
from app.storage import Storage


def main() -> None:
    parser = argparse.ArgumentParser(description="启动物业场景批量录入工作台")
    parser.add_argument("--no-open", action="store_true", help="只启动服务，不自动打开浏览器")
    args = parser.parse_args()

    config = get_config()
    storage = Storage(config.db_path)
    manager = ExecutionManager(storage, config)
    server = create_server(config, storage, manager)
    url = f"http://{config.host}:{config.port}/workstation/index.html"

    print("物业场景批量录入工作台已启动")
    print(f"访问地址：{url}")
    print("按 Ctrl+C 停止服务")

    if not args.no_open:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在停止工作台...")
    finally:
        server.shutdown()
        server.server_close()
        print("工作台已停止")


if __name__ == "__main__":
    main()
