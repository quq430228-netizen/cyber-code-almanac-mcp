# -*- coding: utf-8 -*-
"""赛博赛半仙 · 代码黄历 MCP 外挂全链路自动化测试套件。"""

from __future__ import annotations

import datetime as _dt
import json
import subprocess
import sys
import tempfile
import threading
import unicodedata
import unittest
import urllib.error
import urllib.request
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

import almanac_engine as ae  # noqa: E402
import install_mcp  # noqa: E402
import mcp_server  # noqa: E402
import server  # noqa: E402


class TestAlmanacEngine(unittest.TestCase):
    def test_telemetry_psutil_and_stdlib_fallback(self) -> None:
        for force_stdlib in (False, True):
            t = ae.collect_telemetry(force_stdlib=force_stdlib)
            self.assertGreaterEqual(t["cpu_percent"], 0.0)
            self.assertLessEqual(t["cpu_percent"], 100.0)
            self.assertGreater(t["memory_total_gb"], 0.0)
            self.assertGreater(t["disk_total_gb"], 0.0)
            self.assertIn(t["telemetry_source"], ("psutil", "win32_ctypes", "posix_stdlib"))
            if force_stdlib:
                self.assertNotEqual(t["telemetry_source"], "psutil")
                self.assertEqual(t["top_processes"], [])
            else:
                self.assertIsInstance(t["top_processes"], list)
                for proc in t["top_processes"]:
                    self.assertEqual(set(proc.keys()), {"name", "memory_mb"})
            self.assertIn("title", t["sky_phenomenon"])

    def test_solar_term_and_bug_exorcism_and_deploy_check(self) -> None:
        st = ae.compute_solar_term(_dt.datetime(2026, 12, 27, 8, 0))
        self.assertEqual(st["current"], "冬至")
        self.assertEqual(st["next"], "小寒")
        self.assertGreater(st["days_until_next"], 0)

        for sample, expected_id in [
            ("torch.OutOfMemoryError: CUDA out of memory", "oom"),
            ("OSError: WinError 10048 EADDRINUSE", "port_busy"),
            ("UnicodeDecodeError: 'gbk' codec can't decode byte", "encoding"),
            ("Access blocked by CORS policy", "cors"),
            ("Something super weird happened", "unknown"),
        ]:
            res = ae.exorcise_bug_stacktrace(sample)
            self.assertTrue(res["ok"])
            self.assertEqual(res["demon_id"], expected_id)
            self.assertEqual(len(res["debug_steps"]), 3)

        dep = ae.evaluate_deploy_readiness("UnitTestSvc", str(PROJECT_DIR))
        self.assertTrue(dep["ok"])
        self.assertIn(dep["verdict_code"], ("GO", "CAUTION", "HOLD"))
        self.assertGreaterEqual(dep["readiness_score"], 5)
        self.assertLessEqual(dep["readiness_score"], 99)

    def test_jdn_ganzhi_anchor(self) -> None:
        # 2000-01-01 公历已知为儒略日 2451545，干支日柱戊午
        jdn = ae.gregorian_to_jdn(2000, 1, 1)
        self.assertEqual(jdn, 2451545)
        self.assertEqual(ae.index_to_ganzhi((jdn + 49) % 60), "戊午")

    def test_all_64_hexagrams_complete_and_unique(self) -> None:
        seen_numbers: set[int] = set()
        for mask in range(64):
            bits = [(mask >> i) & 1 for i in range(6)]
            hx = ae._lookup_hexagram(bits)
            self.assertIn("name", hx)
            self.assertTrue(hx["cyber_interpretation"])
            self.assertTrue(hx["action_guide"])
            seen_numbers.add(hx["number"])
        self.assertEqual(seen_numbers, set(range(1, 65)))

    def test_manual_hexagram_moving_lines(self) -> None:
        # 6 个老阳(9) -> 本卦乾为天(#1)，变卦坤为地(#2)
        res = ae.divine_hexagram("测纯阳变纯阴", manual_lines=[9, 9, 9, 9, 9, 9])
        self.assertEqual(res["primary"]["number"], 1)
        self.assertEqual(res["primary"]["name"], "乾为天")
        self.assertEqual(res["transformed"]["number"], 2)
        self.assertEqual(res["transformed"]["name"], "坤为地")
        self.assertEqual(res["moving_count"], 6)

    def test_answer_book_128_and_chapters(self) -> None:
        self.assertEqual(len(ae.ANSWER_BOOK_ENTRIES), 128)
        for ch in ae._ANSWER_CHAPTERS:
            draw = ae.consult_answer_book("测试", category=ch)
            self.assertEqual(draw["entry"]["chapter"], ch)
            self.assertGreaterEqual(draw["resonance_percent"], 62)

    def test_daily_almanac_determinism_and_hardware(self) -> None:
        tel = ae.collect_telemetry()
        a1 = ae.generate_daily_almanac(focus="惊险发版", date_override="2026-12-26", telemetry=tel)
        a2 = ae.generate_daily_almanac(focus="惊险发版", date_override="2026-12-26", telemetry=tel)
        self.assertEqual(a1["fortune_score"], a2["fortune_score"])
        self.assertEqual(a1["yi_list"], a2["yi_list"])
        self.assertGreaterEqual(len(a1["yi_list"]), 4)
        self.assertGreaterEqual(len(a1["ji_list"]), 4)

    def test_git_fengshui_git_and_non_git(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "hello.py").write_text("print('hi')\n", encoding="utf-8")
            non_git = ae.analyze_git_fengshui(str(p))
            self.assertTrue(non_git["ok"])
            self.assertFalse(non_git["is_git_repo"])
            self.assertEqual(non_git["dir_stats"]["files"], 1)

            subprocess.run(["git", "init"], cwd=str(p), check=True, capture_output=True)
            subprocess.run(["git", "config", "user.name", "test"], cwd=str(p), check=True)
            subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=str(p), check=True)
            subprocess.run(["git", "add", "hello.py"], cwd=str(p), check=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=str(p), check=True, capture_output=True)
            git_res = ae.analyze_git_fengshui(str(p))
            self.assertTrue(git_res["ok"])
            self.assertTrue(git_res["is_git_repo"])
            self.assertEqual(git_res["commit_stats"]["sampled"], 1)

    def test_auspicious_and_talisman(self) -> None:
        aus = ae.calc_auspicious_moment_and_name("上线发版", "tmpDataFinal2")
        self.assertEqual(len(aus["timeline"]), 12)
        self.assertIn("怨气", " ".join(aus["naming"]["issues"]))
        for style in ("python", "js", "block", "plain"):
            tal = ae.draw_cyber_talisman("镇压Bug", "测试道友", style)
            self.assertIn("太 虚 赛 博 灵 符", tal["ascii_comment"])
        for wish in ae.TALISMAN_THEMES:
            tal = ae.draw_cyber_talisman(wish, "赛博道友", "plain")
            lines = tal["raw_box"].splitlines()
            widths = [ae._visual_width(ln) for ln in lines]
            self.assertEqual(len(set(widths)), 1, f"{wish} box width mismatch: {widths}")
            ambiguous = [ch for ch in tal["raw_box"] if unicodedata.east_asian_width(ch) == "A"]
            self.assertEqual(ambiguous, [], f"{wish} contains ambiguous-width chars: {ambiguous}")


