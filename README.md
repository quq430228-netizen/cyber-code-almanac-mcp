# 🧰 赛博赛半仙 · 太虚代码黄历 MCP 外挂 v3.0

[![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python)](https://www.python.org/)
[![Dependencies](https://img.shields.io/badge/Dependencies-Zero%20Mandatory-22C55E)](#)
[![MCP](https://img.shields.io/badge/MCP-Stdio%20%2B%20Streamable%20HTTP-F59E0B)](#)
[![CI](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=githubactions)](.github/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![VRAM](https://img.shields.io/badge/Local%20VRAM-0%20MB-06B6D4)](#)

给你的 AI 装一个**真正读取本机硬件天象与 Git 仓库状态**的赛博玄学 MCP 外挂！  
同时附带一套 OLED 黑金青朱砂风格的**太虚天机台网页端（Web HUD）**——既能在 Antigravity / Claude Desktop / Cursor 聊天框里直接喊 AI 算卦，也能打开浏览器亲自摇铜钱、翻答案之书、敲电子木鱼、生成 1080×1440 镇宅海报。

---

## ✨ 核心亮点

- **零强制依赖 & 0 MB 显存占用**：纯 Python 3.10+ 标准库 + 原生 HTML5/CSS3/ES6 JS，无 Node.js / 无外部 CDN / 无外部字体。可选 `psutil` 增强采样；未安装时自动回退至纯标准库 `ctypes`（Windows）或 `/proc`（Linux）**真实硬件采集**。
- **双协议标准 MCP 服务**：
  - **Stdio**：自动兼容换行分隔 NDJSON 与 `Content-Length` 两种帧格式；
  - **Streamable HTTP**：`server.py` 直接内置 `POST /mcp` 端点。
- **8 个 MCP Tools + 4 个 Resources + 4 个 Prompts**（全套含 MCP Tool `annotations` 只读声明，真数据驱动不造假）。
- **四位动态 SVG 坐堂半仙 + 六合一网页天机坛**：
  1. `今日黄历`：精确儒略日干支 + **二十四节气倒计时**、硅基五行雷达图、Top 3 真实内存进程条（仅名与 MB，不读命令行）、44 条编程宜忌库（叠加热核/内存/周五发版动态修正）。
  2. `六爻摇卦`：完整 **64 卦（文王卦序 #1–#64）** 金钱课三枚铜钱 + **64 卦全索引速查宝典**（支持关键词与吉凶筛选）。
  3. `报错驱邪`：**16 类真实报错妖魔诊断**（显存 OOM / 端口占用 / GBK 乱码 / 空指针 / CORS / 死递归 / 并发锁死 / Git 冲突等），关联实时硬件负载并给出三步破局清单与镇心咒。
  4. `答案之书`：128 签赛博秘卷（5 大章节）+ 硬件共鸣度 + **请半仙深度解签**。
  5. `风水 & 发版`：**一键发版红绿灯体检（GO / CAUTION / HOLD）** + 真实 Git 仓库风水堪舆 + 十二时辰择吉矩阵 + 变量/项目名赛博五格测吉。
  6. `请镇宅符`：6 大心愿主题，同时输出高颜值 SVG 电子灵符与零歧义纯等宽 ASCII 源码注释符。
- **右栏 MCP 实时演练台 v3.0**：支持 `tools/call`、`resources/read`、`prompts/get`，提供 **格式化预览 / 原始 JSON-RPC** 双视图切换与最近 5 次调用历史回放。
- **赛博电子木鱼 & 三主题典藏海报**：连击徽章 + **自动念经**模式；`1080×1440` PNG 海报支持 **玄金太虚 / 朱砂敕令 / 青玉灵枢** 三主题、自定义署名、迷你五行雷达与矢量六爻卦象。

---

## 🏗️ 架构总览

```text
AI 客户端（Antigravity / Claude Desktop / Cursor / HTTP Client）
        │                                  │
        ▼ Stdio (NDJSON / Content-Length)  ▼ Streamable HTTP (POST /mcp)
  mcp_server.py ───────────────────── server.py (默认端口 8792 + Web HUD)
        │                                  │
        └──────────► almanac_engine.py ◄───┘
            • 真实硬件天象（psutil 可选 / win32 ctypes / /proc）
            • 儒略日干支历法 + 硅基五行（金木水火土）
            • 44 条宜忌库 + 64 卦全库 + 128 签答案之书
            • 真实 Git 风水扫描 + 十二时辰择吉 + 五格测名 + ASCII/SVG 灵符
```

---

## 🚀 快速开始

### 1. 克隆并一键自检

```bash
git clone https://github.com/quq430228-netizen/cyber-code-almanac-mcp.git
cd cyber-code-almanac-mcp
python mcp_server.py --self-test
```

### 2. 启动太虚天机台 Web HUD

- **Windows**：双击 `启动代码黄历.bat`
- **命令行（全平台）**：
  ```bash
  python server.py
  ```
- 浏览器访问：`http://127.0.0.1:8792`（端口冲突时可用 `python server.py --port 8798`）。

### 3. 一键挂载到 AI 客户端（MCP）

#### Antigravity 自动总开关（自动备份原配置）

- Windows 直接双击 `一键开关MCP外挂.bat`；或命令行：
  ```bash
  python install_mcp.py --status       # 查看当前挂载状态
  python install_mcp.py --install      # 自动备份至 backups/ 并写入配置
  python install_mcp.py --uninstall    # 自动备份并安全移除
  python install_mcp.py --print-configs # 打印各客户端配置片段
  ```

#### 手动配置示例（Stdio）

```json
{
  "mcpServers": {
    "cyber-code-almanac": {
      "command": "python",
      "args": ["/path/to/cyber-code-almanac-mcp/mcp_server.py"]
    }
  }
}
```

#### Streamable HTTP 配置示例（先启动 `server.py`）

```json
{
  "mcpServers": {
    "cyber-code-almanac-http": {
      "url": "http://127.0.0.1:8792/mcp"
    }
  }
}
```

挂上后可以直接在对话里问 AI：
- *“帮我调用代码黄历看看今天写代码宜忌和电脑天象”*
- *“帮我起一卦：周五晚上要不要上线这个版本？”*
- *“帮我看看当前 Git 仓库的风水气场和代码怨气值”*
- *“给我画一张镇压 Bug 的 Python 注释灵符”*

---

## 🧰 MCP 能力一览

### 8 个 Tools（均附带 MCP `annotations` 只读标记）

| 工具名 | 参数 | 说明 |
| :--- | :--- | :--- |
| `cyber_almanac_today` | `focus?`, `date_override?` | 读取本机真实硬件天象、干支与二十四节气，推演今日代码宜忌 |
| `cyber_divine_hexagram` | `question`, `manual_lines?` | 完整周易六十四卦三币摇卦（本卦/动爻/变卦/工程指南） |
| `cyber_book_of_answers` | `question?`, `category?` | 翻阅 128 签赛博答案之书（5 大章节） |
| `cyber_git_fengshui` | `repo_path?` | 真实扫描 Git 仓库状态与近 20 次提交（非 Git 自动目录扫描） |
| `cyber_auspicious_moment` | `action?`, `identifier?` | 未来 24h 十二时辰择吉矩阵 + 变量/项目名赛博五格测吉 |
| `cyber_talisman_draw` | `wish?`, `keeper?`, `comment_style?` | 绘制可粘贴进源码注释的镇宅电子灵符 |
| `cyber_bug_exorcism` | `error_message`, `language?` | 16 类真实报错妖魔诊断 + 硬件关联分析 + 三步破局清单 |
| `cyber_deploy_check` | `service_name?`, `repo_path?` | 一键发版红绿灯综合体检（Git + 硬件 + 时辰 + 卦象） |

### 4 个 Resources & 4 个 Prompts

- **Resources**：`almanac://telemetry/live`、`almanac://today/markdown`、`almanac://hexagrams/index`、`almanac://system/diagnostics`
- **Prompts**：`daily-standup-divination`、`pre-deploy-ritual`、`rubber-duck-exorcism`、`bug-stacktrace-exorcism`

---

## 🧪 运行测试

```bash
python -m unittest discover -s tests -v
```

覆盖：`psutil` 与纯标准库硬件采样回退、儒略日干支锚点、全部 64 卦唯一完整性、128 签章节筛选、Git 与非 Git 风水堪舆、MCP Stdio（NDJSON + `Content-Length`）子进程全生命周期、Streamable HTTP `/mcp`、REST API、反造假错误校验与总开关备份/回退测试。

---

## 📁 目录结构

```text
.
├── almanac_engine.py        # 核心天机引擎（零强制依赖）
├── mcp_server.py            # 标准 MCP 服务（Stdio 双帧 + CLI 自检）
├── server.py                # Web HUD + Streamable HTTP MCP 双模服务（默认 8792）
├── install_mcp.py           # 安全 MCP 总开关（自动备份 + 日志）
├── static/                  # OLED 黑金青朱砂原生前端（HTML/CSS/JS）
├── tests/                   # 自动化单元与集成测试
├── 启动代码黄历.bat           # Windows 一键启动 Web HUD
├── 一键开关MCP外挂.bat        # Windows 一键开关 MCP 挂载
├── 使用说明.md               # 详细中文使用手册与 FAQ
└── 开发文档.md               # 技术规格与验证记录
```

---

## 🔒 隐私与诚实性说明

- **绝不造假**：硬件采样会明确返回 `telemetry_source`（`psutil` / `win32_ctypes` / `posix_stdlib`）；非 Git 目录明确标注 `is_git_repo: false`；离线批命醒目标注 `本地天机（非真 AI）`，切到 `Edge 免Key` 或 `API 极速` 模式失败时会直接返回直白中文错误，绝不用离线剧本冒充真大模型。
- **密钥零落盘**：自定义 API Key 仅保存在本机浏览器 `localStorage`（`cyber_code_almanac_api_v1`），绝不写入后端代码、配置文件、日志或 Git 仓库。
- **安全边界**：本工具不会自动启动或操控浏览器，也不会读取任何浏览器 Cookie 库。
