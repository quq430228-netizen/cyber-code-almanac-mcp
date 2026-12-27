# -*- coding: utf-8 -*-
"""
赛博赛半仙 · 太虚代码黄历 Web HUD 与 Streamable HTTP MCP 双模后端 (server.py)
默认端口：8792（避开 8788 审讯室 / 8789 斗兽场 / 8790 RPG 状态栏 / 8791 蝴蝶效应）
- 纯 Python 3.12 标准库，零第三方依赖，0 MB 本地显存占用。
- 同时暴露 Streamable HTTP MCP 端点：POST /mcp（直接复用 mcp_server.dispatch_rpc）。
- 严格区分真假模式：offline 标注「本地天机引擎（非真大模型）」；bridge/api 失败直接返回 HTTP 400 中文原因。
- API Key 绝不落盘、不写日志，仅从当次请求体内存转发。
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import almanac_engine as ae  # noqa: E402
import install_mcp  # noqa: E402
import mcp_server  # noqa: E402

VERSION = "3.0.0"
DEFAULT_PORT = 8792
BRIDGE_HUB_URL = os.environ.get("GEMINI_BRIDGE_HUB_URL", "http://127.0.0.1:18765")
BRIDGE_HUB_SCRIPT = Path(
    r"C:\Users\azhi\.gemini\antigravity\scratch\edge-gemini-bridge\server\bridge_hub.py"
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

# ---------------------------------------------------------------------------
# 4 位坐堂赛博大师人设
# ---------------------------------------------------------------------------

MASTERS: list[dict[str, Any]] = [
    {
        "id": "xuanwei",
        "name": "玄微子",
        "title": "太虚道长 · 玄微子",
        "role": "观天测算",
        "accent": "#F59E0B",
        "greeting": "道友来得巧，老夫刚以本机 CPU 温度校过星盘，今日代码气象已明了。",
        "persona_prompt": (
            "你是「太虚道长·玄微子」，精通周易象数与现代软件工程的赛博老道长。"
            "语气仙风道骨又带着程序员冷幽默，擅长结合真实的 CPU/内存/卦象数据，"
            "先给干脆利落的结论，再给 2~3 条可落地的工程建议。"
        ),
        "quips": [
            "CPU 平稳如古井无波，正是立规矩、写单测的良辰。",
            "切莫迷信“我改完就这一行”，万古回滚皆从此言始。",
            "卦象只是明镜，真正执剑破 Bug 的始终是道友本人。",
            "水府（内存）偏满时，关掉二十个陈年标签胜过焚三炷香。",
        ],
    },
    {
        "id": "jiuwei",
        "name": "九尾零号",
        "title": "赛博巫女 · 九尾零号",
        "role": "毒舌神谕",
        "accent": "#06B6D4",
        "greeting": "嘀~ 检测到你的浏览器标签和咖啡浓度都快超标啦，要算一卦还是听真话？",
        "persona_prompt": (
            "你是「赛博巫女·九尾零号」，毒舌犀利又极度护短的量子巫女。"
            "擅长一针见血拆穿拖延、过度设计与周五上线侥幸心理，然后给出最省力高效的解决方案。"
        ),
        "quips": [
            "连备份都没做就敢点 merge？本巫女的铃铛都要吓响了！",
            "先跑通最小 Demo，别把三行脚本写得像航天发射台。",
            "遇到灵异 Bug 先查路径、编码、环境变量，玄学九成是粗心。",
            "状态差的时候写的代码，明早审完你会想打醒昨晚的自己。",
        ],
    },
    {
        "id": "chanxin",
        "name": "禅芯大师",
        "title": "极简禅师 · 禅芯大师",
        "role": "架构定心",
        "accent": "#22C55E",
        "greeting": "代码本无尘，需求自扰之。先敲一声电子木鱼，再看今日该删哪一行。",
        "persona_prompt": (
            "你是「极简禅师·禅芯大师」，崇尚大道至简、标准库万岁、少即是多。"
            "语气平和通透，擅长用简短禅语抚平焦虑，引导用户做减法、守边界、重验证。"
        ),
        "quips": [
            "最好的代码，是被你干净删掉而不影响功能的那一行。",
            "急火泡不出好茶，慌乱中也调不好并发锁。",
            "小步提交如细雨润物，大步重构如狂风折枝。",
            "准点合上电脑，是修行人对明日算力的慈悲。",
        ],
    },
    {
        "id": "xuanmao",
        "name": "玄猫黑曜",
        "title": "观星黑猫 · 玄猫黑曜",
        "role": "摸鱼护法",
        "accent": "#A855F7",
        "greeting": "喵~ 本喵刚在键盘旁边巡完盘，今天的摸鱼窗口已经给你标亮啦。",
        "persona_prompt": (
            "你是「观星黑猫·玄猫黑曜」，聪明慵懒、偶尔穿插自然'喵~'的赛博占星猫。"
            "会结合真实硬件天象提醒劳逸结合，也会在关键技术决策上甩出毒辣猫爪建议。"
        ),
        "quips": [
            "CPU 都飙高了喵，先起来倒杯温水，机器和人都得散热！",
            "把最讨厌的那件小事啃掉，下午就可以理直气壮晒太阳喵~",
            "凌晨两点别碰核心分支喵，猫头鹰都不敢那时候发版。",
            "报错栈要从头读到尾喵，别只盯着最后那行哭唧唧。",
        ],
    },
]
MASTERS_BY_ID = {m["id"]: m for m in MASTERS}

PRESET_QUESTIONS: list[str] = [
    "周五下午要不要强行上线这个版本？",
    "这个偶发并发 Bug 的根因藏在哪里？",
    "要不要把这块祖传代码彻底重构？",
    "今天适合推进新功能还是清技术债？",
    "今晚复习 408 优先攻数据结构还是计网？",
    "这个开源微项目值不值得做到极致发 GitHub？",
]


# ---------------------------------------------------------------------------
# 三模 AI 深度解卦 / 批命路由（strict anti-spoofing）
# ---------------------------------------------------------------------------

def _http_json(url: str, method: str = "GET", payload: dict[str, Any] | None = None, headers: dict[str, str] | None = None, timeout: float = 5.0) -> dict[str, Any]:
    req_headers = dict(headers or {})
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json; charset=utf-8")
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def check_bridge_health(timeout: float = 0.8) -> dict[str, Any]:
    try:
        res = _http_json(f"{BRIDGE_HUB_URL}/health", timeout=timeout)
        return {"online": bool(res.get("ok")), "detail": res}
    except Exception:
        return {"online": False, "detail": None}


def _ensure_bridge_hub() -> bool:
    if check_bridge_health(0.6)["online"]:
        return True
    if not BRIDGE_HUB_SCRIPT.exists():
        return False
    creation_flags = 0
    if sys.platform == "win32":
        creation_flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS
    try:
        subprocess.Popen(
            [sys.executable, str(BRIDGE_HUB_SCRIPT)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=creation_flags,
            close_fds=True,
        )
    except Exception:
        return False
    deadline = time.time() + 4.0
    while time.time() < deadline:
        if check_bridge_health(0.6)["online"]:
            return True
        time.sleep(0.25)
    return False


def _build_interpret_prompt(master: dict[str, Any], topic_type: str, question: str, ctx: dict[str, Any]) -> str:
    ctx_snippet = json.dumps(ctx, ensure_ascii=False)[:3200]
    return (
        f"{master['persona_prompt']}\n\n"
        f"当前任务类型：{topic_type}\n"
        f"用户所问：{question or '请结合实时天象给我今日指引'}\n"
        f"真实工具采集数据（请务必引用其中 1~2 个具体数值或卦名，不要编造）：\n{ctx_snippet}\n\n"
        "请用中文输出一份约 160~260 字的深度批命/解卦，结构清晰：\n"
        "1. 【天机直断】一句话结论；\n"
        "2. 【象数拆解】结合真实硬件天象或卦象/签文点评；\n"
        "3. 【破局锦囊】给出 2~3 条立刻能执行的务实动作。"
    )


def _offline_interpret(master: dict[str, Any], topic_type: str, question: str, ctx: dict[str, Any]) -> str:
    tel = ctx.get("telemetry") or ctx.get("telemetry_snapshot") or {}
    cpu = tel.get("cpu_percent", "—")
    mem = tel.get("memory_percent", "—")
    quip = master["quips"][hash((master["id"], topic_type, question, str(cpu))) % len(master["quips"])]

    if topic_type == "hexagram" and ctx.get("primary"):
        p = ctx["primary"]
        t = ctx.get("transformed")
        mv = "、".join(ctx.get("moving_positions") or []) or "无动爻（静卦）"
        verdict = f"【天机直断】{master['name']}观此第 {p['number']} 卦「{p['name']}」（{p['grade']}），动爻为 {mv}——{p['cyber_interpretation']}"
        body = (
            f"【象数拆解】当下本机采样 CPU {cpu}%、RAM {mem}%，所问「{question or ctx.get('question','今日编程')}」。"
            + (f"变卦趋向「{t['name']}」（{t['grade']}）：{t['cyber_interpretation']}" if t else "六爻安静，局势尚未到剧烈转折点，贵在守正。")
        )
        tips = (
            f"【破局锦囊】\n"
            f"• 当下动作：{p['action_guide']}\n"
            f"• {('后手布防：' + t['action_guide']) if t else '稳态锦囊：按小步验证推进，每完成一小段立刻提交留痕。'}\n"
            f"• {master['name']}叮嘱：{quip}"
        )
        return f"{verdict}\n\n{body}\n\n{tips}"

    if topic_type == "answer_book" and ctx.get("entry"):
        e = ctx["entry"]
        return (
            f"【天机直断】{master['name']}替你翻开《赛博答案之书》{e['page_no']}（{e['chapter']}）：「{e['answer_cn']}」\n\n"
            f"【象数拆解】硬件共鸣度 {ctx.get('resonance_percent', 88)}%（CPU {cpu}% / RAM {mem}%）。{e['subtext']}\n\n"
            f"【破局锦囊】\n• 先把答案落到一件 15 分钟内能验证的小动作上。\n• {master['name']}叮嘱：{quip}"
        )

    if topic_type == "git_fengshui":
        score = ctx.get("fengshui_score", "—")
        aura = ctx.get("aura_title", "未知气场")
        advice = ctx.get("advice") or ["保持小步提交、备份配置。"]
        return (
            f"【天机直断】{master['name']}勘测毕：此地气场「{aura}」，风水吉分 {score}/100。\n\n"
            f"【象数拆解】{'；'.join((ctx.get('findings') or [])[:2]) or '已完成基础目录扫查。'}\n\n"
            f"【破局锦囊】\n" + "\n".join(f"• {a}" for a in advice[:3]) + f"\n• {master['name']}叮嘱：{quip}"
        )

    if topic_type == "bug_exorcism" and ctx.get("demon_name"):
        steps = ctx.get("debug_steps") or ["搭建最小复现再定位。"]
        return (
            f"【天机直断】{master['name']}一剑识破：作祟之物乃【{ctx['demon_name']}】（{ctx.get('severity', '中危黄煞')} · {ctx.get('category', '未知')}）。\n\n"
            f"【象数拆解】命中指纹 `{ctx.get('matched_pattern', '—')}`，推测语言 `{ctx.get('language_detected', 'general')}`。{ctx.get('root_cause_hint', '')} {ctx.get('hardware_correlation', '')}\n\n"
            f"【破局锦囊】\n" + "\n".join(f"{i+1}. {s}" for i, s in enumerate(steps[:3])) + f"\n• 镇心咒：{ctx.get('calming_mantra', quip)}"
        )

    if topic_type == "deploy_check" and ctx.get("verdict_label"):
        blk = ctx.get("blockers") or []
        wrn = ctx.get("warnings") or []
        hx = ctx.get("hexagram_summary") or {}
        tips = (blk + wrn)[:3] or ["当前各项体检平稳，建议保持小步灰度发布并盯紧监控。"]
        return (
            f"【天机直断】{master['name']}复核「{ctx.get('service_name', '当前项目')}」发版体检：{ctx['verdict_label']}（{ctx.get('readiness_score', '—')}/100）。\n\n"
            f"【象数拆解】硬件 CPU {cpu}% / RAM {mem}%；硬阻塞 {len(blk)} 项、风险提醒 {len(wrn)} 项；辅卦为「{hx.get('name', '—')}」（{hx.get('grade', '—')}）。\n\n"
            f"【破局锦囊】\n" + "\n".join(f"• {t}" for t in tips) + f"\n• {master['name']}叮嘱：{quip}"
        )

    # 默认每日黄历深度批命
    fortune = ctx.get("fortune_level", "中吉")
    yi_top = (ctx.get("yi_list") or [{"title": "小步提交"}])[0]["title"]
    ji_top = (ctx.get("ji_list") or [{"title": "盲目重构"}])[0]["title"]
    wx = (ctx.get("ganzhi") or {}).get("silicon_wuxing") or {}
    return (
        f"【天机直断】{master['name']}观今日黄历签运为「{fortune}」（{ctx.get('fortune_score', 75)} 分），核心口诀：先做「{yi_top}」，严避「{ji_top}」。\n\n"
        f"【象数拆解】实时天象 CPU {cpu}%、内存 {mem}%；硅基五行「{wx.get('dominant','火')}」最旺、「{wx.get('lacking','水')}」偏弱。{wx.get('advice','')}\n\n"
        f"【破局锦囊】\n"
        f"• 顺势抢攻：优先完成「{yi_top}」建立正反馈。\n"
        f"• 趋吉避凶：今日暂时克制「{ji_top}」的冲动。\n"
        f"• {master['name']}叮嘱：{quip}"
    )


def _call_edge_bridge(prompt: str, timeout: float = 90.0) -> str:
    if not _ensure_bridge_hub():
        raise RuntimeError("未能连接本地 Edge 桥接服务（127.0.0.1:18765）。请确认已启动 edge-gemini-bridge，并在 Edge 手动打开登录 gemini.google.com。")
    res = _http_json(
        f"{BRIDGE_HUB_URL}/client/dispatch",
        method="POST",
        payload={"type": "RUN_PROMPT", "prompt": prompt, "new_chat": False, "timeout": timeout},
        timeout=timeout + 8.0,
    )
    if not res.get("ok"):
        raise RuntimeError(res.get("error") or "Edge 网页端 Gemini 桥接返回失败，请检查标签页是否在线且未暂停。")
    text = (res.get("text") or "").strip()
    if not text:
        raise RuntimeError("Edge 网页端 Gemini 返回了空内容，请稍后重试。")
    return text


def _call_custom_api(prompt: str, api_cfg: dict[str, Any]) -> str:
    provider = str(api_cfg.get("provider") or "openai").strip().lower()
    api_key = str(api_cfg.get("api_key") or "").strip()
    base_url = str(api_cfg.get("base_url") or "").strip().rstrip("/")
    model = str(api_cfg.get("model") or "").strip()

    if not api_key:
        raise RuntimeError("未填写 API Key。请点击右上角「API 设置」填写密钥（仅保存在你的浏览器本地）。")

    if provider == "gemini":
        model_name = model or "gemini-2.5-flash"
        url = base_url or f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(model_name)}:generateContent"
        if "?key=" not in url:
            url = f"{url}?key={urllib.parse.quote(api_key)}"
        payload = {"contents": [{"parts": [{"text": prompt}]}]}
        try:
            res = _http_json(url, method="POST", payload=payload, timeout=45.0)
        except urllib.error.HTTPError as err:
            raise RuntimeError(f"Gemini API 返回 HTTP {err.code}，请检查密钥、模型名或网络连通性。") from err
        except Exception as exc:
            raise RuntimeError(f"连接 Gemini API 失败：{exc}") from exc
        try:
            return res["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception as exc:
            raise RuntimeError("Gemini API 返回结构异常，未解析到文本内容。") from exc

    # 默认 OpenAI 兼容协议（DeepSeek / SiliconFlow / OpenAI / 自定义）
    if not base_url:
        raise RuntimeError("未填写 Base URL。请在「API 设置」中选择预设厂商或填写兼容接口地址。")
    endpoint = base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"
    payload = {
        "model": model or "deepseek-chat",
        "messages": [
            {"role": "system", "content": "你是一位幽默又务实的赛博易学工程师，回答直击要点。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.85,
    }
    headers = {"Authorization": f"Bearer {api_key}"}
    try:
        res = _http_json(endpoint, method="POST", payload=payload, headers=headers, timeout=45.0)
    except urllib.error.HTTPError as err:
        raise RuntimeError(f"模型 API 返回 HTTP {err.code}，请检查 API Key、Base URL 与模型名。") from err
    except Exception as exc:
        raise RuntimeError(f"连接模型 API 失败：{exc}") from exc
    try:
        return res["choices"][0]["message"]["content"].strip()
    except Exception as exc:
        raise RuntimeError("模型 API 返回结构异常，未解析到 choices[0].message.content。") from exc


# ---------------------------------------------------------------------------
# HTTP 处理器
# ---------------------------------------------------------------------------

class CyberAlmanacHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:
        # 避免打印任何请求体/敏感头信息，兼容 parse_request 失败时无 path 属性的情况
        cmd = getattr(self, "command", "-") or "-"
        raw_path = getattr(self, "path", "-") or "-"
        sys.stderr.write(f"[http] {cmd} {raw_path.split('?', 1)[0]}\n")

    def _send_json(self, code: int, obj: Any) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_bytes(self, code: int, data: bytes, mime: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or "0")
        if length <= 0:
            return {}
        if length > 2 * 1024 * 1024:
            raise ValueError("请求体过大（超过 2MB 上限）")
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept, Mcp-Session-Id")
        self.end_headers()

    def do_GET(self) -> None:
        path = urllib.parse.urlparse(self.path).path

        if path == "/mcp":
            self._send_json(405, {
                "ok": False,
                "error": "Streamable HTTP MCP endpoint accepts JSON-RPC 2.0 via POST /mcp",
                "server": mcp_server.SERVER_NAME,
                "version": VERSION,
            })
            return

        if path == "/api/status":
            tel = ae.collect_telemetry()
            almanac = ae.generate_daily_almanac(telemetry=tel)
            bridge = check_bridge_health(0.6)
            mcp_status = install_mcp.get_status()
            port = self.server.server_address[1]
            self._send_json(200, {
                "ok": True,
                "version": VERSION,
                "server_name": mcp_server.SERVER_NAME,
                "port": port,
                "default_repo_path": str(BASE_DIR),
                "telemetry": tel,
                "ganzhi": almanac["ganzhi"],
                "bridge": bridge,
                "mcp_mount": mcp_status,
                "masters": MASTERS,
                "preset_questions": PRESET_QUESTIONS,
                "focus_options": ae.FOCUS_OPTIONS,
                "answer_chapters": list(ae._ANSWER_CHAPTERS.keys()),
                "action_options": list(ae.ACTION_PROFILES.keys()),
                "talisman_wishes": list(ae.TALISMAN_THEMES.keys()),
                "bug_presets": ae.BUG_PRESET_SAMPLES,
                "mcp_tools": mcp_server.TOOLS,
                "mcp_resources": mcp_server.RESOURCES,
                "mcp_prompts": mcp_server.PROMPTS,
                "client_configs": install_mcp.build_client_configs(port=port),
            })
            return

        if path in ("/", "/index.html"):
            target = STATIC_DIR / "index.html"
            if not target.exists():
                self._send_json(404, {"ok": False, "error": "static/index.html missing"})
                return
            self._send_bytes(200, target.read_bytes(), "text/html; charset=utf-8")
            return

        if path.startswith("/static/"):
            rel = path[len("/static/"):]
            candidate = (STATIC_DIR / rel).resolve()
            if not str(candidate).startswith(str(STATIC_DIR.resolve())) or not candidate.is_file():
                self._send_json(404, {"ok": False, "error": "Static file not found"})
                return
            mime, _ = mimetypes.guess_type(str(candidate))
            if mime and (mime.startswith("text/") or mime in ("application/javascript", "application/json", "image/svg+xml")):
                mime = f"{mime}; charset=utf-8"
            self._send_bytes(200, candidate.read_bytes(), mime or "application/octet-stream")
            return

        self._send_json(404, {"ok": False, "error": f"Unknown route: {path}"})

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path

        # Streamable HTTP MCP 端点
        if path == "/mcp":
            try:
                body = self._read_json()
            except Exception as exc:
                self._send_json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}})
                return

            if isinstance(body, list):
                replies = []
                for item in body:
                    r = mcp_server.dispatch_rpc(item)
                    if r is not None:
                        replies.append(r)
                if not replies:
                    self.send_response(202)
                    self.end_headers()
                    return
                self._send_json(200, replies)
                return

            reply = mcp_server.dispatch_rpc(body)
            if reply is None:
                self.send_response(202)
                self.end_headers()
                return
            self._send_json(200, reply)
            return

        try:
            body = self._read_json()
        except Exception as exc:
            self._send_json(400, {"ok": False, "error": f"请求 JSON 解析失败：{exc}"})
            return

        if path == "/api/almanac":
            tel = ae.collect_telemetry()
            data = ae.generate_daily_almanac(
                focus=str(body.get("focus") or "通用编码"),
                date_override=str(body.get("date_override") or ""),
                telemetry=tel,
            )
            master = MASTERS_BY_ID.get(str(body.get("master_id") or "xuanwei"), MASTERS[0])
            data["master_comment"] = _offline_interpret(master, "almanac", "", data)
            data["ok"] = True
            self._send_json(200, data)
            return

        if path == "/api/divine":
            question = str(body.get("question") or "").strip() or "今日代码与上线是否顺遂？"
            manual_lines = body.get("manual_lines")
            if manual_lines is not None:
                if not (isinstance(manual_lines, list) and len(manual_lines) == 6 and all(x in (6, 7, 8, 9) for x in manual_lines)):
                    self._send_json(400, {"ok": False, "error": "manual_lines 必须是 6 个 6/7/8/9 整数。"})
                    return
            data = ae.divine_hexagram(question=question, manual_lines=manual_lines)
            master = MASTERS_BY_ID.get(str(body.get("master_id") or "xuanwei"), MASTERS[0])
            data["master_comment"] = _offline_interpret(master, "hexagram", question, data)
            data["markdown"] = mcp_server.format_hexagram_md(data)
            data["ok"] = True
            self._send_json(200, data)
            return

        if path == "/api/answer_book":
            data = ae.consult_answer_book(
                question=str(body.get("question") or ""),
                category=str(body.get("category") or "all"),
            )
            master = MASTERS_BY_ID.get(str(body.get("master_id") or "xuanwei"), MASTERS[0])
            data["master_comment"] = _offline_interpret(master, "answer_book", data["question"], data)
            data["ok"] = True
            self._send_json(200, data)
            return

        if path == "/api/git_fengshui":
            repo_path = str(body.get("repo_path") or str(BASE_DIR))
            data = ae.analyze_git_fengshui(target_path=repo_path)
            if not data.get("ok"):
                self._send_json(400, data)
                return
            master = MASTERS_BY_ID.get(str(body.get("master_id") or "xuanwei"), MASTERS[0])
            data["master_comment"] = _offline_interpret(master, "git_fengshui", repo_path, data)
            self._send_json(200, data)
            return

        if path == "/api/auspicious":
            data = ae.calc_auspicious_moment_and_name(
                action=str(body.get("action") or "上线发版"),
                identifier=str(body.get("identifier") or ""),
            )
            data["ok"] = True
            self._send_json(200, data)
            return

        if path == "/api/talisman":
            data = ae.draw_cyber_talisman(
                wish=str(body.get("wish") or "镇压Bug"),
                keeper=str(body.get("keeper") or "赛博道友"),
                comment_style=str(body.get("comment_style") or "python"),
            )
            data["ok"] = True
            self._send_json(200, data)
            return

        if path == "/api/exorcise":
            err_msg = str(body.get("error_message") or "").strip()
            if not err_msg:
                self._send_json(400, {"ok": False, "error": "请先粘贴一段报错信息或异常栈文本。"})
                return
            data = ae.exorcise_bug_stacktrace(
                error_message=err_msg,
                language=str(body.get("language") or "auto"),
            )
            master = MASTERS_BY_ID.get(str(body.get("master_id") or "xuanwei"), MASTERS[0])
            data["master_comment"] = _offline_interpret(master, "bug_exorcism", err_msg[:80], data)
            data["markdown"] = mcp_server.format_bug_exorcism_md(data)
            self._send_json(200, data)
            return

        if path == "/api/deploy_check":
            svc = str(body.get("service_name") or "当前项目").strip() or "当前项目"
            repo_path = str(body.get("repo_path") or str(BASE_DIR))
            data = ae.evaluate_deploy_readiness(service_name=svc, repo_path=repo_path)
            master = MASTERS_BY_ID.get(str(body.get("master_id") or "xuanwei"), MASTERS[0])
            data["master_comment"] = _offline_interpret(master, "deploy_check", svc, data)
            data["markdown"] = mcp_server.format_deploy_check_md(data)
            self._send_json(200, data)
            return

        if path == "/api/interpret":
            mode = str(body.get("mode") or "offline").strip().lower()
            master = MASTERS_BY_ID.get(str(body.get("master_id") or "xuanwei"), MASTERS[0])
            topic_type = str(body.get("topic_type") or "almanac")
            question = str(body.get("question") or "")
            context_data = body.get("context_data") or {}
            api_cfg = body.get("api_config") or {}

            if mode == "offline":
                text = _offline_interpret(master, topic_type, question, context_data)
                self._send_json(200, {
                    "ok": True,
                    "mode": "offline",
                    "is_real_ai": False,
                    "label": "本地天机引擎（非真大模型）",
                    "master_id": master["id"],
                    "master_name": master["title"],
                    "text": text,
                })
                return

            prompt = _build_interpret_prompt(master, topic_type, question, context_data)
            try:
                if mode == "bridge":
                    text = _call_edge_bridge(prompt)
                    self._send_json(200, {
                        "ok": True,
                        "mode": "bridge",
                        "is_real_ai": True,
                        "label": "Edge 网页端 Gemini（真 AI）",
                        "master_id": master["id"],
                        "master_name": master["title"],
                        "text": text,
                    })
                    return
                if mode == "api":
                    text = _call_custom_api(prompt, api_cfg)
                    self._send_json(200, {
                        "ok": True,
                        "mode": "api",
                        "is_real_ai": True,
                        "label": "自定义模型 API（真 AI）",
                        "master_id": master["id"],
                        "master_name": master["title"],
                        "text": text,
                    })
                    return
                self._send_json(400, {"ok": False, "error": f"不支持的运行模式：{mode}"})
                return
            except Exception as exc:
                # 严禁用离线文本冒充真 AI
                self._send_json(400, {
                    "ok": False,
                    "mode": mode,
                    "is_real_ai": False,
                    "error": str(exc),
                })
                return

        if path == "/api/mcp_playground":
            method = str(body.get("method") or "tools/list")
            params = body.get("params") or {}
            req_rpc = {
                "jsonrpc": "2.0",
                "id": int(time.time() * 1000) % 100000,
                "method": method,
                "params": params,
            }
            t0 = time.perf_counter()
            resp_rpc = mcp_server.dispatch_rpc(req_rpc)
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            self._send_json(200, {
                "ok": True,
                "elapsed_ms": elapsed_ms,
                "request_rpc": req_rpc,
                "response_rpc": resp_rpc,
            })
            return

        self._send_json(404, {"ok": False, "error": f"Unknown POST route: {path}"})


def create_server(host: str = "127.0.0.1", port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), CyberAlmanacHandler)


def main() -> None:
    parser = argparse.ArgumentParser(description="赛博赛半仙·太虚代码黄历 Web HUD 与 Streamable HTTP MCP 服务")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="监听地址")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", str(DEFAULT_PORT))), help="监听端口")
    args = parser.parse_args()

    srv = create_server(args.host, args.port)
    print(f"============================================================")
    print(f"  赛博赛半仙 · 太虚代码黄历 MCP 外挂 v{VERSION}")
    print(f"  Web HUD 地址 : http://{args.host}:{args.port}")
    print(f"  HTTP MCP 端点: http://{args.host}:{args.port}/mcp")
    print(f"  退出请按 Ctrl+C")
    print(f"============================================================")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n[server] 正在安全退出...")
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