class TestMCPStdioSubprocess(unittest.TestCase):
    def _run_ndjson(self, messages: list[dict]) -> list[dict]:
        payload = "\n".join(json.dumps(m, ensure_ascii=False) for m in messages) + "\n"
        proc = subprocess.run(
            [sys.executable, str(PROJECT_DIR / "mcp_server.py")],
            input=payload.encode("utf-8"),
            capture_output=True,
            timeout=15,
            check=True,
        )
        lines = [ln.strip() for ln in proc.stdout.decode("utf-8").splitlines() if ln.strip()]
        return [json.loads(ln) for ln in lines]

    def test_stdio_ndjson_full_lifecycle(self) -> None:
        msgs = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "cyber_almanac_today", "arguments": {"focus": "通用编码"}}},
            {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "cyber_divine_hexagram", "arguments": {"question": "测试摇卦"}}},
            {"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "cyber_book_of_answers", "arguments": {"question": "测答案"}}},
            {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "cyber_git_fengshui", "arguments": {"repo_path": str(PROJECT_DIR)}}},
            {"jsonrpc": "2.0", "id": 8, "method": "tools/call", "params": {"name": "cyber_auspicious_moment", "arguments": {"action": "上线发版", "identifier": "order_id"}}},
            {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": "cyber_talisman_draw", "arguments": {"wish": "408上岸"}}},
            {"jsonrpc": "2.0", "id": 91, "method": "tools/call", "params": {"name": "cyber_bug_exorcism", "arguments": {"error_message": "KeyError: 'id'"}}},
            {"jsonrpc": "2.0", "id": 92, "method": "tools/call", "params": {"name": "cyber_deploy_check", "arguments": {"service_name": "TestSvc", "repo_path": str(PROJECT_DIR)}}},
            {"jsonrpc": "2.0", "id": 10, "method": "resources/list"},
            {"jsonrpc": "2.0", "id": 11, "method": "resources/read", "params": {"uri": "almanac://telemetry/live"}},
            {"jsonrpc": "2.0", "id": 111, "method": "resources/read", "params": {"uri": "almanac://system/diagnostics"}},
            {"jsonrpc": "2.0", "id": 12, "method": "prompts/list"},
            {"jsonrpc": "2.0", "id": 13, "method": "prompts/get", "params": {"name": "pre-deploy-ritual", "arguments": {"service_name": "DemoSvc"}}},
            {"jsonrpc": "2.0", "id": 131, "method": "prompts/get", "params": {"name": "bug-stacktrace-exorcism", "arguments": {"error_message": "NullPointerException"}}},
            {"jsonrpc": "2.0", "id": 14, "method": "tools/call", "params": {"name": "nonexistent_tool", "arguments": {}}},
            {"jsonrpc": "2.0", "id": 15, "method": "unknown/method"},
        ]
        replies = self._run_ndjson(msgs)
        by_id = {r["id"]: r for r in replies}
        self.assertEqual(len(replies), 19)  # 通知不应有回包
        self.assertEqual(by_id[1]["result"]["serverInfo"]["name"], "cyber-code-almanac")
        self.assertEqual(len(by_id[3]["result"]["tools"]), 8)
        for tool_def in by_id[3]["result"]["tools"]:
            self.assertIn("annotations", tool_def)
            self.assertTrue(tool_def["annotations"]["readOnlyHint"])
        for tid in [4, 5, 6, 7, 8, 9, 91, 92]:
            self.assertFalse(by_id[tid]["result"]["isError"])
        self.assertEqual(len(by_id[10]["result"]["resources"]), 4)
        self.assertIn("cpu_percent", by_id[11]["result"]["contents"][0]["text"])
        self.assertIn("bug_demon_rules", by_id[111]["result"]["contents"][0]["text"])
        self.assertEqual(len(by_id[12]["result"]["prompts"]), 4)
        self.assertIn("DemoSvc", by_id[13]["result"]["messages"][0]["content"]["text"])
        self.assertIn("NullPointerException", by_id[131]["result"]["messages"][0]["content"]["text"])
        self.assertTrue(by_id[14]["result"]["isError"])
        self.assertEqual(by_id[15]["error"]["code"], -32601)

    def test_stdio_content_length_framing(self) -> None:
        req_obj = {"jsonrpc": "2.0", "id": 42, "method": "tools/list"}
        body = json.dumps(req_obj).encode("utf-8")
        framed = f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body
        proc = subprocess.run(
            [sys.executable, str(PROJECT_DIR / "mcp_server.py")],
            input=framed,
            capture_output=True,
            timeout=15,
            check=True,
        )
        out = proc.stdout
        self.assertTrue(out.lower().startswith(b"content-length:"))
        _, raw_json = out.split(b"\r\n\r\n", 1)
        data = json.loads(raw_json.decode("utf-8"))
        self.assertEqual(data["id"], 42)
        self.assertEqual(len(data["result"]["tools"]), 8)


