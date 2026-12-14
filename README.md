# 生活看板（代码评审副本）

个人向的本地生活看板：暖色全页版（浏览器）+ 蓝色桌面面板（pywebview）+ 本地 HTTP 服务。

> 这是私有仓库，只用于代码评审。仓库只含源码，不含个人记录、账本、截图、日志或凭据；运行所需的 JSON 数据均留在本机，不入库。

## 结构

| 路径 | 作用 |
| --- | --- |
| `server.py` | 只绑定 `127.0.0.1:8848` 的本地服务：静态页、`/api/records`、`/api/water`、`/api/points`、`/api/today`、`/api/pomo` 等 |
| `看板.html` | 全页版页面（概览 / 睡眠 / 习惯 / 训练 / 动作清单 / 最近记录），单文件内联 CSS + JS |
| `panel.py` | 桌面面板外壳：启动本地页、窗口置顶 / 拖动 / 最小化小条 / 工作台，通过 pywebview 暴露 `window.pywebview.api` |
| `panel.html` | 面板页面（三列表格 + 番茄钟 / 喝水 / 今日卡片） |
| `today_summary.py` | 汇总饮食、练歌、运动、护肤、睡眠效率等日志，供 `/api/today` 使用 |
| `学习时长.py` | 汇总学习时长，生成 `学习-data.js` |
| `记录.py` / `练歌计时.py` | 命令行记录与计时小工具 |
| `积分/积分.py` | 积分规则 / 记账命令行工具 |
| `积分/同步看板.py` | 把积分账本算成页面可用的 `window.JIFEN`（`build_data()` 也被 server 复用） |
| `手机使用/pull-usage.cjs` | 通过 ADB 拉取手机使用统计（可选，路径用 `ADB_PATH` 环境变量指定） |
| `手机使用/make-report.cjs` | 把一份手机使用 JSON 渲染成 HTML 报告 |

## 运行环境

- Windows + Python 3.12
- `pip install -r requirements.txt`（仅桌面面板需要 `pywebview==6.2.1`，并依赖系统 WebView2 Runtime）
- 手机使用脚本需要 Node.js 和 adb；其余功能只用 Python 标准库

## 本地运行

运行数据放在源码同目录（已被 `.gitignore` 排除，不在本仓库中）：

```powershell
python server.py                    # http://127.0.0.1:8848/
python panel.py                     # 蓝色桌面面板（pywebview）
python 积分\同步看板.py              # 可选：从 积分\账本.json 生成 积分\积分-data.js
node 手机使用\pull-usage.cjs --dry   # 可选：先看手机使用拉取结果
```

`server.py` 启动时读取同目录的 `生活记录.json`，并把网页需要的数据写成 `data.js`；`/api/today` 和 `/api/points` 再分别读取当天各日志与 `积分\账本.json`。数据文件缺失时各接口大多按空数据处理，但页面要有实际数据才完整。

运行时会产生的数据文件（均不入库）：

`生活记录.json`、`data.js`、`喝水记录.json`、`番茄钟.json`、`看板配置.json`、`看板设置.json`、`自定义板块.json`、`睡眠效率.json`、`学习.json`、`学习-data.js`、`饮食日志.json`、`运动日志.json`、`练歌日志.json`、`积分\账本.json`、`积分\规则.json`、`积分\积分-data.js`、`手机使用\*.json`、`.webview\`。

## 评审范围与已知取舍

- 包含：当前网页版、蓝色桌面面板、本地服务及评分 / 学习 / 记录的辅助脚本。
- 未包含：旧的 Tk 小部件 `widget.py`（保留在本机，已被新面板取代）、个人数据和截图备份。
- 原代码在 Windows 上按目录相对定位数据；为了不泄漏本机路径，`手机使用/pull-usage.cjs` 的 `ADB_PATH` 与看板目录改为环境变量 / 相对目录，其余逻辑未改。
- 代码里的部分注释保留为原始中文说明，仅去掉了本机路径和个人称呼。

## 评审时值得留意的方向

- 本地 HTTP 服务的路由、线程安全与写文件一致性（多个写接口读-改-写同一份 JSON）。
- 页面与面板的日期窗口：跨天、缺记录、边界日期、无数据时的显示。
- 前端与 `server.py` 的协议是否一致（字段合并、`phone=0`、额外统计字段的保留）。
- 桌面面板在 Windows 上的窗口行为与 pywebview API 线程边界。
