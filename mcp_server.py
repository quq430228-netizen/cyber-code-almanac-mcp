# -*- coding: utf-8 -*-
"""
赛博赛半仙 · 代码黄历标准 MCP 服务 (mcp_server.py)
零第三方依赖，支持：
1. Stdio 双协议帧自动识别：NDJSON（换行分隔）与 Content-Length Header 帧。
2. 6 个 MCP Tools（今日黄历、六爻摇卦、答案之书、Git 风水、择吉测名、电子灵符）。
3. 3 个 MCP Resources（实时硬件天象、今日黄历 Markdown、64 卦全索引）。
4. 3 个 MCP Prompts（每日站会算卦、发版前开光仪式、橡皮鸭除虫法事）。
5. 命令行交互自测模式：--cli / --self-test / --tool <name>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

# 确保同目录 almanac_engine 可直接导入（无论从哪个工作目录拉起 MCP）
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import almanac_engine as ae  # noqa: E402

SERVER_NAME = "cyber-code-almanac"
SERVER_VERSION = "3.0.0"


def log_err(msg: str) -> None:
    sys.stderr.write(f"[{SERVER_NAME}] {msg}\n")
    sys.stderr.flush()


# ---------------------------------------------------------------------------
# Markdown 渲染器（供 LLM 高质量引用）
# ---------------------------------------------------------------------------

def format_almanac_md(data: dict[str, Any]) -> str:
    gz = data["ganzhi"]
    wx = gz["silicon_wuxing"]
    tel = data["telemetry"]
    sky = tel["sky_phenomenon"]
    st = gz.get("solar_term") or {}
    st_txt = f" ｜ **节气**：{st.get('summary')}" if st.get("summary") else ""

    yi_lines = "\n".join(f"- **宜 · {it['title']}**：{it['reason']}（{it['source']}）" for it in data["yi_list"])
    ji_lines = "\n".join(f"- **忌 · {it['title']}**：{it['reason']}（{it['source']}）" for it in data["ji_list"])
    wx_line = " ｜ ".join(f"{k} {v}" for k, v in wx["scores"].items())

    return (
        f"# 📅 赛博代码黄历 · {data['date']}（{data['weekday_cn']}）\n"
        f"> **干支**：{gz['full_bazi']} ｜ **时辰**：{gz['shichen_name']}（{gz['shichen_alias']} {gz['shichen_range']}）{st_txt}\n"
        f"> **天象**：{sky['title']} — {sky['summary']}\n"
        f"> **实时采样**（来源 `{tel['telemetry_source']}`）：CPU `{tel['cpu_percent']}%` · RAM `{tel['memory_percent']}%` ({tel['memory_used_gb']}/{tel['memory_total_gb']} GB) · 磁盘 `{tel['disk_percent']}%` · 进程 `{tel['process_count']}` · 已开机 `{tel['uptime_hours']}h`\n\n"
        f"## 签运评级：**{data['fortune_level']}**（{data['fortune_score']} / 100）\n"
        f"- 聚焦方向：`{data['focus']}` ｜ 值神：**{data['guardian_spirit']}**\n\n"
        f"### ✅ 今日宜\n{yi_lines}\n\n"
        f"### ⛔ 今日忌\n{ji_lines}\n\n"
        f"### 🧭 硅基五行（最旺：{wx['dominant']} ｜ 最缺：{wx['lacking']}）\n"
        f"- 五行分布：{wx_line}\n"
        f"- 调和建议：{wx['advice']}\n\n"
        f"### 🍀 今日吉物\n"
        f"- 幸运技术：`{data['lucky_stack']}` ｜ 快捷键：`{data['lucky_shortcut']}` ｜ 吉利端口：`:{data['auspicious_port']}`\n"
        f"- 续命饮品：{data['lucky_drink']} ｜ 吉位：{data['seat_direction']}\n"
        f"- **定场诗**：*{data['daily_verse']}*\n"
    )


def format_hexagram_md(data: dict[str, Any]) -> str:
    p = data["primary"]
    t = data["transformed"]
    # 自顶向下渲染（上爻在最上，符合传统卦象阅读习惯）
    lines_ascii = "\n".join(
        f"  {ln['position_name']}  {ln['glyph']}  ({ln['type_label']}) — {ln['cyber_note']}"
        for ln in reversed(data["lines"])
    )
    mv_str = "、".join(data["moving_positions"]) if data["moving_positions"] else "无（静卦）"

    out = (
        f"# ☯ 六爻赛博摇卦 · 第 {p['number']} 卦「{p['name']}」{p['unicode_hexagram']}\n"
        f"- **所问**：{data['question']}\n"
        f"- **起卦方式**：`{data['toss_mode']}` ｜ **天象快照**：CPU `{data['telemetry_snapshot']['cpu_percent']}%` · RAM `{data['telemetry_snapshot']['memory_percent']}%`\n"
        f"- **卦象评级**：**{p['grade']}**（上{p['upper_trigram']['symbol']}{p['upper_trigram']['name']}{p['upper_trigram']['nature']} / 下{p['lower_trigram']['symbol']}{p['lower_trigram']['name']}{p['lower_trigram']['nature']}）\n"
        f"- **动爻**：{mv_str}\n\n"
        f"```text\n{lines_ascii}\n```\n\n"
        f"### 本卦判词\n"
        f"- **传统要义**：{p['classic_judgment']}\n"
        f"- **赛博卦辞**：{p['cyber_interpretation']}\n"
        f"- **行动指南**：{p['action_guide']}\n"
    )
    if t:
        out += (
            f"\n### 变卦（之卦）· 第 {t['number']} 卦「{t['name']}」{t['unicode_hexagram']}（{t['grade']}）\n"
            f"- **赛博演变**：{t['cyber_interpretation']}\n"
            f"- **后手建议**：{t['action_guide']}\n"
        )
    out += f"\n> **总断**：{data['synthesis']}\n"
    return out


def format_answer_book_md(data: dict[str, Any]) -> str:
    e = data["entry"]
    return (
        f"# 📖 赛博答案之书 · {e['page_no']}（{e['chapter']}）\n"
        f"- **所惑**：{data['question']}\n"
        f"- **硬件共鸣度**：`{data['resonance_percent']}%`（CPU `{data['telemetry_snapshot']['cpu_percent']}%` · RAM `{data['telemetry_snapshot']['memory_percent']}%`）\n\n"
        f"> ## 「{e['answer_cn']}」\n"
        f"> *{e['answer_en']}*\n\n"
        f"**半仙批注**：{e['subtext']}\n"
    )


def format_git_fengshui_md(data: dict[str, Any]) -> str:
    if not data.get("ok"):
        return f"# ❌ 风水堪舆失败\n- 路径：`{data.get('path')}`\n- 原因：{data.get('error')}\n"
    findings = "\n".join(f"- {f}" for f in data["findings"])
    advice = "\n".join(f"- {a}" for a in data["advice"])
    if data["is_git_repo"]:
        wt = data["working_tree"]
        cs = data["commit_stats"]
        recent = "\n".join(f"  - `{s}`" for s in cs["recent_subjects"]) or "  - （暂无提交）"
        return (
            f"# 🧭 Git 仓库风水堪舆 · {data['repo_name']}\n"
            f"- **路径**：`{data['path']}` ｜ **分支**：`{data['branch']}`\n"
            f"- **气场评级**：**{data['aura_title']}**\n"
            f"- **风水吉分**：`{data['fengshui_score']}/100` ｜ **代码怨气值**：`{data['resentment_level']}/100`\n"
            f"- **工作区**：已暂存 `{wt['staged']}` · 已修改 `{wt['modified']}` · 未跟踪 `{wt['untracked']}` · 冲突 `{wt['conflicts']}`（{wt['diff_shortstat']}）\n"
            f"- **近 {cs['sampled']} 次提交**：深夜提交占比 `{cs['late_night_ratio']}%` · 救火关键词占比 `{cs['panic_ratio']}%`\n\n"
            f"### 勘测所见\n{findings}\n\n"
            f"### 镇宅改运建议\n{advice}\n\n"
            f"### 最近提交摘要\n{recent}\n"
        )
    ds = data["dir_stats"]
    exts = "、".join(f"`{x['ext']}`({x['count']})" for x in ds["top_extensions"]) or "无"
    return (
        f"# 🧭 目录灵气堪舆（非 Git 仓库）· {data['repo_name']}\n"
        f"- **路径**：`{data['path']}` ｜ **气场**：**{data['aura_title']}**\n"
        f"- **灵气分**：`{data['fengshui_score']}/100` ｜ **杂乱度**：`{data['resentment_level']}/100`\n"
        f"- **顶层统计**：文件 `{ds['files']}` · 子目录 `{ds['dirs']}` · 24h 内变动 `{ds['recent_24h_files']}` · 最大文件 `{ds['largest_file']}` ({ds['largest_kb']} KB)\n"
        f"- **主要后缀**：{exts}\n\n"
        f"### 勘测所见\n{findings}\n\n"
        f"### 整理建议\n{advice}\n"
    )


def format_auspicious_md(data: dict[str, Any]) -> str:
    b = data["best_window"]
    w = data["avoid_window"]
    rows = "\n".join(
        f"| {it['shichen']}（{it['alias']}）{' 👈当前' if it['is_current'] else ''} | {it['range']} | {it['score']} | {it['level']} |"
        for it in data["timeline"]
    )
    out = (
        f"# ⏰ 十二时辰择吉 · {data['action']}\n"
        f"- **日柱**：{data['ganzhi_day']}日 ｜ **当前**：{data['current_shichen']}\n"
        f"- **今日最佳窗口**：**{b['shichen']}（{b['range']}，{b['score']} 分 · {b['level']}）**\n"
        f"- **最宜避开窗口**：**{w['shichen']}（{w['range']}，{w['score']} 分 · {w['level']}）**\n\n"
        f"| 时辰 | 时段 | 吉分 | 评级 |\n| :--- | :--- | :---: | :---: |\n{rows}\n"
    )
    naming = data.get("naming")
    if naming:
        issues = "\n".join(f"- {x}" for x in naming["issues"])
        sugs = "、".join(f"`{s}`" for s in naming["suggestions"])
        out += (
            f"\n## 🏷️ 标识符赛博五格测名：`{naming['identifier']}`\n"
            f"- **评级**：**{naming['grade']}**（`{naming['score']}/100`）｜ **风格**：`{naming['style']}` ｜ **五格数理**：`{naming['ascii_numerology']}`\n"
            f"- **诊断**：\n{issues}\n"
            f"- **推荐更佳命名**：{sugs}\n"
        )
    return out


def format_talisman_md(data: dict[str, Any]) -> str:
    return (
        f"# 🧧 {data['title']}（编号 {data['serial']}）\n"
        f"- 奉符人：`{data['keeper']}` ｜ {data['day_gz']}日 {data['shichen_name']} ｜ 实时天象：{data['telemetry_note']}\n"
        f"- 注释格式：`{data['comment_style']}`（可直接粘贴到源码顶部镇宅）\n\n"
        f"```text\n{data['ascii_comment']}\n```\n"
    )


def format_bug_exorcism_md(data: dict[str, Any]) -> str:
    if not data.get("ok"):
        return f"# ❌ 驱邪诊断失败\n- 原因：{data.get('error')}\n"
    steps = "\n".join(f"{i+1}. {s}" for i, s in enumerate(data["debug_steps"]))
    return (
        f"# ⚔️ 赛博报错驱邪 · {data['demon_name']}\n"
        f"- **分类**：{data['category']} ｜ **煞气评级**：**{data['severity']}** ｜ **语言推测**：`{data['language_detected']}`\n"
        f"- **命中指纹**：`{data['matched_pattern']}`\n"
        f"- **硬件关联**：{data['hardware_correlation']}\n\n"
        f"### 病根直指\n{data['root_cause_hint']}\n\n"
        f"### 三步破局清单\n{steps}\n\n"
        f"> **镇心咒**：*{data['calming_mantra']}*\n"
    )


def format_deploy_check_md(data: dict[str, Any]) -> str:
    icon = {"GO": "🟢", "CAUTION": "🟡", "HOLD": "🔴"}.get(data["verdict_code"], "⚪")
    blk = "\n".join(f"- ⛔ {b}" for b in data["blockers"]) or "- 无硬阻塞项"
    wrn = "\n".join(f"- ⚠️ {w}" for w in data["warnings"]) or "- 无预警项"
    okp = "\n".join(f"- ✅ {p}" for p in data["passed_checks"]) or "- 暂无"
    hx = data["hexagram_summary"]
    return (
        f"# {icon} 发版红绿灯体检 · {data['service_name']}\n"
        f"- **综合结论**：**{data['verdict_label']}**（`{data['readiness_score']}/100`）\n"
        f"- **目录**：`{data['repo_path']}` ｜ **最佳窗口**：{data['best_window']['shichen']}（{data['best_window']['range']}）\n"
        f"- **卦象参考**：第 {hx['number']} 卦「{hx['name']}」（{hx['grade']}）— {hx['action_guide']}\n\n"
        f"### 硬阻塞（Blockers）\n{blk}\n\n"
        f"### 风险提醒（Warnings）\n{wrn}\n\n"
        f"### 已通过项（Passed）\n{okp}\n"
    )


# ---------------------------------------------------------------------------
# MCP Tools / Resources / Prompts 元数据定义
# ---------------------------------------------------------------------------

def _ro_ann(idempotent: bool = False) -> dict[str, bool]:
    return {
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": idempotent,
        "openWorldHint": False,
    }


TOOLS: list[dict[str, Any]] = [
    {
        "name": "cyber_almanac_today",
        "description": "读取本机真实 CPU、内存、磁盘、运行时间与进程数作为“赛博天象”，结合儒略日干支历法、二十四节气与硅基五行，生成今日程序员代码黄历（宜忌、运势分、幸运技术、吉位与定场诗）。",
        "annotations": _ro_ann(False),
        "inputSchema": {
            "type": "object",
            "properties": {
                "focus": {
                    "type": "string",
                    "description": "今日聚焦方向：通用编码 / 惊险发版 / 祖传重构 / 玄学调Bug / 考研408",
                    "enum": ae.FOCUS_OPTIONS,
                    "default": "通用编码",
                },
                "date_override": {
                    "type": "string",
                    "description": "可选指定日期（YYYY-MM-DD），留空则使用本机今日日期。",
                    "default": "",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "cyber_divine_hexagram",
        "description": "使用传统三枚铜钱金钱课（融合本机实时硬件熵），为你的编程难题、上线决策或 Bug 排查起出完整周易六十四卦（含本卦、动爻、变卦、赛博卦辞与行动建议）。",
        "annotations": _ro_ann(False),
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {
                    "type": "string",
                    "description": "你想占卜的问题，例如：周五晚上要不要推这个热修复？",
                },
                "manual_lines": {
                    "type": "array",
                    "description": "可选：手动摇出的 6 爻数值（初爻到上爻，每项只能是 6/7/8/9）。",
                    "items": {"type": "integer", "enum": [6, 7, 8, 9]},
                    "minItems": 6,
                    "maxItems": 6,
                },
            },
            "required": ["question"],
            "additionalProperties": False,
        },
    },
    {
        "name": "cyber_book_of_answers",
        "description": "翻阅内置 128 签《赛博答案之书》（涵盖决断卷、Debug玄学卷、架构禅机卷、护体上岸卷、摸鱼哲学卷），返回带硬件实时共鸣度的神谕签文。",
        "annotations": _ro_ann(False),
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {
                    "type": "string",
                    "description": "心中所惑（可选）。",
                    "default": "",
                },
                "category": {
                    "type": "string",
                    "description": "指定章节或 all（全部随机）",
                    "enum": ["all"] + list(ae._ANSWER_CHAPTERS.keys()),
                    "default": "all",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "cyber_git_fengshui",
        "description": "真实扫描指定目录的 Git 状态（分支、冲突、未提交变动、近 20 次提交的深夜/救火占比）或非 Git 目录文件结构，诊断仓库风水吉分与代码怨气值。",
        "annotations": _ro_ann(True),
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo_path": {
                    "type": "string",
                    "description": "目标仓库或文件夹路径，默认当前工作目录 '.'。",
                    "default": ".",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "cyber_auspicious_moment",
        "description": "测算未来 24 小时十二时辰对特定工程动作的吉凶分数矩阵，并可选对变量/函数/分支/项目名进行赛博五格测吉与命名规范诊断。",
        "annotations": _ro_ann(True),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "description": "目标动作类型",
                    "enum": list(ae.ACTION_PROFILES.keys()),
                    "default": "上线发版",
                },
                "identifier": {
                    "type": "string",
                    "description": "可选：待测吉的变量名、函数名、分支名或仓库名。",
                    "default": "",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "cyber_talisman_draw",
        "description": "绘制一张可粘贴进源码注释的赛博镇宅电子灵符（ASCII 框线符 + 实时天象印玺编号），支持 6 大心愿主题与 Python/JS/C/纯文本注释风格。",
        "annotations": _ro_ann(True),
        "inputSchema": {
            "type": "object",
            "properties": {
                "wish": {
                    "type": "string",
                    "description": "灵符心愿主题",
                    "enum": list(ae.TALISMAN_THEMES.keys()),
                    "default": "镇压Bug",
                },
                "keeper": {
                    "type": "string",
                    "description": "奉符人昵称",
                    "default": "赛博道友",
                },
                "comment_style": {
                    "type": "string",
                    "description": "注释风格：python / js / block / plain",
                    "enum": ["python", "js", "block", "plain"],
                    "default": "python",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "cyber_bug_exorcism",
        "description": "识别并驱除 16 类常见开发报错/异常栈（OOM、端口占用、GBK乱码、空指针、CORS、缺包、死递归、并发锁死、Git冲突等），结合本机实时硬件状态给出三步排查清单与镇心咒。",
        "annotations": _ro_ann(True),
        "inputSchema": {
            "type": "object",
            "properties": {
                "error_message": {
                    "type": "string",
                    "description": "报错文本或异常堆栈片段。",
                },
                "language": {
                    "type": "string",
                    "description": "可选语言提示（默认 auto 自动识别）。",
                    "default": "auto",
                },
            },
            "required": ["error_message"],
            "additionalProperties": False,
        },
    },
    {
        "name": "cyber_deploy_check",
        "description": "一键发版红绿灯综合体检：融合真实 Git 仓库冲突/未提交检查、实时 CPU/内存/磁盘、周五/时辰择吉与六爻卦象，输出 GO / CAUTION / HOLD 结论与发版护体符。",
        "annotations": _ro_ann(False),
        "inputSchema": {
            "type": "object",
            "properties": {
                "service_name": {
                    "type": "string",
                    "description": "待发版的服务或项目名。",
                    "default": "当前项目",
                },
                "repo_path": {
                    "type": "string",
                    "description": "目标仓库目录路径，默认 '.'。",
                    "default": ".",
                },
            },
            "additionalProperties": False,
        },
    },
]

RESOURCES: list[dict[str, Any]] = [
    {
        "uri": "almanac://telemetry/live",
        "name": "本机实时硬件天象 JSON",
        "description": "实时采集 CPU、内存、磁盘、开机时长、进程数与天象判词。",
        "mimeType": "application/json",
    },
    {
        "uri": "almanac://today/markdown",
        "name": "今日赛博代码黄历 Markdown",
        "description": "当日本机实时天象生成的完整代码黄历报告。",
        "mimeType": "text/markdown",
    },
    {
        "uri": "almanac://hexagrams/index",
        "name": "周易六十四卦赛博全索引",
        "description": "完整 64 卦文王卦序、符号、传统要义与赛博代码释义。",
        "mimeType": "application/json",
    },
    {
        "uri": "almanac://system/diagnostics",
        "name": "MCP 服务自检与运行诊断 JSON",
        "description": "返回服务版本、工具/资源/提示数量、采集源与环境摘要。",
        "mimeType": "application/json",
    },
]

PROMPTS: list[dict[str, Any]] = [
    {
        "name": "daily-standup-divination",
        "description": "开工/早会前结合实时天象黄历，生成今日开发避坑与鼓励开场白。",
        "arguments": [
            {"name": "focus", "description": "今日主攻方向（如：惊险发版 / 考研408）", "required": False},
        ],
    },
    {
        "name": "pre-deploy-ritual",
        "description": "上线发版前的完整玄学+工程双检仪式（黄历+六爻+十二时辰+镇宅符）。",
        "arguments": [
            {"name": "service_name", "description": "即将发布的服务或项目名", "required": True},
        ],
    },
    {
        "name": "rubber-duck-exorcism",
        "description": "被诡异 Bug 折磨时调用的“赛博橡皮鸭驱邪法事”，先给心理缓冲再按工程规律定位根因。",
        "arguments": [
            {"name": "symptom", "description": "Bug 的简短症状描述", "required": True},
        ],
    },
    {
        "name": "bug-stacktrace-exorcism",
        "description": "粘贴真实报错栈，调用 16 类驱邪诊断与镇宅符，生成精确排查路线。",
        "arguments": [
            {"name": "error_message", "description": "报错文本或异常栈", "required": True},
        ],
    },
]


# ---------------------------------------------------------------------------
# 核心分发器（Stdio 与 Streamable HTTP 共用）
# ---------------------------------------------------------------------------

def _execute_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(args, dict):
        args = {}
    if name == "cyber_almanac_today":
        data = ae.generate_daily_almanac(
            focus=str(args.get("focus", "通用编码")),
            date_override=str(args.get("date_override", "")),
        )
        text = format_almanac_md(data)
    elif name == "cyber_divine_hexagram":
        question = str(args.get("question", "")).strip()
        if not question:
            return {
                "content": [{"type": "text", "text": "参数错误：question 不能为空，请写下你要占卜的问题。"}],
                "isError": True,
            }
        manual_lines = args.get("manual_lines")
        if manual_lines is not None:
            if not (isinstance(manual_lines, list) and len(manual_lines) == 6 and all(x in (6, 7, 8, 9) for x in manual_lines)):
                return {
                    "content": [{"type": "text", "text": "参数错误：manual_lines 必须是长度为 6、元素仅为 6/7/8/9 的整数数组。"}],
                    "isError": True,
                }
        data = ae.divine_hexagram(question=question, manual_lines=manual_lines)
        text = format_hexagram_md(data)
    elif name == "cyber_book_of_answers":
        data = ae.consult_answer_book(
            question=str(args.get("question", "")),
            category=str(args.get("category", "all")),
        )
        text = format_answer_book_md(data)
    elif name == "cyber_git_fengshui":
        data = ae.analyze_git_fengshui(target_path=str(args.get("repo_path", ".")))
        text = format_git_fengshui_md(data)
        if not data.get("ok"):
            return {"content": [{"type": "text", "text": text}], "structuredContent": data, "isError": True}
    elif name == "cyber_auspicious_moment":
        data = ae.calc_auspicious_moment_and_name(
            action=str(args.get("action", "上线发版")),
            identifier=str(args.get("identifier", "")),
        )
        text = format_auspicious_md(data)
    elif name == "cyber_talisman_draw":
        data = ae.draw_cyber_talisman(
            wish=str(args.get("wish", "镇压Bug")),
            keeper=str(args.get("keeper", "赛博道友")),
            comment_style=str(args.get("comment_style", "python")),
        )
        text = format_talisman_md(data)
    elif name == "cyber_bug_exorcism":
        err_msg = str(args.get("error_message", "")).strip()
        if not err_msg:
            return {
                "content": [{"type": "text", "text": "参数错误：error_message 不能为空，请粘贴报错文本或异常栈。"}],
                "isError": True,
            }
        data = ae.exorcise_bug_stacktrace(
            error_message=err_msg,
            language=str(args.get("language", "auto")),
        )
        text = format_bug_exorcism_md(data)
        if not data.get("ok"):
            return {"content": [{"type": "text", "text": text}], "structuredContent": data, "isError": True}
    elif name == "cyber_deploy_check":
        data = ae.evaluate_deploy_readiness(
            service_name=str(args.get("service_name", "当前项目")),
            repo_path=str(args.get("repo_path", ".")),
        )
        text = format_deploy_check_md(data)
    else:
        return {
            "content": [{"type": "text", "text": f"未知工具：{name}。可用工具：{[t['name'] for t in TOOLS]}"}],
            "isError": True,
        }

    return {
        "content": [{"type": "text", "text": text}],
        "structuredContent": data,
        "isError": False,
    }


def _read_resource(uri: str) -> dict[str, Any]:
    if uri == "almanac://telemetry/live":
        tel = ae.collect_telemetry()
        return {
            "contents": [{
                "uri": uri,
                "mimeType": "application/json",
                "text": json.dumps(tel, ensure_ascii=False, indent=2),
            }]
        }
    if uri == "almanac://today/markdown":
        almanac = ae.generate_daily_almanac()
        return {
            "contents": [{
                "uri": uri,
                "mimeType": "text/markdown",
                "text": format_almanac_md(almanac),
            }]
        }
    if uri == "almanac://hexagrams/index":
        idx = ae.get_hexagram_index_summary()
        return {
            "contents": [{
                "uri": uri,
                "mimeType": "application/json",
                "text": json.dumps(idx, ensure_ascii=False, indent=2),
            }]
        }
    if uri == "almanac://system/diagnostics":
        tel = ae.collect_telemetry()
        diag = {
            "server_name": SERVER_NAME,
            "version": SERVER_VERSION,
            "tools_count": len(TOOLS),
            "resources_count": len(RESOURCES),
            "prompts_count": len(PROMPTS),
            "hexagrams_count": len(ae.HEXAGRAMS_64),
            "answer_book_entries": len(ae.ANSWER_BOOK_ENTRIES),
            "almanac_activities": len(ae.ALMANAC_ACTIVITIES),
            "bug_demon_rules": len(ae.BUG_DEMON_RULES),
            "telemetry_source": tel["telemetry_source"],
            "python_version": tel["python_version"],
            "os_summary": tel["os_summary"],
        }
        return {
            "contents": [{
                "uri": uri,
                "mimeType": "application/json",
                "text": json.dumps(diag, ensure_ascii=False, indent=2),
            }]
        }
    raise KeyError(f"Resource not found: {uri}")


def _get_prompt(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "daily-standup-divination":
        focus = str(args.get("focus") or "通用编码")
        return {
            "description": "开工早会赛博黄历开场白",
            "messages": [{
                "role": "user",
                "content": {
                    "type": "text",
                    "text": (
                        f"请先调用 `cyber_almanac_today` 工具（focus='{focus}'）读取我电脑此刻的真实硬件天象与今日代码黄历，"
                        "再用幽默利落又不失实用的语气给我一份 120 字以内的开工提示（重点列出今日最该做和最该避开的一件事）。"
                    ),
                },
            }],
        }
    if name == "pre-deploy-ritual":
        svc = str(args.get("service_name") or "当前项目")
        return {
            "description": "上线发版前玄学+工程双检仪式",
            "messages": [{
                "role": "user",
                "content": {
                    "type": "text",
                    "text": (
                        f"我准备发布【{svc}】。请依次调用 `cyber_almanac_today`（focus='惊险发版'）、"
                        f"`cyber_divine_hexagram`（question='现在发布{svc}是否平稳无坑？'）、"
                        "`cyber_auspicious_moment`（action='上线发版'）和 `cyber_talisman_draw`（wish='发版平安'），"
                        "最后结合真实硬件天象与工程检查清单给出是否建议立即发版的结论，并附上那张可放进注释的镇宅灵符。"
                    ),
                },
            }],
        }
    if name == "rubber-duck-exorcism":
        symptom = str(args.get("symptom") or "神秘复现失败的 Bug")
        return {
            "description": "橡皮鸭驱邪法事",
            "messages": [{
                "role": "user",
                "content": {
                    "type": "text",
                    "text": (
                        f"我被这个 Bug 折磨疯了：{symptom}。"
                        "请先调用 `cyber_book_of_answers`（category='Debug玄学卷'）和 `cyber_talisman_draw`（wish='镇压Bug'）安抚一下道心，"
                        "然后切换回严谨工程师视角，给我 3 条最有可能的排查步骤（从成本最低的开始）。"
                    ),
                },
            }],
        }
    if name == "bug-stacktrace-exorcism":
        err_msg = str(args.get("error_message") or "Unknown error")
        return {
            "description": "报错堆栈驱邪诊断",
            "messages": [{
                "role": "user",
                "content": {
                    "type": "text",
                    "text": (
                        f"请调用 `cyber_bug_exorcism` 分析以下真实报错并附上一张 `cyber_talisman_draw`（wish='镇压Bug'）注释符，"
                        f"随后按步骤给出最小修复方案：\n\n{err_msg}"
                    ),
                },
            }],
        }
    raise KeyError(f"Prompt not found: {name}")


def dispatch_rpc(req: dict[str, Any]) -> dict[str, Any] | None:
    """处理单条 JSON-RPC 2.0 消息；通知（无 id）返回 None。"""
    if not isinstance(req, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}

    req_id = req.get("id")
    method = req.get("method", "")
    params = req.get("params") or {}

    if req_id is None:
        return None

    def ok(result: dict[str, Any]) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    def err(code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}

    if method == "initialize":
        client_proto = params.get("protocolVersion") or "2024-11-05"
        return ok({
            "protocolVersion": client_proto,
            "capabilities": {
                "tools": {"listChanged": False},
                "resources": {"listChanged": False},
                "prompts": {"listChanged": False},
            },
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        })
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        t_name = str(params.get("name", ""))
        t_args = params.get("arguments") or {}
        try:
            return ok(_execute_tool(t_name, t_args))
        except Exception as exc:
            log_err(f"Tool execution error ({t_name}): {exc}")
            return ok({
                "content": [{"type": "text", "text": f"工具执行异常 ({t_name}): {exc}"}],
                "isError": True,
            })
    if method == "resources/list":
        return ok({"resources": RESOURCES})
    if method == "resources/read":
        uri = str(params.get("uri", ""))
        try:
            return ok(_read_resource(uri))
        except KeyError as exc:
            return err(-32002, str(exc))
    if method == "prompts/list":
        return ok({"prompts": PROMPTS})
    if method == "prompts/get":
        p_name = str(params.get("name", ""))
        p_args = params.get("arguments") or {}
        try:
            return ok(_get_prompt(p_name, p_args))
        except KeyError as exc:
            return err(-32602, str(exc))

    return err(-32601, f"Method not found: {method}")


# ---------------------------------------------------------------------------
# Stdio 传输层（自动兼容 NDJSON 与 Content-Length 两种帧格式）
# ---------------------------------------------------------------------------

def _write_message(msg: dict[str, Any], framing: str) -> None:
    payload = json.dumps(msg, ensure_ascii=False).encode("utf-8")
    if framing == "content-length":
        header = f"Content-Length: {len(payload)}\r\n\r\n".encode("ascii")
        sys.stdout.buffer.write(header + payload)
    else:
        sys.stdout.buffer.write(payload + b"\n")
    sys.stdout.buffer.flush()


def serve_stdio() -> None:
    buf = sys.stdin.buffer
    while True:
        first_line = buf.readline()
        if not first_line:
            break
        stripped = first_line.strip()
        if not stripped:
            continue

        framing = "ndjson"
        raw_body: bytes

        if stripped.lower().startswith(b"content-length:"):
            framing = "content-length"
            try:
                content_len = int(stripped.split(b":", 1)[1].strip())
            except ValueError:
                log_err(f"Invalid Content-Length header: {stripped!r}")
                continue
            # 读取剩余头直到空行
            while True:
                hdr = buf.readline()
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            raw_body = buf.read(content_len)
        else:
            raw_body = stripped

        try:
            req = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            log_err(f"Invalid JSON input: {exc}")
            _write_message(
                {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}},
                framing,
            )
            continue

        if isinstance(req, list):
            responses = []
            for item in req:
                resp = dispatch_rpc(item)
                if resp is not None:
                    responses.append(resp)
            if responses:
                payload = json.dumps(responses, ensure_ascii=False).encode("utf-8")
                if framing == "content-length":
                    sys.stdout.buffer.write(f"Content-Length: {len(payload)}\r\n\r\n".encode("ascii") + payload)
                else:
                    sys.stdout.buffer.write(payload + b"\n")
                sys.stdout.buffer.flush()
        else:
            resp = dispatch_rpc(req)
            if resp is not None:
                _write_message(resp, framing)


# ---------------------------------------------------------------------------
# 命令行快捷调试与自检
# ---------------------------------------------------------------------------

def run_self_test() -> int:
    print(f"=== {SERVER_NAME} v{SERVER_VERSION} Self-Test ===")
    init_resp = dispatch_rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}})
    assert init_resp and init_resp["result"]["serverInfo"]["name"] == SERVER_NAME
    tools_resp = dispatch_rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    tool_names = [t["name"] for t in tools_resp["result"]["tools"]]
    print(f"Tools ({len(tool_names)}): {', '.join(tool_names)}")

    checks = [
        ("cyber_almanac_today", {"focus": "通用编码"}),
        ("cyber_divine_hexagram", {"question": "今晚写完项目上传 GitHub 顺不顺？"}),
        ("cyber_book_of_answers", {"question": "要不要喝杯水？", "category": "all"}),
        ("cyber_git_fengshui", {"repo_path": str(SCRIPT_DIR)}),
        ("cyber_auspicious_moment", {"action": "上线发版", "identifier": "tmpDataFinal2"}),
        ("cyber_talisman_draw", {"wish": "镇压Bug", "keeper": "道友"}),
        ("cyber_bug_exorcism", {"error_message": "torch.OutOfMemoryError: CUDA out of memory"}),
        ("cyber_deploy_check", {"service_name": "SelfTestSvc", "repo_path": str(SCRIPT_DIR)}),
    ]
    for name, args in checks:
        res = dispatch_rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": name, "arguments": args}})
        is_err = res["result"].get("isError", False)
        text_len = len(res["result"]["content"][0]["text"])
        print(f"  [OK={not is_err}] {name} -> {text_len} chars")
        if is_err:
            return 1
    print("All MCP self-tests passed!")
    return 0


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="赛博赛半仙·代码黄历 MCP 服务器")
    parser.add_argument("--self-test", action="store_true", help="执行一次全部 6 个工具的内置自检")
    parser.add_argument("--tool", type=str, default="", help="命令行直接调用单个工具并打印结果")
    parser.add_argument("--args", type=str, default="{}", help="配合 --tool 使用的 JSON 参数字符串")
    parser.add_argument("--cli", action="store_true", help="直接打印今日赛博代码黄历与灵符")
    args = parser.parse_args()

    if args.self_test:
        raise SystemExit(run_self_test())
    if args.tool:
        parsed_args = json.loads(args.args)
        res = _execute_tool(args.tool, parsed_args)
        print(res["content"][0]["text"])
        raise SystemExit(1 if res.get("isError") else 0)
    if args.cli:
        print(_execute_tool("cyber_almanac_today", {"focus": "通用编码"})["content"][0]["text"])
        print()
        print(_execute_tool("cyber_talisman_draw", {"wish": "镇压Bug"})["content"][0]["text"])
        raise SystemExit(0)

    serve_stdio()


if __name__ == "__main__":
    main()