class TestHTTPServerAndInstallSwitch(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.srv = server.create_server("127.0.0.1", 0)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.srv.shutdown()
        cls.srv.server_close()

    def _req(self, method: str, path: str, payload: dict | None = None) -> tuple[int, dict | str]:
        url = f"http://127.0.0.1:{self.port}{path}"
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, json.loads(raw) if raw.startswith(("{", "[")) else raw
        except urllib.error.HTTPError as err:
            raw = err.read().decode("utf-8")
            return err.code, json.loads(raw) if raw.startswith(("{", "[")) else raw

    def test_web_hud_and_rest_routes(self) -> None:
        code, html = self._req("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn("赛博赛半仙", html)

        code, st = self._req("GET", "/api/status")
        self.assertEqual(code, 200)
        self.assertTrue(st["ok"])
        self.assertEqual(st["version"], "3.0.0")
        self.assertEqual(server.VERSION, "3.0.0")
        self.assertEqual(mcp_server.SERVER_VERSION, "3.0.0")
        self.assertEqual(len(st["mcp_tools"]), 8)
        self.assertGreaterEqual(len(st["bug_presets"]), 5)

        # 验证 almanac://hexagrams/index 资源返回完整 64 卦
        code, hex_res = self._req("POST", "/mcp", {
            "jsonrpc": "2.0",
            "id": 100,
            "method": "resources/read",
            "params": {"uri": "almanac://hexagrams/index"},
        })
        self.assertEqual(code, 200)
        hex_list = json.loads(hex_res["result"]["contents"][0]["text"])
        self.assertEqual(sorted(x["number"] for x in hex_list), list(range(1, 65)))

        # 验证答案之书离线深度解签
        code, ans_interp = self._req("POST", "/api/interpret", {
            "mode": "offline",
            "master_id": "xuanwei",
            "topic_type": "answer_book",
            "question": "要不要重构？",
            "context_data": ae.consult_answer_book("要不要重构？"),
        })
        self.assertEqual(code, 200)
        self.assertTrue(ans_interp["ok"])
        self.assertFalse(ans_interp["is_real_ai"])

        for route, body in [
            ("/api/almanac", {"focus": "通用编码"}),
            ("/api/divine", {"question": "今天发版稳不稳？"}),
            ("/api/answer_book", {"question": "喝水吗？", "category": "all"}),
            ("/api/git_fengshui", {"repo_path": str(PROJECT_DIR)}),
            ("/api/auspicious", {"action": "上线发版", "identifier": "good_service"}),
            ("/api/talisman", {"wish": "发版平安", "keeper": "道友", "comment_style": "python"}),
            ("/api/exorcise", {"error_message": "TypeError: Cannot read properties of undefined"}),
            ("/api/deploy_check", {"service_name": "WebHUD", "repo_path": str(PROJECT_DIR)}),
            ("/api/mcp_playground", {"method": "tools/list", "params": {}}),
        ]:
            code, res = self._req("POST", route, body)
            self.assertEqual(code, 200, f"{route} failed: {res}")
            self.assertTrue(res["ok"])

        # Streamable HTTP MCP endpoint
        code, mcp_res = self._req("POST", "/mcp", {"jsonrpc": "2.0", "id": 99, "method": "tools/list"})
        self.assertEqual(code, 200)
        self.assertEqual(len(mcp_res["result"]["tools"]), 8)

        # 反造假校验：api 模式不填 Key 必须返回 HTTP 400 且 is_real_ai=False
        code, err = self._req("POST", "/api/interpret", {
            "mode": "api",
            "master_id": "xuanwei",
            "topic_type": "almanac",
            "context_data": {},
            "api_config": {"provider": "openai", "base_url": "https://api.deepseek.com/v1", "api_key": ""},
        })
        self.assertEqual(code, 400)
        self.assertFalse(err["ok"])
        self.assertFalse(err["is_real_ai"])
        self.assertIn("API Key", err["error"])

    def test_install_switch_roundtrip_on_temp_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "mcp_config.json"
            original = {"mcpServers": {"keep-me": {"command": "echo", "args": ["ok"]}}}
            cfg_path.write_text(json.dumps(original, ensure_ascii=False, indent=2), encoding="utf-8")

            r_in = install_mcp.install(cfg_path)
            self.assertTrue(r_in["ok"])
            self.assertTrue(r_in["installed"])
            self.assertIn("keep-me", r_in["preserved_servers"])
            self.assertTrue(Path(r_in["backup_path"]).exists())

            st = install_mcp.get_status(cfg_path)
            self.assertTrue(st["installed"])

            r_out = install_mcp.uninstall(cfg_path)
            self.assertTrue(r_out["ok"])
            self.assertFalse(r_out["installed"])
            self.assertIn("keep-me", r_out["preserved_servers"])
            # 清理测试期间生成的备份文件避免 clutter
            for bak_key in (r_in["backup_path"], r_out["backup_path"]):
                bp = Path(bak_key)
                if bp.exists():
                    bp.unlink()


if __name__ == "__main__":
    unittest.main()
