# -*- coding: utf-8 -*-
"""
赛博赛半仙 · MCP 总开关与配置生成器 (install_mcp.py)
- 遵循「改前先备份、留运行记录、一开全开/一关全关」原则。
- 自动在项目 logs/mcp_switch.log 记录每次开关操作，在 backups/ 生成带时间戳的备份。
- 绝不修改或破坏 mcp_config.json 中已有的其他 MCP 服务。
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import shutil
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
MCP_ENTRY_KEY = "cyber-code-almanac"
MCP_SCRIPT_PATH = SCRIPT_DIR / "mcp_server.py"
DEFAULT_CONFIG_PATH = Path.home() / ".gemini" / "config" / "mcp_config.json"
BACKUP_DIR = SCRIPT_DIR / "backups"
LOG_DIR = SCRIPT_DIR / "logs"
LOG_FILE = LOG_DIR / "mcp_switch.log"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def _write_log(action: str, config_path: Path, ok: bool, detail: str) -> None:
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        ts = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{ts}] action={action} ok={ok} config={config_path} detail={detail}\n"
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line)
    except Exception:
        pass


def _load_config(config_path: Path) -> dict[str, Any]:
    if not config_path.exists():
        return {"mcpServers": {}}
    raw = config_path.read_text(encoding="utf-8").strip()
    if not raw:
        return {"mcpServers": {}}
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("mcp_config.json 根节点不是 JSON 对象")
    if "mcpServers" not in data or not isinstance(data["mcpServers"], dict):
        data["mcpServers"] = {}
    return data


def _backup_config(config_path: Path) -> Path | None:
    if not config_path.exists():
        return None
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    bak_path = BACKUP_DIR / f"mcp_config.{ts}.bak.json"
    shutil.copy2(config_path, bak_path)
    return bak_path


def get_status(config_path: Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    try:
        cfg = _load_config(config_path)
        servers = cfg.get("mcpServers", {})
        installed = MCP_ENTRY_KEY in servers
        entry = servers.get(MCP_ENTRY_KEY)
        return {
            "ok": True,
            "installed": installed,
            "config_path": str(config_path),
            "entry_key": MCP_ENTRY_KEY,
            "entry": entry,
            "other_servers": [k for k in servers.keys() if k != MCP_ENTRY_KEY],
            "server_script": str(MCP_SCRIPT_PATH),
            "python_exe": sys.executable,
        }
    except Exception as exc:
        return {
            "ok": False,
            "installed": False,
            "config_path": str(config_path),
            "error": str(exc),
        }


def build_client_configs(port: int = 8792) -> dict[str, str]:
    py_exe = sys.executable.replace("\\", "/")
    script = str(MCP_SCRIPT_PATH).replace("\\", "/")
    stdio_obj = {
        "mcpServers": {
            MCP_ENTRY_KEY: {
                "command": py_exe,
                "args": [script],
            }
        }
    }
    http_obj = {
        "mcpServers": {
            f"{MCP_ENTRY_KEY}-http": {
                "url": f"http://127.0.0.1:{port}/mcp",
            }
        }
    }
    return {
        "antigravity": json.dumps(stdio_obj, ensure_ascii=False, indent=2),
        "claude_desktop": json.dumps(stdio_obj, ensure_ascii=False, indent=2),
        "cursor": json.dumps(stdio_obj, ensure_ascii=False, indent=2),
        "streamable_http": json.dumps(http_obj, ensure_ascii=False, indent=2),
    }


def install(config_path: Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    try:
        cfg = _load_config(config_path)
        bak = _backup_config(config_path)
        cfg.setdefault("mcpServers", {})[MCP_ENTRY_KEY] = {
            "command": sys.executable,
            "args": [str(MCP_SCRIPT_PATH)],
        }
        config_path.parent.mkdir(parents=True, exist_ok=True)
        config_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        bak_str = str(bak) if bak else "(首次创建，无旧文件)"
        _write_log("install", config_path, True, f"backup={bak_str}")
        return {
            "ok": True,
            "action": "install",
            "installed": True,
            "config_path": str(config_path),
            "backup_path": bak_str,
            "preserved_servers": [k for k in cfg["mcpServers"].keys() if k != MCP_ENTRY_KEY],
        }
    except Exception as exc:
        _write_log("install", config_path, False, str(exc))
        return {"ok": False, "action": "install", "error": str(exc)}


def uninstall(config_path: Path = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    try:
        cfg = _load_config(config_path)
        if MCP_ENTRY_KEY not in cfg.get("mcpServers", {}):
            _write_log("uninstall", config_path, True, "already absent")
            return {
                "ok": True,
                "action": "uninstall",
                "installed": False,
                "config_path": str(config_path),
                "backup_path": "(未安装，无需备份)",
                "preserved_servers": list(cfg.get("mcpServers", {}).keys()),
            }
        bak = _backup_config(config_path)
        del cfg["mcpServers"][MCP_ENTRY_KEY]
        config_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        bak_str = str(bak) if bak else "(无旧文件)"
        _write_log("uninstall", config_path, True, f"backup={bak_str}")
        return {
            "ok": True,
            "action": "uninstall",
            "installed": False,
            "config_path": str(config_path),
            "backup_path": bak_str,
            "preserved_servers": list(cfg["mcpServers"].keys()),
        }
    except Exception as exc:
        _write_log("uninstall", config_path, False, str(exc))
        return {"ok": False, "action": "uninstall", "error": str(exc)}


def main() -> None:
    parser = argparse.ArgumentParser(description="赛博赛半仙 MCP 外挂安全总开关")
    parser.add_argument("--config", type=str, default=str(DEFAULT_CONFIG_PATH), help="自定义 mcp_config.json 路径")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--status", action="store_true", help="查看当前挂载状态")
    group.add_argument("--install", action="store_true", help="备份并开启/挂载 MCP 外挂")
    group.add_argument("--uninstall", action="store_true", help="备份并关闭/卸载 MCP 外挂")
    group.add_argument("--toggle", action="store_true", help="自动切换开关状态")
    group.add_argument("--print-configs", action="store_true", help="打印主流客户端接入配置")
    args = parser.parse_args()

    cfg_path = Path(args.config).expanduser()

    if args.print_configs:
        print(json.dumps(build_client_configs(), ensure_ascii=False, indent=2))
        raise SystemExit(0)
    if args.install:
        res = install(cfg_path)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        raise SystemExit(0 if res.get("ok") else 1)
    if args.uninstall:
        res = uninstall(cfg_path)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        raise SystemExit(0 if res.get("ok") else 1)
    if args.toggle:
        st = get_status(cfg_path)
        if not st.get("ok"):
            print(json.dumps(st, ensure_ascii=False, indent=2))
            raise SystemExit(1)
        res = uninstall(cfg_path) if st["installed"] else install(cfg_path)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        raise SystemExit(0 if res.get("ok") else 1)

    st = get_status(cfg_path)
    print(json.dumps(st, ensure_ascii=False, indent=2))
    raise SystemExit(0 if st.get("ok") else 1)


if __name__ == "__main__":
    main()
