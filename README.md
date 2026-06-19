# 物业场景批量录入工作台

本项目是一个本地低资源占用的批量录入工作台：读取标准 SOP Excel，通过本地 Web UI 预览和管理队列，并在用户手动登录的调试 Chrome 中使用 Playwright 自动填写计划运营系统网页。

## 设计原则

- 本地启动，按需运行，不常驻后台。
- 空闲时不连接 Chrome，也不启动 Playwright。
- 不保存计划运营系统账号密码。
- 不调用计划运营系统后台接口。
- 默认单线程创建，创建过程在用户可见 Chrome 页面中进行。
- 使用 `openpyxl` 解析 Excel，避免引入 pandas 这类较重依赖。

## 安装依赖

需要 Python 3.9+。

```bash
pip install -r requirements.txt
```

> 本工具通过 CDP 连接用户已有 Chrome，不需要执行 `playwright install chromium`。

## 启动工作台

### 小白推荐：双击启动

直接双击：

```text
一键启动工作台.bat
```

启动器会自动检查 Python 和依赖，缺少依赖时会尝试自动安装，然后打开工作台。

### 命令行启动

```bash
python run_workstation.py
```

启动后会自动打开：

```text
http://127.0.0.1:8765/workstation/index.html
```

如只启动服务不自动打开浏览器：

```bash
python run_workstation.py --no-open
```

## Excel 导入

1. 打开“新建导入”。
2. 上传 `.xlsx` 文件，大小不超过 10MB。
3. 系统读取表一“场景清单”和表二“场景步骤和步骤结果”。
4. 表二 `场景名称` 支持合并单元格或空白向下填充。
5. `是否创建成功 = 是` 的表一记录会标记为跳过。

导入结果会保存到本地 SQLite：

```text
data/workstation.sqlite3
```

上传文件副本保存到：

```text
data/uploads/
```

导出结果保存到：

```text
data/exports/
```

## 启动调试 Chrome

计划运营系统创建前，需要使用远程调试端口启动 Chrome：

```bash
chrome.exe --remote-debugging-port=9222 --user-data-dir=%TEMP%\plan-workstation-chrome
```

然后在 Chrome 中手动登录：

```text
https://plan.ienjoys.com
```

进入：

```text
场景和计划 -> 场景管理
```

URL 应包含：

```text
#/scenes
```

## 创建队列

1. 在“创建队列”页点击“连接 Chrome”检测 `127.0.0.1:9222`。
2. 确认已登录计划运营系统并位于场景管理列表页。
3. 点击“开始创建”。
4. 工作台会按单线程逐条点击“新建场景”并填写网页字段。
5. 成功/失败状态会写入 SQLite，日志在队列页增量展示。

失败后可以在队列页点击“重新创建失败项”，将失败记录重置为待创建。

## 导出结果

批次报告页支持：

- 导出结果 Excel：写入 `创建状态`、`是否创建成功`、`创建失败原因`。
- 导出失败项 CSV。
- 浏览器打印/另存报告。

## 测试

```bash
python -m unittest discover -s tests -v
python -m py_compile run_workstation.py app/*.py app/adapters/*.py
```

## 注意事项

- 自动化端到端创建需要真实计划运营系统登录态，本地单元测试不会操作生产网页。
- 如果 Chrome 调试端口不可访问，队列页会提示启动调试 Chrome。
- 网页控件适配封装在 `app/adapters/`，如计划运营系统 DOM 发生变化，优先维护适配器。
