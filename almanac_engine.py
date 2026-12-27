# -*- coding: utf-8 -*-
"""
赛博赛半仙 · 代码黄历核心天机引擎 (almanac_engine.py)
零强制第三方依赖：支持可选 psutil，缺省自动回退至纯标准库 Win32 ctypes / POSIX /proc 真实采集。
包含：
1. 真实硬件天象采集（CPU、内存、磁盘、运行时间、进程数、天象判词）
2. 儒略日干支历法（年柱、月柱、日柱、时柱、十二时辰）与硅基五行（金木水火土）
3. 每日程序员代码黄历（45+ 条宜忌库 + 硬件动态修正）
4. 完整周易六十四卦金钱课摇卦引擎（初爻至上爻、本卦、动爻、变卦、赛博卦辞）
5. 128 签赛博答案之书（5 大章节）
6. 真实 Git 仓库风水与目录灵气堪舆
7. 十二时辰择吉 + 变量/项目名赛博五格测吉
8. 6 大主题镇宅电子灵符（ASCII 注释符 + SVG 渲染元数据）
"""

from __future__ import annotations

import ctypes
import datetime as _dt
import hashlib
import math
import os
import platform
import random
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from ctypes import wintypes
from pathlib import Path
from typing import Any

# 可选增强库 psutil；若不存在则自动使用纯标准库真实系统接口
try:
    import psutil  # type: ignore
except ImportError:
    psutil = None

HEAVENLY_STEMS = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
EARTHLY_BRANCHES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
STEM_WUXING = {
    "甲": "木", "乙": "木", "丙": "火", "丁": "火", "戊": "土",
    "己": "土", "庚": "金", "辛": "金", "壬": "水", "癸": "水",
}
BRANCH_WUXING = {
    "子": "水", "丑": "土", "寅": "木", "卯": "木", "辰": "土", "巳": "火",
    "午": "火", "未": "土", "申": "金", "酉": "金", "戌": "土", "亥": "水",
}
SHICHEN_NAMES = [
    ("子时", "夜半", "23:00-01:00"),
    ("丑时", "鸡鸣", "01:00-03:00"),
    ("寅时", "平旦", "03:00-05:00"),
    ("卯时", "日出", "05:00-07:00"),
    ("辰时", "食时", "07:00-09:00"),
    ("巳时", "隅中", "09:00-11:00"),
    ("午时", "日平", "11:00-13:00"),
    ("未时", "日昳", "13:00-15:00"),
    ("申时", "晡时", "15:00-17:00"),
    ("酉时", "日入", "17:00-19:00"),
    ("戌时", "黄昏", "19:00-21:00"),
    ("亥时", "人定", "21:00-23:00"),
]
WEEKDAY_CN = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]

# ---------------------------------------------------------------------------
# 1. 真实硬件天象采集 (psutil 可选 + 纯标准库回退)
# ---------------------------------------------------------------------------

class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


class _FILETIME(ctypes.Structure):
    _fields_ = [
        ("dwLowDateTime", wintypes.DWORD),
        ("dwHighDateTime", wintypes.DWORD),
    ]


def _filetime_to_int(ft: _FILETIME) -> int:
    return (ft.dwHighDateTime << 32) | ft.dwLowDateTime


def _win32_cpu_percent(sample_sec: float = 0.08) -> float:
    kernel32 = ctypes.windll.kernel32
    idle1, kern1, user1 = _FILETIME(), _FILETIME(), _FILETIME()
    if not kernel32.GetSystemTimes(ctypes.byref(idle1), ctypes.byref(kern1), ctypes.byref(user1)):
        return 0.0
    time.sleep(sample_sec)
    idle2, kern2, user2 = _FILETIME(), _FILETIME(), _FILETIME()
    if not kernel32.GetSystemTimes(ctypes.byref(idle2), ctypes.byref(kern2), ctypes.byref(user2)):
        return 0.0
    d_idle = _filetime_to_int(idle2) - _filetime_to_int(idle1)
    d_kern = _filetime_to_int(kern2) - _filetime_to_int(kern1)
    d_user = _filetime_to_int(user2) - _filetime_to_int(user1)
    total = d_kern + d_user
    if total <= 0:
        return 0.0
    busy = max(0, total - d_idle)
    return round(min(100.0, max(0.0, (busy / total) * 100.0)), 1)


def _win32_memory() -> tuple[float, float, float]:
    stat = _MEMORYSTATUSEX()
    stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
        return 0.0, 0.0, 0.0
    total_gb = stat.ullTotalPhys / (1024 ** 3)
    used_gb = (stat.ullTotalPhys - stat.ullAvailPhys) / (1024 ** 3)
    pct = float(stat.dwMemoryLoad)
    if total_gb > 0:
        pct = (used_gb / total_gb) * 100.0
    return round(pct, 1), round(used_gb, 2), round(total_gb, 2)


def _win32_process_count() -> int:
    try:
        arr_size = 2048
        while arr_size <= 16384:
            pids = (wintypes.DWORD * arr_size)()
            cb_needed = wintypes.DWORD(0)
            func = getattr(ctypes.windll.kernel32, "K32EnumProcesses", None)
            if func is None:
                func = ctypes.windll.psapi.EnumProcesses
            ok = func(ctypes.byref(pids), ctypes.sizeof(pids), ctypes.byref(cb_needed))
            if not ok:
                return 0
            count = cb_needed.value // ctypes.sizeof(wintypes.DWORD)
            if count < arr_size:
                return int(count)
            arr_size *= 2
        return arr_size
    except Exception:
        return 0


def _posix_cpu_percent(sample_sec: float = 0.08) -> float:
    stat_path = Path("/proc/stat")
    if stat_path.exists():
        def read_times() -> tuple[int, int]:
            line = stat_path.read_text(encoding="utf-8", errors="ignore").splitlines()[0]
            nums = [int(x) for x in line.split()[1:9]]
            idle = nums[3] + (nums[4] if len(nums) > 4 else 0)
            return idle, sum(nums)
        i1, t1 = read_times()
        time.sleep(sample_sec)
        i2, t2 = read_times()
        dt = t2 - t1
        if dt > 0:
            return round(min(100.0, max(0.0, ((dt - (i2 - i1)) / dt) * 100.0)), 1)
    if hasattr(os, "getloadavg"):
        cores = os.cpu_count() or 1
        load1 = os.getloadavg()[0]
        return round(min(100.0, max(0.0, (load1 / cores) * 100.0)), 1)
    return 0.0


def _posix_memory() -> tuple[float, float, float]:
    meminfo = Path("/proc/meminfo")
    if meminfo.exists():
        data: dict[str, int] = {}
        for line in meminfo.read_text(encoding="utf-8", errors="ignore").splitlines():
            parts = line.split()
            if len(parts) >= 2:
                key = parts[0].rstrip(":")
                if parts[1].isdigit():
                    data[key] = int(parts[1])
        total_kb = data.get("MemTotal", 0)
        avail_kb = data.get("MemAvailable", data.get("MemFree", 0))
        if total_kb > 0:
            used_kb = max(0, total_kb - avail_kb)
            return (
                round((used_kb / total_kb) * 100.0, 1),
                round(used_kb / (1024 ** 2), 2),
                round(total_kb / (1024 ** 2), 2),
            )
    return 0.0, 0.0, 0.0


def _posix_uptime_hours() -> float:
    up = Path("/proc/uptime")
    if up.exists():
        try:
            sec = float(up.read_text(encoding="utf-8").split()[0])
            return round(sec / 3600.0, 2)
        except Exception:
            pass
    return 0.0


def _posix_process_count() -> int:
    proc = Path("/proc")
    if proc.exists():
        try:
            return sum(1 for entry in proc.iterdir() if entry.name.isdigit())
        except Exception:
            pass
    return 0


def _derive_sky_phenomenon(cpu: float, mem: float, uptime_h: float, hour: int) -> dict[str, str]:
    tags: list[str] = []
    if cpu >= 80:
        tags.append("赤焰焚核（CPU 极高）")
        primary = "赤焰焚核 · 算力燥热"
        summary = "核心温度飙升，万千线程争抢算力，谨防风扇起飞与强行全量编译。"
        level = "火旺"
    elif cpu >= 55:
        tags.append("烈阳照芯（CPU 中高）")
        primary = "烈阳照芯 · 炉火正盛"
        summary = "算力运转偏热，适宜聚焦单线程攻坚，忌同时开启多重重型任务。"
        level = "偏燥"
    elif cpu >= 20:
        tags.append("微风拂硅（CPU 温润）")
        primary = "微风拂硅 · 机魂舒展"
        summary = "CPU 呼吸匀畅，正是编码、审查与联调的黄金窗口。"
        level = "清朗"
    else:
        tags.append("霜寒静音（CPU 空灵）")
        primary = "紫微算力平稳 · 硅海清朗"
        summary = "硬件近乎入定，无甚杂念煞气，无论冥想构架还是大扫除皆宜。"
        level = "安泰"

    if mem >= 85:
        tags.append("内存潮汐涨满")
        summary += " 内存水位已逼近红线，快关掉吃内存的陈年标签页！"
    elif mem >= 68:
        tags.append("堆栈半盈")
        summary += " 内存略显拥挤，动大模型或容器前宜先清场。"
    else:
        tags.append("水府清澄")

    if uptime_h >= 72:
        tags.append("机魂久战")
        summary += f" 主机已连续护法 {uptime_h:.1f} 小时，建议抽空重启清灵气。"

    if hour >= 23 or hour < 5:
        tags.append("子夜阴气凝重")
        summary += " 此时夜深肝火易攻心，写下的灵巧代码明早可能连自己都不认识。"
    elif 5 <= hour < 9:
        tags.append("晨曦紫气东来")
    elif 13 <= hour < 15:
        tags.append("午后倦魔潜行")

    return {
        "title": primary,
        "summary": summary,
        "mood_level": level,
        "tags": tags,
    }


_TOP_PROCS_CACHE: tuple[float, list[dict[str, Any]]] = (0.0, [])


def _collect_top_processes(limit: int = 3) -> list[dict[str, Any]]:
    """安全采集内存占用前 N 进程（带 5s 缓存，仅进程名与 RSS MB，绝不读取 cmdline 或环境变量）。"""
    global _TOP_PROCS_CACHE
    if psutil is None:
        return []
    now_m = time.monotonic()
    if now_m - _TOP_PROCS_CACHE[0] < 5.0 and _TOP_PROCS_CACHE[1]:
        return _TOP_PROCS_CACHE[1][:limit]
    rows: list[dict[str, Any]] = []
    try:
        for proc in psutil.process_iter(["name", "memory_info"]):
            try:
                info = proc.info
                mi = info.get("memory_info")
                if not mi:
                    continue
                name = str(info.get("name") or "unknown").strip()[:28]
                rss_mb = round(mi.rss / (1024 ** 2), 1)
                if rss_mb > 0:
                    rows.append({"name": name, "memory_mb": rss_mb})
            except Exception:
                continue
    except Exception:
        return []
    rows.sort(key=lambda x: x["memory_mb"], reverse=True)
    top = rows[:max(3, limit)]
    _TOP_PROCS_CACHE = (now_m, top)
    return top[:limit]


def collect_telemetry(force_stdlib: bool = False) -> dict[str, Any]:
    """采集本机真实硬件与时间天象；绝不造假，明确标注 telemetry_source。"""
    now = _dt.datetime.now().astimezone()
    cpu_count = os.cpu_count() or 1
    disk_root = Path.cwd().anchor or str(Path.cwd())
    disk = shutil.disk_usage(disk_root)
    disk_total_gb = round(disk.total / (1024 ** 3), 2)
    disk_free_gb = round(disk.free / (1024 ** 3), 2)
    disk_pct = round(((disk.total - disk.free) / disk.total) * 100.0, 1) if disk.total else 0.0

    source = "posix_stdlib"
    cpu_pct = 0.0
    mem_pct = 0.0
    mem_used_gb = 0.0
    mem_total_gb = 0.0
    uptime_h = 0.0
    proc_count = 0
    top_processes: list[dict[str, Any]] = []

    if psutil is not None and not force_stdlib:
        source = "psutil"
        cpu_pct = round(float(psutil.cpu_percent(interval=0.08)), 1)
        vm = psutil.virtual_memory()
        mem_pct = round(float(vm.percent), 1)
        mem_used_gb = round((vm.total - vm.available) / (1024 ** 3), 2)
        mem_total_gb = round(vm.total / (1024 ** 3), 2)
        uptime_h = round(max(0.0, time.time() - psutil.boot_time()) / 3600.0, 2)
        try:
            proc_count = len(psutil.pids())
        except Exception:
            proc_count = 0
        top_processes = _collect_top_processes(3)
    elif sys.platform == "win32":
        source = "win32_ctypes"
        cpu_pct = _win32_cpu_percent(0.08)
        mem_pct, mem_used_gb, mem_total_gb = _win32_memory()
        uptime_ms = ctypes.windll.kernel32.GetTickCount64()
        uptime_h = round(uptime_ms / (1000.0 * 3600.0), 2)
        proc_count = _win32_process_count()
    else:
        source = "posix_stdlib"
        cpu_pct = _posix_cpu_percent(0.08)
        mem_pct, mem_used_gb, mem_total_gb = _posix_memory()
        uptime_h = _posix_uptime_hours()
        proc_count = _posix_process_count()

    boot_dt = now - _dt.timedelta(hours=uptime_h) if uptime_h > 0 else now
    tz_label = now.tzname() or "LOCAL"
    sky = _derive_sky_phenomenon(cpu_pct, mem_pct, uptime_h, now.hour)

    return {
        "timestamp": int(now.timestamp()),
        "iso_time": now.strftime("%Y-%m-%d %H:%M:%S"),
        "date_str": now.strftime("%Y-%m-%d"),
        "time_str": now.strftime("%H:%M:%S"),
        "hour": now.hour,
        "weekday_cn": WEEKDAY_CN[now.weekday()],
        "timezone": tz_label,
        "cpu_percent": cpu_pct,
        "cpu_count": cpu_count,
        "memory_percent": mem_pct,
        "memory_used_gb": mem_used_gb,
        "memory_total_gb": mem_total_gb,
        "disk_percent": disk_pct,
        "disk_free_gb": disk_free_gb,
        "disk_total_gb": disk_total_gb,
        "disk_root": disk_root,
        "uptime_hours": uptime_h,
        "boot_time_str": boot_dt.strftime("%Y-%m-%d %H:%M"),
        "process_count": proc_count,
        "top_processes": top_processes,
        "python_version": platform.python_version(),
        "os_summary": f"{platform.system()} {platform.release()}",
        "telemetry_source": source,
        "sky_phenomenon": sky,
    }


# ---------------------------------------------------------------------------
# 2. 干支历法（儒略日精确日柱）、二十四节气与硅基五行
# ---------------------------------------------------------------------------

SOLAR_TERMS_APPROX: list[tuple[int, int, str]] = [
    (1, 5, "小寒"), (1, 20, "大寒"), (2, 4, "立春"), (2, 19, "雨水"),
    (3, 5, "惊蛰"), (3, 20, "春分"), (4, 4, "清明"), (4, 20, "谷雨"),
    (5, 5, "立夏"), (5, 21, "小满"), (6, 5, "芒种"), (6, 21, "夏至"),
    (7, 7, "小暑"), (7, 22, "大暑"), (8, 7, "立秋"), (8, 23, "处暑"),
    (9, 7, "白露"), (9, 23, "秋分"), (10, 8, "寒露"), (10, 23, "霜降"),
    (11, 7, "立冬"), (11, 22, "小雪"), (12, 7, "大雪"), (12, 21, "冬至"),
]


def compute_solar_term(dt: _dt.datetime) -> dict[str, Any]:
    """根据公历日期计算当前所处二十四节气、已过天数及下一节气倒计时。"""
    today = _dt.date(dt.year, dt.month, dt.day)
    candidates: list[tuple[_dt.date, str]] = []
    for yr in (dt.year - 1, dt.year, dt.year + 1):
        for m, d, name in SOLAR_TERMS_APPROX:
            candidates.append((_dt.date(yr, m, d), name))
    candidates.sort(key=lambda item: item[0])

    cur_date, cur_name = candidates[0]
    next_date, next_name = candidates[1]
    for idx in range(len(candidates) - 1):
        if candidates[idx][0] <= today < candidates[idx + 1][0]:
            cur_date, cur_name = candidates[idx]
            next_date, next_name = candidates[idx + 1]
            break

    days_since = (today - cur_date).days
    days_until = (next_date - today).days
    return {
        "current": cur_name,
        "days_since": days_since,
        "next": next_name,
        "days_until_next": days_until,
        "summary": f"{cur_name}第 {days_since + 1} 天 · {days_until} 天后{next_name}",
    }


def gregorian_to_jdn(year: int, month: int, day: int) -> int:
    """公历转儒略日（JDN）。2000-01-01 -> 2451545。"""
    a = (14 - month) // 12
    y = year + 4800 - a
    m = month + 12 * a - 3
    return day + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045


def index_to_ganzhi(idx: int) -> str:
    idx %= 60
    return HEAVENLY_STEMS[idx % 10] + EARTHLY_BRANCHES[idx % 12]


def compute_ganzhi_and_wuxing(dt: _dt.datetime, telemetry: dict[str, Any]) -> dict[str, Any]:
    """计算年柱、月柱、日柱、时柱与硅基五行实时平衡。"""
    # 立春约在公历 2 月 4 日作为干支年分界
    gz_year = dt.year if (dt.month, dt.day) >= (2, 4) else dt.year - 1
    year_idx = (gz_year - 4) % 60
    year_stem_idx = year_idx % 10
    year_gz = index_to_ganzhi(year_idx)

    # 简化节气月序（寅月=1 起于约 2/4）
    month_anchors = [
        (1, 6, 12), (2, 4, 1), (3, 6, 2), (4, 5, 3), (5, 6, 4), (6, 6, 5),
        (7, 7, 6), (8, 8, 7), (9, 8, 8), (10, 8, 9), (11, 7, 10), (12, 7, 11),
    ]
    solar_month = 11  # default 丑/子
    for m, d, sm in month_anchors:
        if (dt.month, dt.day) >= (m, d):
            solar_month = sm
    if (dt.month, dt.day) < (1, 6):
        solar_month = 11  # 子月（大雪后）
    # 五虎遁年起月：甲己丙作首(2)，乙庚戊为头(4)，丙辛寻庚起(6)，丁壬壬位流(8)，戊癸甲寅求(0)
    month_stem_start = ((year_stem_idx % 5) * 2 + 2) % 10
    month_stem_idx = (month_stem_start + (solar_month - 1)) % 10
    month_branch_idx = (solar_month + 1) % 12  # 1->寅(2)
    month_gz = HEAVENLY_STEMS[month_stem_idx] + EARTHLY_BRANCHES[month_branch_idx]

    # 日柱：2000-01-01 为 JDN 2451545，当日戊午日（idx 54）；(2451545 + 49) % 60 = 54
    jdn = gregorian_to_jdn(dt.year, dt.month, dt.day)
    day_idx = (jdn + 49) % 60
    day_stem_idx = day_idx % 10
    day_gz = index_to_ganzhi(day_idx)

    # 时辰（23:00 起算子时）
    shichen_idx = ((dt.hour + 1) // 2) % 12
    shichen_name, shichen_alias, shichen_range = SHICHEN_NAMES[shichen_idx]
    # 五鼠遁日起时：甲己还加甲(0)，乙庚丙作初(2)，丙辛从戊起(4)，丁壬庚子居(6)，戊癸何方发(8)
    hour_stem_start = (day_stem_idx % 5) * 2
    hour_stem_idx = (hour_stem_start + shichen_idx) % 10
    hour_gz = HEAVENLY_STEMS[hour_stem_idx] + EARTHLY_BRANCHES[shichen_idx]

    # 干支五行基础分
    base = {"金": 42.0, "木": 42.0, "水": 42.0, "火": 42.0, "土": 42.0}
    for gz in (year_gz, month_gz, day_gz, hour_gz):
        base[STEM_WUXING[gz[0]]] += 7.0
        base[BRANCH_WUXING[gz[1]]] += 5.0

    # 叠加真实硬件天象权重
    cpu = float(telemetry.get("cpu_percent", 20.0))
    mem = float(telemetry.get("memory_percent", 50.0))
    disk = float(telemetry.get("disk_percent", 50.0))
    cores = int(telemetry.get("cpu_count", 8))
    procs = int(telemetry.get("process_count", 120))

    scores = {
        "金": int(round(max(12, min(99, base["金"] + min(26, cores * 1.4) + (100 - cpu) * 0.12 - 12)))),
        "木": int(round(max(12, min(99, base["木"] + min(30, procs * 0.08) - 8)))),
        "水": int(round(max(12, min(99, base["水"] + (100 - mem) * 0.42 - 10)))),
        "火": int(round(max(12, min(99, base["火"] + cpu * 0.56 + (10 if (dt.hour >= 22 or dt.hour < 4) else 0) - 8)))),
        "土": int(round(max(12, min(99, base["土"] + (100 - disk) * 0.36 - 8)))),
    }
    ordered = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    dominant = ordered[0][0]
    lacking = ordered[-1][0]

    wuxing_tips = {
        "金": "金弱则逻辑易散，宜开启严格类型检查、运行 Linter 或给接口立契约。",
        "木": "木弱则灵感滞涩，宜起草最小原型、拆解任务树或读一篇好源码。",
        "水": "水弱则内存燥塞，宜清理后台标签页、释放缓存并多喝一杯温水。",
        "火": "火弱则行动力欠奉，宜设 25 分钟番茄钟，先啃最硬的一块逻辑。",
        "土": "土弱则根基不稳，宜立刻 git commit、备份关键配置与补齐测试。",
    }

    solar_term = compute_solar_term(dt)
    return {
        "year_gz": year_gz,
        "month_gz": month_gz,
        "day_gz": day_gz,
        "hour_gz": hour_gz,
        "full_bazi": f"{year_gz}年 {month_gz}月 {day_gz}日 {hour_gz}时",
        "shichen_name": shichen_name,
        "shichen_alias": shichen_alias,
        "shichen_range": shichen_range,
        "shichen_index": shichen_idx,
        "jdn": jdn,
        "solar_term": solar_term,
        "silicon_wuxing": {
            "scores": scores,
            "labels": {
                "金": "寄存器/律令",
                "木": "语法树/进程",
                "水": "数据流/内存",
                "火": "算力核/负载",
                "土": "磁盘阵/稳态",
            },
            "dominant": dominant,
            "lacking": lacking,
            "advice": wuxing_tips[lacking],
        },
    }


# ---------------------------------------------------------------------------
# 3. 每日程序员代码黄历（46 条宜忌词库）
# ---------------------------------------------------------------------------

ALMANAC_ACTIVITIES: list[dict[str, Any]] = [
    {"title": "重构祖传代码", "good": "逻辑理顺如丝，接盘侠对你感恩戴德", "bad": "改完一处崩十处，牵出前朝悬案", "tags": ["重构"]},
    {"title": "提交大型 PR", "good": "Reviewer 心情愉悦，一键 LGTM 通过", "bad": "收获 47 条灵魂拷问与 Nit 评论", "tags": ["协作", "发版"]},
    {"title": "周五下午发版", "good": "奇门遁甲护体，丝滑上线零报警", "bad": "告警短信连夜奏响交响乐", "tags": ["发版"]},
    {"title": "写单元测试", "good": "当场逮住两个潜伏半年的边界 Bug", "bad": "mock 写到怀疑人生，越测越心虚", "tags": ["测试", "通用编码"]},
    {"title": "清理 TODO 注释", "good": "积压旧债一笔勾销，代码库气色红润", "bad": "顺藤摸瓜发现该 TODO 已成核心业务", "tags": ["重构"]},
    {"title": "升级底层依赖", "good": "性能白嫖 +20%，安全漏洞全清零", "bad": "触发依赖地狱，锁文件炸出三百行冲突", "tags": ["发版"]},
    {"title": "排查偶发并发 Bug", "good": "灵感如雷劈开迷雾，精准锁定竞态条件", "bad": "加了一行 print 就好了，删掉又炸", "tags": ["调Bug"]},
    {"title": "画架构草图", "good": "抽象层次一目了然，团队瞬间对齐", "bad": "陷入过度设计，小脚本画成航天图纸", "tags": ["重构", "通用编码"]},
    {"title": "备份关键数据库", "good": "未雨绸缪有备无患，心神安宁如山", "bad": "备份脚本竟往生产盘里狂写镜像", "tags": ["发版", "通用编码"]},
    {"title": "手搓正则表达式", "good": "一行正则神来之笔，匹配精准零回溯", "bad": "写出灾难性回溯，CPU 瞬间起飞", "tags": ["调Bug"]},
    {"title": "删掉无用旧分支", "good": "git branch 清爽如新，仓库风云舒展", "bad": "误删别人还没合并的保命分支", "tags": ["重构"]},
    {"title": "调教 AI 提示词", "good": "一次直出工业级代码，省下两小时", "bad": "反复拉扯十轮，越改越像缝合怪", "tags": ["通用编码"]},
    {"title": "摸鱼喝杯热茶", "good": "散热回蓝双重加成，回来一眼看穿 Bug", "bad": "刚端起杯子就被紧急拉会救火", "tags": ["通用编码", "调Bug"]},
    {"title": "开需求评审会", "good": "边界清晰、砍掉伪需求，提前收工", "bad": "被顺手塞进三个“很简单的小改动”", "tags": ["协作"]},
    {"title": "补全函数文档", "good": "未来三个月的你流下感动的泪水", "bad": "注释写完，业务规则又变了一版", "tags": ["通用编码"]},
    {"title": "清理浏览器标签", "good": "内存瞬间释放 4GB，电脑喘过气来", "bad": "手滑关掉唯一没收藏的关键报错贴", "tags": ["调Bug"]},
    {"title": "开启严格类型检查", "good": "把线上空指针提前扼杀在摇篮之中", "bad": "红波浪线铺满全屏，道心瞬间崩溃", "tags": ["重构"]},
    {"title": "查官方文档原文", "good": "秒找真相，绕开过时二手博客大坑", "bad": "文档年久失修，参数示例全是旧版", "tags": ["调Bug", "通用编码"]},
    {"title": "整理桌面与目录", "good": "视觉熵减，专注力 +30%", "bad": "移动了某个被脚本硬编码引用的文件", "tags": ["通用编码"]},
    {"title": "小步频繁 Commit", "good": "随时可回滚，安全感直接拉满", "bad": "提交信息全是 fix / update / 111", "tags": ["通用编码", "发版"]},
    {"title": "优化慢 SQL 查询", "good": "加对索引，接口耗时从 3s 跌到 18ms", "bad": "全表扫描锁死连接池，运维提刀而来", "tags": ["发版", "调Bug"]},
    {"title": "尝试新开源工具", "good": "打开新世界大门，效率直接翻倍", "bad": "折腾环境三小时，正事一行没写", "tags": ["通用编码"]},
    {"title": "闭眼冥想十分钟", "good": "重铸专注结界，思路清晰通透", "bad": "一闭眼直接睡到傍晚六点半", "tags": ["通用编码", "考研408"]},
    {"title": "刷 408 核心真题", "good": "数据结构与 OS 融会贯通，手感爆棚", "bad": "死磕偏题怪题耗尽今日精神槽", "tags": ["考研408"]},
    {"title": "默写计网协议栈", "good": "TCP 拥塞控制刻进 DNA，稳如磐石", "bad": "越背越迷糊，把 ARP 和 DNS 混为一谈", "tags": ["考研408"]},
    {"title": "梳理错题复盘本", "good": "堵住知识漏勺，考场避坑率 +40%", "bad": "只抄题目不悟原理，感动了自己", "tags": ["考研408"]},
    {"title": "复现论文核心算法", "good": "公式秒变可跑代码，信心暴涨", "bad": "显存 OOM 连续报警，心态爆炸", "tags": ["考研408", "调Bug"]},
    {"title": "提前提交今日下班", "good": "神清气爽，保留满格明日战力", "bad": "刚出大门就收到线上回滚电话", "tags": ["发版"]},
    {"title": "做性能基准测试", "good": "用数据说话，精准砍掉真瓶颈", "bad": "跑在 Debug 模式下得出离谱结论", "tags": ["调Bug", "重构"]},
    {"title": "统一代码格式化", "good": "全员风格一致，赏心悦目如印刷品", "bad": "引发 git blame 污染与 tabs/spaces 圣战", "tags": ["重构"]},
    {"title": "写自动化小脚本", "good": "把 2 小时重复劳动压缩成 3 秒回车", "bad": "花 5 小时自动化一件以后只做一次的事", "tags": ["通用编码"]},
    {"title": "审视异常处理分支", "good": "彻底告别吞异常与静默失败", "bad": "为了图省事又多写了个 except: pass", "tags": ["调Bug", "发版"]},
    {"title": "清理死代码与废配置", "good": "包体积瘦身一圈，启动速度肉眼变快", "bad": "误删了靠反射动态加载的秘密模块", "tags": ["重构"]},
    {"title": "和橡皮鸭讲逻辑", "good": "讲到第三句自己就顿悟了致命漏洞", "bad": "讲到半夜连橡皮鸭都想报警", "tags": ["调Bug"]},
    {"title": "核对环境变量配置", "good": "开发/测试/生产三端严丝合缝", "bad": "把测试密钥混进了生产配置", "tags": ["发版"]},
    {"title": "温习计组流水线", "good": "数据冒险与转发机制豁然开朗", "bad": "算补码溢出算到怀疑算术公理", "tags": ["考研408"]},
    {"title": "搭建最小复现 Demo", "good": "三分钟剥离干扰，问题原形毕露", "bad": "直接在庞大业务主流程里盲猜瞎改", "tags": ["调Bug"]},
    {"title": "精读 1 篇优秀源码", "good": "偷师大师级设计模式，内功精进", "bad": "跳进底层汇编迷宫再没爬出来", "tags": ["通用编码", "考研408"]},
    {"title": "给关键日志补上下文", "good": "下次报错一眼看清入参、耗时与根因", "bad": "把用户敏感令牌一不小心打进日志", "tags": ["调Bug", "发版"]},
    {"title": "设定灰度和回滚开关", "good": "进退自如，风控拉满真老手", "bad": "硬上无开关大改，只能祈祷不翻车", "tags": ["发版"]},
    {"title": "清理临时下载缓存", "good": "固态硬盘空间骤增，土行生旺", "bad": "误清空了还没备份的工程草稿", "tags": ["通用编码"]},
    {"title": "复核边界空值输入", "good": "空数组、超长串、None 统统稳稳接住", "bad": "只测了理想 Happy Path 就敢提测", "tags": ["测试", "发版"]},
    {"title": "做一次阶段性 git tag", "good": "里程碑清晰留痕，随时可时空穿梭", "bad": "版本号乱跳，v2_final_real2 满天飞", "tags": ["发版"]},
    {"title": "站起来伸展肩颈", "good": "打通任督二脉，颈椎寿命 +1 天", "bad": "久坐僵硬到起立时骨头奏出咔哒曲", "tags": ["通用编码", "考研408"]},
]

LUCKY_STACKS = [
    "Python 标准库", "Rust 类型系统", "SQLite 索引", "Git Rebase",
    "Docker 多阶段构建", "VS Code / 快捷键流", "纯 CSS Grid", "SQL 窗口函数",
    "单元测试断言", "命令行管道", "Markdown 双链", "SVG 矢量图标",
]
LUCKY_SHORTCUTS = [
    "Ctrl + Shift + P", "Ctrl + Z（及时止损）", "git diff --stat",
    "F12 跳转定义", "Ctrl + K Ctrl + 0", "git stash pop",
    "Ctrl + Shift + F", "Alt + Shift + F", "Ctrl + Enter",
]
LUCKY_DRINKS = [
    "温热乌龙茶", "冰美式（去糖少冰）", "枸杞菊花护肝茶",
    "手冲燕麦拿铁", "大杯白开水（清源）", "柠檬苏打水", "热可可（深夜限定）",
]
SEAT_DIRECTIONS = [
    "正东（紫气润码）", "东南（灵感巽风）", "正北（静水镇热）",
    "西南（稳土护盘）", "西北（乾金律令）", "正南（阳火破迷）",
]
GUARDIAN_SPIRITS = [
    "GC 清道夫", "零警告真君", "缓存命中仙官", "事务回滚护法",
    "类型守卫使者", "静态分析星君", "热重启大仙", "注释功德官",
]
DAILY_VERSES = [
    "紫微照键盘，千行无红线。欲问今日事，小步稳提交。",
    "CPU 含清气，堆栈无浮尘。若有疑难症，饮水再凝神。",
    "八卦通总线，五行调内存。莫信周五稳，备份最为真。",
    "玄机藏日志，天道在单测。删繁留至简，准点赴黄昏。",
    "心定 Bug 散，神明算法清。逢山先拆解，遇水切勿惊。",
]

FOCUS_OPTIONS = ["通用编码", "惊险发版", "祖传重构", "玄学调Bug", "考研408"]
_FOCUS_TAG_MAP = {
    "通用编码": "通用编码",
    "惊险发版": "发版",
    "祖传重构": "重构",
    "玄学调Bug": "调Bug",
    "考研408": "考研408",
}


def generate_daily_almanac(
    focus: str = "通用编码",
    date_override: str = "",
    telemetry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """结合真实儒略日干支与当前本机硬件天象，生成今日代码黄历。"""
    if telemetry is None:
        telemetry = collect_telemetry()

    if date_override and re.match(r"^\d{4}-\d{2}-\d{2}$", date_override.strip()):
        y, m, d = map(int, date_override.strip().split("-"))
        now = _dt.datetime(y, m, d, telemetry["hour"], 0, 0).astimezone()
    else:
        now = _dt.datetime.now().astimezone()

    gz = compute_ganzhi_and_wuxing(now, telemetry)
    focus_clean = focus.strip() if focus and focus.strip() in _FOCUS_TAG_MAP else "通用编码"
    focus_tag = _FOCUS_TAG_MAP[focus_clean]

    # 以日期 + 日干支 + 聚焦方向作为确定性主种子
    seed_str = f"{now.strftime('%Y-%m-%d')}|{gz['day_gz']}|{focus_clean}"
    rng = random.Random(int(hashlib.sha256(seed_str.encode("utf-8")).hexdigest()[:12], 16))

    # 基于真实硬件和干支计算综合运势分
    cpu = float(telemetry["cpu_percent"])
    mem = float(telemetry["memory_percent"])
    disk = float(telemetry["disk_percent"])
    uptime_h = float(telemetry["uptime_hours"])

    score = 72 + rng.randint(-12, 16)
    if cpu >= 75:
        score -= 11
    elif cpu < 25:
        score += 6
    if mem >= 82:
        score -= 9
    elif mem < 55:
        score += 5
    if disk >= 90:
        score -= 8
    if uptime_h >= 96:
        score -= 5
    if now.weekday() == 4 and now.hour >= 15:  # 周五下午发版魔咒
        score -= 7
    if now.hour >= 23 or now.hour < 5:
        score -= 6
    score = max(18, min(98, score))

    if score >= 88:
        fortune_level, fortune_badge = "大吉 · 诸码皆顺", "大吉"
    elif score >= 76:
        fortune_level, fortune_badge = "中吉 · 稳扎稳打", "中吉"
    elif score >= 62:
        fortune_level, fortune_badge = "小吉 · 宜守不宜猛", "小吉"
    elif score >= 48:
        fortune_level, fortune_badge = "平 · 谨防暗坑", "平"
    else:
        fortune_level, fortune_badge = "凶 · 封板护体", "凶"

    # 优先挑选契合 focus 的词条
    tagged = [a for a in ALMANAC_ACTIVITIES if focus_tag in a["tags"]]
    others = [a for a in ALMANAC_ACTIVITIES if focus_tag not in a["tags"]]
    rng.shuffle(tagged)
    rng.shuffle(others)
    pool = tagged + others

    yi_raw = pool[:4]
    ji_raw = pool[4:8]

    yi_list = [{"title": a["title"], "reason": a["good"], "source": "历法"} for a in yi_raw]
    ji_list = [{"title": a["title"], "reason": a["bad"], "source": "历法"} for a in ji_raw]

    # 真实硬件天象动态加签
    if cpu >= 70:
        ji_list.insert(0, {
            "title": "强行全量重编译/跑重模型",
            "reason": f"实时 CPU 已达 {cpu:.1f}%，赤焰焚核，硬上易卡顿过热",
            "source": "天象",
        })
        yi_list.insert(0, {
            "title": "排查高占用进程与散热",
            "reason": f"实时 CPU {cpu:.1f}%，先降火再运笔，效率更高",
            "source": "天象",
        })
    if mem >= 80:
        ji_list.insert(0, {
            "title": "再开 20 个浏览器标签页",
            "reason": f"实时内存已占 {mem:.1f}%，水府满溢，谨防 OOM 闪退",
            "source": "天象",
        })
    if now.weekday() == 4 and now.hour >= 15:
        ji_list.insert(0, {
            "title": "无灰度周五直接上线",
            "reason": "值逢周五申酉时，历史血泪证明周末值班概率倍增",
            "source": "时令",
        })
    if now.hour >= 23 or now.hour < 5:
        ji_list.insert(0, {
            "title": "子夜冲动重写核心模块",
            "reason": f"当下 {gz['shichen_name']}({now.strftime('%H:%M')}) 阴气较重，宜早歇息",
            "source": "时令",
        })

    yi_list = yi_list[:5]
    ji_list = ji_list[:5]

    auspicious_ports = [3000, 5173, 8080, 8088, 8792, 8848, 9000, 9527]
    return {
        "date": now.strftime("%Y-%m-%d"),
        "weekday_cn": WEEKDAY_CN[now.weekday()],
        "focus": focus_clean,
        "ganzhi": gz,
        "fortune_score": score,
        "fortune_badge": fortune_badge,
        "fortune_level": fortune_level,
        "yi_list": yi_list,
        "ji_list": ji_list,
        "lucky_stack": rng.choice(LUCKY_STACKS),
        "lucky_shortcut": rng.choice(LUCKY_SHORTCUTS),
        "lucky_drink": rng.choice(LUCKY_DRINKS),
        "seat_direction": rng.choice(SEAT_DIRECTIONS),
        "bug_direction": rng.choice([d for d in SEAT_DIRECTIONS]),
        "auspicious_port": rng.choice(auspicious_ports),
        "guardian_spirit": rng.choice(GUARDIAN_SPIRITS),
        "daily_verse": rng.choice(DAILY_VERSES),
        "telemetry": telemetry,
    }


# ---------------------------------------------------------------------------
# 4. 完整周易六十四卦引擎（自底向上：初爻 index 0 -> 上爻 index 5）
# ---------------------------------------------------------------------------

# 八卦编码：(bottom, middle, top)，1=阳，0=阴
TRIGRAMS: dict[tuple[int, int, int], dict[str, str]] = {
    (1, 1, 1): {"name": "乾", "nature": "天", "symbol": "☰", "wuxing": "金"},
    (1, 1, 0): {"name": "兑", "nature": "泽", "symbol": "☱", "wuxing": "金"},
    (1, 0, 1): {"name": "离", "nature": "火", "symbol": "☲", "wuxing": "火"},
    (1, 0, 0): {"name": "震", "nature": "雷", "symbol": "☳", "wuxing": "木"},
    (0, 1, 1): {"name": "巽", "nature": "风", "symbol": "☴", "wuxing": "木"},
    (0, 1, 0): {"name": "坎", "nature": "水", "symbol": "☵", "wuxing": "水"},
    (0, 0, 1): {"name": "艮", "nature": "山", "symbol": "☶", "wuxing": "土"},
    (0, 0, 0): {"name": "坤", "nature": "地", "symbol": "☷", "wuxing": "土"},
}

# 完整 64 卦：(lower_name, upper_name) -> (文王卦序, 卦名, 吉凶, 传统卦辞要义, 赛博代码判词, 工程行动建议)
HEXAGRAMS_64: dict[tuple[str, str], tuple[int, str, str, str, str, str]] = {
    ("乾", "乾"): (1, "乾为天", "上上卦", "元亨利贞，刚健中正", "架构阳气沛然，主流程势如破竹，但须防亢龙有悔——切忌过度抽象。", "趁势推进核心里程碑；同时设好熔断与回滚上限。"),
    ("坤", "坤"): (2, "坤为地", "上吉卦", "厚德载物，先迷后得主", "宜做基础设施、文档与兼容性托底，顺势承接而非强行另起炉灶。", "稳住数据层与测试网，跟随成熟标准演进。"),
    ("震", "坎"): (3, "水雷屯", "中平卦", "万事起头难，利建侯", "新项目冷启动遇阻，报错连连属正常阵痛，切勿半途弃坑。", "先搭最小可跑 Demo，拆解依赖逐一击破。"),
    ("坎", "艮"): (4, "山水蒙", "中平卦", "启蒙求教，再三渎不告", "文档模糊或根因未明，盲猜只会越改越乱。", "补齐复现日志，回归一手官方文档或换视角提问。"),
    ("乾", "坎"): (5, "水天需", "中吉卦", "有孚光亨，待时而动", "依赖未齐、CI 排队或时机未到，静候比硬上线更智慧。", "先完善测试与预案，待前置信号变绿再推。"),
    ("坎", "乾"): (6, "天水讼", "下凶警醒卦", "终凶，利见大人", "警惕代码评审僵局、接口扯皮或技术选型宗教战争。", "以基准数据和最小原型定分止争，勿打口水仗。"),
    ("坎", "坤"): (7, "地水师", "中吉卦", "容民畜众，师出以律", "多人协作大工程或攻坚战，纪律与规范决定成败。", "明确分支策略、回滚预案与值班负责人。"),
    ("坤", "坎"): (8, "水地比", "上吉卦", "比辅亲睦，后夫凶", "协作氛围极佳，适合结对编程、合并分支与对接外包。", "尽早对齐接口契约，拖延沟通会失先机。"),
    ("乾", "巽"): (9, "风天小畜", "中平卦", "密云不雨，自我西郊", "积累已近临界但尚未成势，适合小步优化而非大发版。", "先发灰度或补文档，继续积攒测试用例。"),
    ("兑", "乾"): (10, "天泽履", "中吉卦", "履虎尾，不咥人，亨", "虽如履薄冰（涉及核心/高危改动），但小心行事可全身而退。", "全程双人复核，先在预发布环境完整演练。"),
    ("乾", "坤"): (11, "地天泰", "上上卦", "天地交而万物通", "前后端配合默契，配置顺畅，需求与实现高度契合。", "抓紧黄金窗口推进关键交付，顺手偿还小债。"),
    ("坤", "乾"): (12, "天地否", "下凶警醒卦", "否之匪人，不利君子贞", "上下游接口不通、需求与现实割裂，硬推必翻车。", "果断冻结大改动，先疏通阻塞点与沟通墙。"),
    ("离", "乾"): (13, "天火同人", "上吉卦", "同人于野，利涉大川", "开源协作、团队共创大吉，众智可解难题。", "拉上相关同学联合排查，别独自死磕黑盒。"),
    ("乾", "离"): (14, "火天大有", "上上卦", "元亨，丰盛隆昌", "产出丰硕、性能出色，项目迎来高光正反馈。", "做好版本归档与成果展示，趁势沉淀可复用资产。"),
    ("艮", "坤"): (15, "地山谦", "上吉卦", "谦尊而光，卑而不可逾", "最稳妥的工程吉卦：收敛锋芒、做减法、尊重边界。", "删掉炫技代码，用最朴实清晰的写法兜底。"),
    ("坤", "震"): (16, "雷地豫", "中吉卦", "顺以动，利建侯行师", "团队士气高涨，原型演示与提测均能顺畅推进。", "趁士气把核心路径跑通，但防过度乐观漏测边界。"),
    ("震", "兑"): (17, "泽雷随", "中吉卦", "元亨利贞，随时而动", "不要执念旧方案，顺应环境约束与真实用户反馈。", "果断采纳更轻量成熟的现有轮子。"),
    ("巽", "艮"): (18, "山风蛊", "下凶警醒卦", "振民育德，先甲后甲", "代码库已积年久腐坏（技术债/腐化配置），需刮骨疗毒。", "立项专项清理，先补护栏测试再动腐化模块。"),
    ("兑", "坤"): (19, "地泽临", "上吉卦", "监临天下，至于八月有凶", "前期势头大好，但需防范后期规模膨胀引发瓶颈。", "提前规划容量上限、日志轮转与告警阈值。"),
    ("坤", "巽"): (20, "风地观", "中平卦", "盥而不荐，有孚颙若", "当下宜观察监控、读日志、做调研，而非急着敲键盘。", "打开火焰图与链路追踪，看清全局再动手。"),
    ("震", "离"): (21, "火雷噬嗑", "中吉卦", "利用狱，咬合梗阻", "系统中卡着一根刺眼的硬骨头/脏数据，必须果断清除。", "直面根因修掉坏分支，不要再用补丁包补丁。"),
    ("离", "艮"): (22, "山火贲", "中吉卦", "小利有攸往，文饰之美", "极其适合 UI 美化、交互抛光、排版与 README 精修。", "打磨视觉细节与文案，但勿因雕花忽略核心功能。"),
    ("坤", "艮"): (23, "山地剥", "下凶警醒卦", "不利有攸往，顺而止之", "旧方案或依赖正加速剥落失效，强撑只会扩大亏损。", "暂停新增特性，优先保住核心可用性与备份。"),
    ("震", "坤"): (24, "地雷复", "中吉卦", "出入无疾，朋来无咎", "绝处逢生！故障恢复、思路重启、状态回暖之象。", "回滚到健康基线，从头验证最小链路。"),
    ("震", "乾"): (25, "天雷无妄", "中平卦", "匪正有眚，不利有攸往", "忌心存侥幸、瞎猜乱改或强行加塞无谓黑魔法。", "老老实实遵循规范，拿掉侥幸的 try-catch。"),
    ("乾", "艮"): (26, "山天大畜", "上吉卦", "不家食吉，利涉大川", "厚积薄发，你的前期积累（笔记/脚本/复习）终将兑现。", "大胆挑战复杂模块或高难度真题。"),
    ("震", "艮"): (27, "山雷颐", "中吉卦", "观颐自求口实，慎言语", "养精蓄锐卦：注意数据输入清洗，也注意程序员护肝休息。", "严查入口参数校验；给自己留出喝水与睡眠。"),
    ("巽", "兑"): (28, "泽风大过", "下凶警醒卦", "栋桡，利有攸往", "架构或单机负载已明显过载（梁柱弯曲），急需减压。", "立刻拆分瓶颈、限流降级或给服务扩容。"),
    ("坎", "坎"): (29, "坎为水", "下凶警醒卦", "习坎重险，维心亨", "连环暗坑、嵌套回调与深层依赖雷区，须以极度冷静穿越。", "放慢脚步逐层打断点，绝不并行改多个文件。"),
    ("离", "离"): (30, "离为火", "中吉卦", "重明丽正，畜牝牛吉", "洞察明亮、灵感炽烈，但双火重叠易焦躁或 CPU 过热。", "善用清晰结构化文档固化灵感，注意散热与休息。"),
    ("艮", "兑"): (31, "泽山咸", "上吉卦", "取女吉，感而遂通", "用户需求与产品交互共振极佳，体验改动必得好评。", "关注微交互反馈，多从真实使用者视角走查。"),
    ("巽", "震"): (32, "雷风恒", "上吉卦", "利有攸往，久于其道", "贵在长期主义：自动化脚本、定时任务与每日复习大吉。", "维持稳定节奏，别频繁推翻重选技术栈。"),
    ("艮", "乾"): (33, "天山遁", "中平卦", "小利贞，退避保全", "当下硬刚收益极低，明智退让、暂缓重构反而是高手。", "打上 Feature Flag 或先跳过非核心支线。"),
    ("乾", "震"): (34, "雷天大壮", "中吉卦", "利贞，刚壮莫过亢", "性能与进度势头很猛，切防冲过头撞碎生产环境。", "保持敬畏，压测和边界测试一项不能少。"),
    ("坤", "离"): (35, "火地晋", "上吉卦", "康侯用锡马蕃庶", "进度飞跃、审查通过、考核亮眼之象，宜乘胜追击。", "趁状态火热收尾核心任务并同步进展。"),
    ("离", "坤"): (36, "地火明夷", "下凶警醒卦", "利艰贞，晦其明", "锋芒暂晦，可能遭遇黑盒报错、接口暗改或沟通误会。", "先低调收集证据与日志，勿急于争辩或大改。"),
    ("离", "巽"): (37, "风火家人", "上吉卦", "利女贞，齐家有序", "内部模块化、命名规范与目录治理大吉，各司其职。", "把散落的配置与工具收归正位，边界清晰。"),
    ("兑", "离"): (38, "火泽睽", "中平卦", "小事吉，求同存异", "前后端或本地/线上环境存在微妙差异（如编码/时区）。", "逐项比对版本号、环境变量与字符集差异。"),
    ("艮", "坎"): (39, "水山蹇", "下凶警醒卦", "利西南，不利东北", "前方通路被权限/网络/环境死锁，硬闯徒耗心血。", "先绕路做 Mock 或请教熟手，解决环境阻塞再走。"),
    ("坎", "震"): (40, "雷水解", "上吉卦", "利西南，夙吉", "枷锁松动！长期折磨你的 Bug 即将水落石出，宜速战速决。", "抓住灵光乍现立刻修复，并补上回归测试防复发。"),
    ("兑", "艮"): (41, "山泽损", "中平卦", "有孚元吉，损下益上", "做减法的大智慧：删掉冗余功能、依赖与多余配置。", "果断砍掉低 ROI 需求，聚焦最核心路径。"),
    ("震", "巽"): (42, "风雷益", "上吉卦", "利有攸往，利涉大川", "正向飞轮转动，加一个好工具或重构一处即可惠及全局。", "立刻落地那个一直想做的高杠杆小工具。"),
    ("乾", "兑"): (43, "泽天夬", "中平卦", "扬于王庭，告自邑", "到了必须拍板决断的时刻：删废代码、换掉烂方案。", "公开变更影响范围，果断执行并留好备份。"),
    ("巽", "乾"): (44, "天风姤", "中平卦", "女壮，勿用取女", "小心突然闯入的“小需求”或临时改动，看似无害实则后患大。", "守住范围边界，一切插队需求先评估再排期。"),
    ("坤", "兑"): (45, "泽地萃", "上吉卦", "利见大人，聚众成势", "数据汇总、知识归档、仓库整理与团队聚力皆大吉。", "将分散碎片整合为统一索引与清晰手册。"),
    ("巽", "坤"): (46, "地风升", "上吉卦", "元亨，积小以高大", "循序渐进稳步攀升，适合版本迭代、学习考研与性能爬坡。", "每天进步一小步，不要幻想一步登天。"),
    ("坎", "兑"): (47, "泽水困", "下凶警醒卦", "亨贞大人吉，有言不信", "陷入资源耗尽或思路枯竭的困境，越说越乱。", "强制离开屏幕 15 分钟，清缓存换空气再回来。"),
    ("巽", "坎"): (48, "水风井", "中吉卦", "改邑不改井，无丧无得", "打磨底层公共库与核心数据表，一次修好长久受用。", "重点守护公共契约的稳定性与兼容性。"),
    ("离", "兑"): (49, "泽火革", "中吉卦", "已日乃孚，元亨利贞", "变革之卦：大版本升级或架构重构时机已趋成熟。", "做好新旧双轨迁移与回退方案后再切换。"),
    ("巽", "离"): (50, "火风鼎", "上上卦", "元吉亨，革新立器", "炼丹成器！最适合打造新作品、发布开源仓库与定型架构。", "把核心创意做成可运行的完整作品并沉淀文档。"),
    ("震", "震"): (51, "震为雷", "中平卦", "震惊百里，不丧匕鬯", "警惕突发报警、崩库或意外报错，只要镇定不慌反得晋升。", "深呼吸先保数据止血，再按时间线定位根因。"),
    ("艮", "艮"): (52, "艮为山", "中吉卦", "艮其背，动静不失其时", "知止而后有定！此刻最宜收手停笔、封板存档或早点睡觉。", "给今天画下句号，写下明日待办后合上电脑。"),
    ("艮", "巽"): (53, "风山渐", "上吉卦", "女归吉，利贞", "循序渐进、稳中求胜，切忌跳步发布或死记硬背。", "按「验证→小改→再验证」节奏推进。"),
    ("兑", "震"): (54, "雷泽归妹", "下凶警醒卦", "征凶，无攸利", "警惕次序颠倒（如先写 UI 没定接口、先发版没备份）。", "立刻回归正轨，先补齐前置契约与验证基线。"),
    ("离", "震"): (55, "雷火丰", "上吉卦", "亨王假之，宜日中", "当下势头盛极，适合一鼓作气发成果，但防盛极转衰。", "趁巅峰状态完成交付，顺便记下运维隐患。"),
    ("艮", "离"): (56, "火山旅", "中平卦", "小亨，旅贞吉", "环境变动（换机/换目录/云端部署/新环境迁移）易出小岔子。", "检查绝对路径、编码格式与依赖版本差异。"),
    ("巽", "巽"): (57, "巽为风", "中吉卦", "小亨，申命行事", "渗透优化之象：适合渐进式重构、提示词微调与配置下发。", "反复沟通确认细节，避免一刀切硬改。"),
    ("兑", "兑"): (58, "兑为泽", "上吉卦", "亨利贞，喜悦讲习", "交流顺畅、分享愉快！非常适合写 README、复盘分享与结对讨论。", "把踩过的坑整理成清晰文档发出来。"),
    ("坎", "巽"): (59, "风水涣", "中平卦", "亨，利涉大川", "注意消除隔阂与散乱状态，把零散脚本聚拢成体系。", "收敛全局状态，清理僵尸进程与无用缓存。"),
    ("兑", "坎"): (60, "水泽节", "中吉卦", "苦节不可贞，适度有节", "限流、配额、节律与时间盒管理的绝佳吉卦。", "设定清晰超时与重试上限，劳逸结合。"),
    ("兑", "巽"): (61, "风泽中孚", "上吉卦", "豚鱼吉，利涉大川", "诚信与真实数据制胜！诚实测试、不造假、不糊弄必有善报。", "用真实数据和端到端测试检验每一个结论。"),
    ("艮", "震"): (62, "雷山小过", "中平卦", "可小事，不可大事", "适合修小 Bug、调样式、写单测，忌在今日动核心大手术。", "守好边界，细微之处做到极致即可。"),
    ("离", "坎"): (63, "水火既济", "上上卦", "亨小利贞，初吉终乱", "大功告成、水火相济！但须防成功后松懈生出回归 Bug。", "验收归档并锁定基线，别在收尾前顺手乱改。"),
    ("坎", "离"): (64, "火水未济", "中吉卦", "亨，小狐汔济，慎终如始", "曙光在前，只差最后一步！切忌最后关头粗心大意。", "稳稳跑完最后一遍测试，再欢呼收工。"),
}

LINE_POSITIONS = ["初爻", "二爻", "三爻", "四爻", "五爻", "上爻"]
LINE_CYBER_NOTES = [
    "地基初始化阶段：检查依赖、环境与入口参数。",
    "内部逻辑层：稳扎稳打，切忌急躁越级改动。",
    "模块交界处：最易出边界与竞态漏洞，务必加断言。",
    "外部接口层：对齐协议、超时与异常兜底。",
    "核心决策位：抓住主要矛盾，权衡简洁与扩展。",
    "收尾上线位：慎终如始，防止最后一秒顺手改坏。",
]


def _lookup_hexagram(bits_bottom_to_top: list[int]) -> dict[str, Any]:
    lower_tri = TRIGRAMS[(bits_bottom_to_top[0], bits_bottom_to_top[1], bits_bottom_to_top[2])]
    upper_tri = TRIGRAMS[(bits_bottom_to_top[3], bits_bottom_to_top[4], bits_bottom_to_top[5])]
    num, name, grade, classic, cyber, action = HEXAGRAMS_64[(lower_tri["name"], upper_tri["name"])]
    return {
        "number": num,
        "name": name,
        "grade": grade,
        "lower_trigram": lower_tri,
        "upper_trigram": upper_tri,
        "classic_judgment": classic,
        "cyber_interpretation": cyber,
        "action_guide": action,
        "bits": list(bits_bottom_to_top),
        "unicode_hexagram": chr(0x4DC0 + num - 1) if 1 <= num <= 64 else "䷀",
    }


def divine_hexagram(
    question: str = "今日写代码是否顺遂？",
    manual_lines: list[int] | None = None,
    telemetry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    金钱课六爻摇卦。
    manual_lines 若传入 6 个值（6=老阴, 7=少阳, 8=少阴, 9=老阳，初爻到上爻），则按手摇结果解卦；
    否则结合真实硬件天象熵与当前时间戳随机模拟三枚赛博铜钱摇 6 次。
    """
    if telemetry is None:
        telemetry = collect_telemetry()

    q = (question or "").strip() or "今日代码运势与排障指引"
    entropy_seed = (
        f"{q}|{time.time_ns()}|{telemetry['cpu_percent']}|"
        f"{telemetry['memory_percent']}|{telemetry['process_count']}|{os.urandom(8).hex()}"
    )
    rng = random.Random(int(hashlib.sha256(entropy_seed.encode("utf-8")).hexdigest()[:16], 16))

    line_values: list[int] = []
    if manual_lines and len(manual_lines) == 6 and all(v in (6, 7, 8, 9) for v in manual_lines):
        line_values = [int(v) for v in manual_lines]
        toss_mode = "manual_coins"
    else:
        for _ in range(6):
            # 3 枚铜钱：背(字反)=3，字=2 -> 和为 6/7/8/9
            coins = [rng.choice((2, 3)) for _ in range(3)]
            line_values.append(sum(coins))
        toss_mode = "hardware_entropy"

    lines_detail: list[dict[str, Any]] = []
    primary_bits: list[int] = []
    changed_bits: list[int] = []
    moving_indices: list[int] = []

    for i, val in enumerate(line_values):
        is_yang = val in (7, 9)
        is_moving = val in (6, 9)
        primary_bits.append(1 if is_yang else 0)
        changed_bits.append((0 if is_yang else 1) if is_moving else (1 if is_yang else 0))
        if is_moving:
            moving_indices.append(i)
        type_label = {6: "老阴(动)", 7: "少阳", 8: "少阴", 9: "老阳(动)"}[val]
        glyph = {6: "━ ━ ×", 7: "━━━", 8: "━ ━", 9: "━━━ ○"}[val]
        lines_detail.append({
            "index": i,
            "position_name": LINE_POSITIONS[i],
            "value": val,
            "type_label": type_label,
            "is_yang": is_yang,
            "is_moving": is_moving,
            "glyph": glyph,
            "cyber_note": LINE_CYBER_NOTES[i],
        })

    primary = _lookup_hexagram(primary_bits)
    transformed = _lookup_hexagram(changed_bits) if moving_indices else None

    if moving_indices:
        mv_text = "、".join(f"{LINE_POSITIONS[i]}（{lines_detail[i]['type_label']}）" for i in moving_indices)
        synthesis = (
            f"本卦【{primary['name']}】遇动爻：{mv_text}，事态正演化为变卦【{transformed['name']}】。"
            f"眼下应：{primary['action_guide']} 随后防变：{transformed['action_guide']}"
        )
    else:
        synthesis = (
            f"六爻安静，得纯卦【{primary['name']}】（无动爻）。大势已定，无需胡乱折腾。"
            f"依此行事：{primary['action_guide']}"
        )

    return {
        "question": q,
        "toss_mode": toss_mode,
        "primary": primary,
        "transformed": transformed,
        "moving_count": len(moving_indices),
        "moving_positions": [LINE_POSITIONS[i] for i in moving_indices],
        "lines": lines_detail,
        "synthesis": synthesis,
        "telemetry_snapshot": {
            "cpu_percent": telemetry["cpu_percent"],
            "memory_percent": telemetry["memory_percent"],
            "iso_time": telemetry["iso_time"],
            "telemetry_source": telemetry["telemetry_source"],
        },
    }


# ---------------------------------------------------------------------------
# 5. 128 签赛博答案之书（5 大章节，每签独立不重复）
# ---------------------------------------------------------------------------

_ANSWER_CHAPTERS: dict[str, list[tuple[str, str, str]]] = {
    "决断卷": [
        ("立即提交，但留好退路。", "Ship it, with a parachute.", "勇敢推进，前提是备份与开关都已就位。"),
        ("再等一个周期。", "Wait one more cycle.", "此刻信息尚缺，慢一步胜过回滚十次。"),
        ("砍掉一半，留住灵魂。", "Cut half, keep the soul.", "先上最精简的 MVP，别贪大求全。"),
        ("答案早已在你昨天的笔记里。", "You already wrote the answer.", "回去翻一眼草稿或 commit 记录。"),
        ("现在就说不。", "Say no right now.", "模糊的妥协只会制造未来的灾难。"),
        ("去做，哪怕它还不完美。", "Build it imperfectly.", "跑起来的粗糙版本胜过脑海里的满分蓝图。"),
        ("别碰它，它现在能跑。", "Leave it alone. It works.", "除非有明确收益，否则别唤醒沉睡的魔物。"),
        ("换一个更笨的办法。", "Try the dumber way.", "朴素方案往往最稳定、最易调试。"),
        ("从相反的方向推演一遍。", "Invert the problem.", "问“什么一定会导致失败”，往往瞬间清醒。"),
        ("把这件事交给明天的自己。", "Delegate it to tomorrow.", "疲惫的大脑不配做重大架构决策。"),
        ("先写测试，再做决定。", "Write the test first.", "让自动化事实替你的直觉投票。"),
        ("别追最新，选最稳。", "Choose boring tech.", "无聊但久经考验的工具能救你无数个周末。"),
        ("拆成三块，先啃最小的。", "Split it into three.", "启动阻尼消失的那一刻，你就赢了一半。"),
        ("果断放弃沉没成本。", "Drop the sunk cost.", "修一艘漏水的破船，不如立刻换条新艇。"),
        ("公开你的假设并找人验证。", "Expose your assumption.", "藏在脑子里的盲区，一说出口就无处遁形。"),
        ("是的，而且比你想的更简单。", "Yes, simpler than you think.", "停止脑补灾难，直接迈出第一步。"),
        ("不是现在，先清完旧账。", "Not yet. Pay the debt.", "地基还松着时盖楼，迟早要塌。"),
        ("选以后最好删除的那个方案。", "Pick the easiest to delete.", "可逆决策只管大胆试，不可逆才须三思。"),
        ("把开关交到使用者手里。", "Add a feature flag.", "灰度与回退是成年人最大的体面。"),
        ("停止对比，就选你直觉的第一个。", "Stop comparing. Commit.", "选型犹豫十小时，不如写代码一小时。"),
        ("你需要一次干净的重启。", "You need a clean restart.", "无论是进程、分支，还是你今晚的作息。"),
        ("先留备份，再动刀子。", "Backup before surgery.", "真正的高手从不赌“应该没问题”。"),
        ("去问真正用它的人。", "Ask the actual user.", "闭门造车十天，不如旁观用户点十秒。"),
        ("缩小范围，直到今天能闭环。", "Shrink until done today.", "完成比宏大更能滋养正反馈。"),
        ("别把临时凑合变成永久建筑。", "Don't ship the hack forever.", "非要临时绕过，就顺手打上过期日历。"),
        ("可以冒险，但不要孤注一掷。", "Take a bounded risk.", "控制爆炸半径，你就立于不败之地。"),
    ],
    "Debug玄学卷": [
        ("去看上一行，不是报错那一行。", "Look one line above.", "报错常是结果，罪魁祸首往往藏在更早处。"),
        ("你改的不是正在跑的那份文件。", "Wrong file or stale cache.", "核实当前路径、进程端口和构建产物时间。"),
        ("问题出在编码或隐藏换行符。", "Check encoding & CRLF.", "UTF-8、BOM 和不可见空格专治各种不服。"),
        ("你以为是逻辑错，其实是空值。", "It's probably null or empty.", "检查边界入参、空数组与未初始化变量。"),
        ("重启服务，然后重测。", "Restart and reproduce.", "先排除僵尸进程和陈旧内存态。"),
        ("把那个静默 except 撕开看看。", "Stop swallowing exceptions.", "真相就在被你藏起来的那条堆栈里。"),
        ("你把本地和远端的名字拼反了。", "Check your typo.", "90% 的神秘灵异，揭开面具都是拼写错误。"),
        ("最小化复现，它会自己招供。", "Shrink to a minimal repro.", "剥掉九层业务外衣，Bug 根本无处躲藏。"),
        ("时钟、时区或异步顺序背叛了你。", "Check time and async order.", "并发与跨时区从不怜悯任何假设。"),
        ("查环境变量，它一定是空的。", "Inspect your env vars.", "别相信“我记得我配过了”。"),
        ("去读完整的错误栈，别只看最后一行。", "Read the full traceback.", "真正有用的线索常在中间三帧。"),
        ("二分注释法，天道永不欺你。", "Binary search your code.", "只要能复现，没有定位不到的 Bug。"),
        ("先清理旧缓存再怀疑人生。", "Nuke the cache first.", "陈年缓存是现代软件最常见的幻觉制造机。"),
        ("把那个魔法数字打印出来。", "Print the actual value.", "不要相信眼睛脑补，相信终端输出的字节。"),
        ("你的权限不够，只是报错没说实话。", "Check permissions and paths.", "Windows 路径、引号转义与锁文件常爱演戏。"),
        ("去喝杯水，答案会在起身时出现。", "Step away for five minutes.", "大脑后台线程比前景死磕更擅长排错。"),
        ("它只在你以为“肯定不会”的地方坏了。", "Question the 'impossible'.", "当你排除一切可能，剩下的就是那个蠢假设。"),
        ("别在生产日志里猜，去本地重放。", "Replay it deterministically.", "固定随机种子与输入，驯服一切随机幽灵。"),
        ("对比上一次正常的 commit。", "Run git bisect.", "历史差异不会撒谎。"),
        ("检查是不是端口被另一个老窗口占了。", "Another process owns the port.", "你刚改完的代码可能压根没被请求到。"),
        ("JSON 键名大小写或类型变了。", "Schema drifted silently.", "字符串 '1' 和整数 1，是永不过时的陷阱。"),
        ("关掉花哨假设，逐字读条件语句。", "Read the if-statement aloud.", "感叹号取反和 <=/< 差之毫厘谬以千里。"),
        ("网络代理或超时正在暗中作祟。", "Check proxy and timeout.", "先用最小请求测连通性，再怪业务逻辑。"),
        ("别修症状，去挖根因。", "Fix the root, not the rash.", "贴创可贴的次数，很快会超过重写它的时间。"),
        ("找只橡皮鸭，从头讲三分钟。", "Explain it to a rubber duck.", "语言组织本身就是最锐利的除虫剂。"),
        ("这一次，错在文档而非你的代码。", "The doc lied to you.", "直接翻底层源码或实测返回体。"),
    ],
    "架构禅机卷": [
        ("简单不是简陋，是删无可删。", "Simplicity is subtractive.", "少一层无用包装，多十年平安无事。"),
        ("先让它工作，再让它清晰，最后谈快。", "Working, clear, then fast.", "过早优化是万恶之源。"),
        ("好命名胜过三页注释。", "Names beat long comments.", "如果你起不好名字，说明职责还没切清楚。"),
        ("把变化的部分隔离出来。", "Isolate what changes.", "稳固核心，轻装替换边缘。"),
        ("数据流向清晰，系统便已成功八成。", "Follow the data flow.", "一切复杂最终都表现为状态失控。"),
        ("依赖越少，睡得越香。", "Fewer deps, better sleep.", "标准库是你永不跑路的忠诚盟友。"),
        ("重复两次可以忍，第三次再抽象。", "Wait for the rule of three.", "错误的抽象比重复代码更难维护。"),
        ("让非法状态无法被表达。", "Make invalid states impossible.", "好数据结构能自动消灭一半防御判断。"),
        ("边界处严格验证，内部从容信任。", "Validate strictly at the edge.", "筑好城墙，城内方可轻装前行。"),
        ("写给六个月后失忆的自己。", "Code for your future self.", "那时的你没有今天的全部上下文。"),
        ("配置与代码分离，密钥绝不入库。", "Separate config and secrets.", "这是架构最基本也最神圣的底线。"),
        ("可观测性不是奢饰品，是眼睛。", "Logs are your night vision.", "没有好日志的系统就是在蒙眼开高速。"),
        ("一次只做一件事，并把它做透。", "One responsibility, done well.", "万能上帝函数终将反噬创造者。"),
        ("先定义退出与回滚机制。", "Design the exit hatch.", "知道怎么安全撤退，才配放心进攻。"),
        ("用组合代替深层继承。", "Prefer composition.", "扁平拼装永远比高塔继承更抗风浪。"),
        ("保持单向依赖，严防环状缠绕。", "Acyclic beats clever.", "循环引用是未来所有重构的噩梦起点。"),
        ("给每个外部调用加上超时上限。", "Always set a timeout.", "没有超时的等待会拖垮整条链路。"),
        ("把副作用压到最薄的外壳。", "Push side effects to the edge.", "纯函数越丰盈，测试越轻松。"),
        ("不要为想象中的百万并发买单。", "Solve today's real scale.", "过度架构的复杂度税从第一天就开始收。"),
        ("默认失败是常态，而非意外。", "Assume failure is normal.", "重试、退避、兜底是真正的成熟标志。"),
        ("文件夹结构就是系统的自传。", "Structure tells the story.", "新人打开目录三秒钟就能看懂全局。"),
        ("文档与代码同步更新，方不生怨气。", "Keep docs alive with code.", "过期的说明书比没有说明书更危险。"),
        ("优先设计可独立测试的核。", "Build a testable core.", "能脱机跑通的核心逻辑最经得起折腾。"),
        ("克制是资深工程师的最高浪漫。", "Restraint is real mastery.", "用十行写明白，绝不炫耀五十行黑魔法。"),
        ("先守底线，再谈优雅。", "Safety before elegance.", "任何炫技都不能凌驾于可靠性之上。"),
        ("每一份抽象都有维护租金。", "Every abstraction charges rent.", "付得起才引入，付不起就摊平。"),
    ],
    "护体上岸卷": [
        ("今天记住一个真考点，就赢了昨天。", "One solid concept beats cramming.", "理解透彻远胜囫囵吞枣十遍。"),
        ("合上刷题焦虑，先把错题讲给自己听。", "Teach the mistake aloud.", "能讲清楚为什么错，才算真正上岸。"),
        ("进度条慢没关系，只要每天都向前。", "Slow steady beats frantic bursts.", "长跑拼的是稳态心率，不是百米冲刺。"),
        ("你不是不行，你只是缺一张草稿纸。", "Draw it out on paper.", "指针、树和状态机画出来瞬间变温柔。"),
        ("睡足七小时是最合法的作弊。", "Sleep compiles your memory.", "熬夜透支等于在低电量下跑全量训练。"),
        ("别跟别人的时间表比节奏。", "Run your own race.", "真正决定结局的是你手头的这一题。"),
        ("遇到卡壳先跳过，回头往往秒解。", "Skip, mark, and return.", "把有限精力砸在确定能拿分的山头上。"),
        ("大纲就是地图，真题就是罗盘。", "Syllabus and past papers rule.", "回归本源，别被花哨偏题吓唬住。"),
        ("每晚复盘三件事：学了啥、卡在哪、明早干啥。", "Three-line nightly review.", "睡前清空缓存，明早零开销冷启动。"),
        ("手感不是想出来的，是写出来的。", "Clarity comes from doing.", "动笔敲第一行，迷雾就会散开一寸。"),
        ("允许自己偶尔状态低谷。", "Low energy days are normal.", "低谷期做轻量整理，高峰期攻硬核难题。"),
        ("把大目标切到今天下午的 45 分钟。", "Focus on the next 45 min.", "焦虑源自远方，力量生于当下。"),
        ("真金不怕火炼，稳住心态就是超常发挥。", "Calmness is a superpower.", "考场与线上一样，稳住即胜半局。"),
        ("好笔记在于能复习，不在于好看。", "Notes are for recall, not art.", "少涂颜色多写关键词与自己犯过的错。"),
        ("多喝温水，站起来看窗外二十秒。", "Hydrate and reset your eyes.", "你的大脑是生物芯片，也要散热供电。"),
        ("此刻埋下的每一粒种子，都在暗中扎根。", "Silent roots grow deep.", "不必每天挖出来检查它长了几厘米。"),
        ("把“我好笨”换成“我还没见过这个套路”。", "Name the pattern, not shame.", "所有高手都是被同一个坑绊倒后学会的。"),
        ("别在凌晨十二点反思整个人生。", "Never judge life after midnight.", "那是多巴胺退潮后的虚假悲观。"),
        ("你的底牌比你自己想象的厚。", "You know more than you fear.", "按部就班走下去，终点自有回响。"),
        ("选一个最顺手的时间块雷打不动。", "Protect one daily anchor block.", "规律是最省意志力的发动机。"),
        ("敢于标记“暂时不会”，是一种成熟。", "Label unknowns honestly.", "清楚自己哪里不懂，才是精通的起点。"),
        ("把复杂概念压成一句话类比。", "Compress it to one metaphor.", "压得住，说明真的装进了脑子里。"),
        ("今天只解决眼前这一座小山丘。", "One hill at a time.", "连绵群山也是一步一步跨过去的。"),
        ("保持好奇，把难题当成解谜游戏。", "Treat it like a puzzle.", "有趣感是最持久的核燃料。"),
        ("别在手机信息流里寻找灵感。", "Close the feed. Open the book.", "碎片噪音只会偷走你的深度算力。"),
        ("稳稳走完这一程，好消息在前方等你。", "Keep going. Good news awaits.", "风吹雨打之后，天光自会破晓。"),
    ],
    "摸鱼哲学卷": [
        ("准点关机，是对抗熵增的最高礼仪。", "Logging off on time is sacred.", "地球离了你的加班照样按时自转。"),
        ("发呆不是浪费，是后台 GC 垃圾回收。", "Idle time is garbage collection.", "满载 100% 的系统反而响应最慢。"),
        ("先去吃顿好的，天塌下来也是饭后的事。", "Eat well first.", "空腹做的决策自带 -30% 理智修正。"),
        ("摸鱼五分钟，思路年轻十岁。", "A five-minute pause refreshes.", "灵感最爱在你离开工位的走廊里出现。"),
        ("把通知静音两小时，世界清净了。", "Silence notifications now.", "碎片打断是专注力的头号天敌。"),
        ("今天的苦就吃到这儿，剩下的打包明天。", "Enough for today.", "留一点余力，明天才愿意快乐开工。"),
        ("给灵魂加一杯冰美式或热乌龙。", "Refill your favorite potion.", "小确幸是最高性价比的回蓝道具。"),
        ("你不需要做满分机器，做快乐人类就好。", "Be human, not a daemon.", "允许不完美，生活才能透进风来。"),
        ("伸个大懒腰，听见脊柱欢呼了吗？", "Stretch your back right now.", "身体健康是永不可重构的底层硬件。"),
        ("把没意义的会当成白噪音冥想。", "Protect your mental RAM.", "不必把别人的焦虑加载进你的内存。"),
        ("去楼下晒十分钟太阳，胜过一百条鸡汤。", "Touch real sunlight.", "紫外线与微风是自然界原生的补丁包。"),
        ("此刻最应该升级的不是依赖，是心情。", "Upgrade your mood first.", "松弛感会悄悄放大你的创造力。"),
        ("划水时记得保持优雅，别撞上礁石。", "Slack gracefully, ship safely.", "核心交付稳住，其余自由呼吸。"),
        ("关掉那个让你越看越烦的聊天群。", "Mute the noise channel.", "静音键是现代赛博道场的第一法器。"),
        ("下班路上别想那个循环变量了。", "Leave loops at the office.", "物理空间切换有助于脑内线程释放。"),
        ("好代码和好茶一样，急火泡不出香。", "Good things steep slowly.", "别把自己逼成永远沸腾的电水壶。"),
        ("今天的小胜利也值得给自己鼓个掌。", "Celebrate the small win.", "没有正反馈的苦行走不远。"),
        ("如果实在不想写，就整理一下灵感清单。", "Triage gently on low battery.", "温和切换挡位，比熄火自责强一万倍。"),
        ("世界很大，屏幕很小，抬头看看天空。", "Look past the bezel.", "远眺二十尺，眼肌与心境一并舒展。"),
        ("摸鱼要有节奏，回来要有一击必杀。", "Rest sharp, strike clean.", "真正的松弛是有底气的从容。"),
        ("这一刻，你拥有合法放空的权利。", "Permission to zone out.", "把脑子切换成低功耗屏保模式三分钟。"),
        ("今晚早睡，就是明天最大的外挂。", "Early sleep is OP.", "醒来满血的感觉无与伦比。"),
        ("把“必须立刻”改成“明天再看”。", "Question artificial urgency.", "九成所谓的十万火急，明天都已风轻云淡。"),
        ("笑一笑，Bug 最怕情绪稳定的人。", "Bugs fear calm minds.", "心态崩了，简单问题也会显得像玄学。"),
    ],
}

ANSWER_BOOK_ENTRIES: list[dict[str, Any]] = []
_page_counter = 1
for _chapter, _items in _ANSWER_CHAPTERS.items():
    for _cn, _en, _sub in _items:
        ANSWER_BOOK_ENTRIES.append({
            "page_no": f"P.{_page_counter:03d}",
            "page_num": _page_counter,
            "chapter": _chapter,
            "answer_cn": _cn,
            "answer_en": _en,
            "subtext": _sub,
        })
        _page_counter += 1


def consult_answer_book(
    question: str = "",
    category: str = "all",
    telemetry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """翻阅 128 签赛博答案之书，融合硬件实时共鸣度。"""
    if telemetry is None:
        telemetry = collect_telemetry()

    q = (question or "").strip() or "（默念心中所惑）"
    cat = (category or "all").strip()
    if cat != "all" and cat in _ANSWER_CHAPTERS:
        pool = [e for e in ANSWER_BOOK_ENTRIES if e["chapter"] == cat]
    else:
        cat = "all"
        pool = ANSWER_BOOK_ENTRIES

    seed_str = f"{q}|{cat}|{time.time_ns()}|{telemetry['cpu_percent']}|{telemetry['memory_percent']}|{os.urandom(6).hex()}"
    rng = random.Random(int(hashlib.sha256(seed_str.encode("utf-8")).hexdigest()[:16], 16))
    entry = dict(rng.choice(pool))
    resonance = int(round(max(62, min(99, 78 + (100 - abs(telemetry["cpu_percent"] - 42)) * 0.16 + rng.randint(-6, 7)))))

    return {
        "question": q,
        "category": cat,
        "total_entries": len(ANSWER_BOOK_ENTRIES),
        "available_chapters": list(_ANSWER_CHAPTERS.keys()),
        "entry": entry,
        "resonance_percent": resonance,
        "telemetry_snapshot": {
            "cpu_percent": telemetry["cpu_percent"],
            "memory_percent": telemetry["memory_percent"],
            "iso_time": telemetry["iso_time"],
        },
    }


# ---------------------------------------------------------------------------
# 6. 真实 Git 仓库风水与目录灵气堪舆
# ---------------------------------------------------------------------------

def _run_git(cwd: Path, args: list[str], timeout: float = 4.0) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git"] + args,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            shell=False,
        )
        return proc.returncode, (proc.stdout or "").strip()
    except FileNotFoundError:
        return 127, "git command not found"
    except subprocess.TimeoutExpired:
        return 124, "git command timed out"
    except Exception as exc:
        return 1, str(exc)


def analyze_git_fengshui(target_path: str = ".", telemetry: dict[str, Any] | None = None) -> dict[str, Any]:
    """真实读取目标路径的 Git 状态或目录结构，绝不编造虚假提交记录。"""
    if telemetry is None:
        telemetry = collect_telemetry()

    raw = (target_path or ".").strip() or "."
    p = Path(raw).expanduser()
    try:
        p = p.resolve()
    except Exception:
        p = Path.cwd()

    if not p.exists() or not p.is_dir():
        return {
            "ok": False,
            "path": str(p),
            "is_git_repo": False,
            "error": f"路径不存在或不是目录：{p}",
        }

    rc, out = _run_git(p, ["rev-parse", "--is-inside-work-tree"])
    is_git = (rc == 0 and out.lower() == "true")

    if is_git:
        _, branch = _run_git(p, ["branch", "--show-current"])
        if not branch:
            _, branch = _run_git(p, ["rev-parse", "--short", "HEAD"])
            branch = f"detached@{branch or 'unknown'}"

        _, status_raw = _run_git(p, ["status", "--porcelain"])
        status_lines = [ln for ln in status_raw.splitlines() if ln.strip()]
        modified = untracked = staged = conflicts = 0
        for ln in status_lines:
            xy = ln[:2]
            if "U" in xy or xy in ("AA", "DD"):
                conflicts += 1
            elif xy == "??":
                untracked += 1
            else:
                if xy[0] != " ":
                    staged += 1
                if xy[1] != " ":
                    modified += 1

        _, shortstat = _run_git(p, ["diff", "--shortstat"])
        _, log_raw = _run_git(p, ["log", "-n", "20", "--pretty=format:%ct|%s"])
        commits = [ln for ln in log_raw.splitlines() if "|" in ln]
        late_night = 0
        panic_hits = 0
        panic_pat = re.compile(r"\b(fix|bug|wip|hotfix|revert|hack|tmp|temp|oops)\b|救命|崩溃|紧急|修复|回滚|重写", re.I)
        latest_ts = 0
        recent_subjects: list[str] = []
        for idx, line in enumerate(commits):
            ts_str, subj = line.split("|", 1)
            if idx < 5:
                recent_subjects.append(subj.strip()[:60])
            try:
                ts = int(ts_str)
                if idx == 0:
                    latest_ts = ts
                hr = _dt.datetime.fromtimestamp(ts).hour
                if hr >= 23 or hr < 5:
                    late_night += 1
            except ValueError:
                pass
            if panic_pat.search(subj):
                panic_hits += 1

        total_commits = len(commits)
        late_ratio = round((late_night / total_commits) * 100.0, 1) if total_commits else 0.0
        panic_ratio = round((panic_hits / total_commits) * 100.0, 1) if total_commits else 0.0
        hours_since = round(max(0.0, time.time() - latest_ts) / 3600.0, 1) if latest_ts else None

        resentment = 12
        resentment += conflicts * 28
        resentment += min(28, modified * 4 + untracked * 2)
        resentment += int(late_ratio * 0.35)
        resentment += int(panic_ratio * 0.30)
        resentment += 8 if telemetry["cpu_percent"] >= 75 else 0
        resentment = max(3, min(99, resentment))
        score = max(5, min(99, 100 - resentment))

        findings: list[str] = []
        advice: list[str] = []
        if conflicts:
            findings.append(f"检测到 {conflicts} 个未解决合并冲突（大凶·血煞缠绕）")
            advice.append("立刻优先解决冲突标记，切勿强行提交。")
        if modified == 0 and untracked == 0 and staged == 0:
            findings.append("工作区一尘不染（清风拂院）")
        else:
            findings.append(f"工作区有 {staged} 个已暂存、{modified} 个已修改、{untracked} 个未跟踪文件")
            if modified + untracked >= 8:
                advice.append("积压改动偏多，宜按功能小步 commit 或 stash 收纳。")
        if total_commits:
            findings.append(f"近 {total_commits} 次提交中：深夜(23:00-05:00)占 {late_ratio}%，救火/修复词占 {panic_ratio}%")
            if late_ratio >= 35:
                advice.append("深夜灵气透支偏重，留意熬夜引入的隐蔽边界问题。")
            if panic_ratio >= 45:
                advice.append("近来救火频繁，宜停下补齐回归测试与日志护栏。")
        else:
            findings.append("仓库尚无历史提交记录（新生胎动）")
            advice.append("尽早落笔第一次干净的初始 commit。")

        if score >= 82:
            aura = "紫气东来 · 洁净道场"
        elif score >= 62:
            aura = "微风和畅 · 略带尘埃"
        elif score >= 40:
            aura = "煞气微聚 · 待清枝蔓"
        else:
            aura = "怨灵盘踞 · 屎山渡劫"

        if not advice:
            advice.append("保持小步提交、清晰命名与定期复核的良性风水。")

        return {
            "ok": True,
            "path": str(p),
            "repo_name": p.name,
            "is_git_repo": True,
            "branch": branch,
            "fengshui_score": score,
            "resentment_level": resentment,
            "aura_title": aura,
            "working_tree": {
                "staged": staged,
                "modified": modified,
                "untracked": untracked,
                "conflicts": conflicts,
                "diff_shortstat": shortstat or "无未暂存差异",
            },
            "commit_stats": {
                "sampled": total_commits,
                "late_night_ratio": late_ratio,
                "panic_ratio": panic_ratio,
                "hours_since_last_commit": hours_since,
                "recent_subjects": recent_subjects,
            },
            "findings": findings,
            "advice": advice,
        }

    # 非 Git 目录：诚实标注 is_git_repo=False，基于真实文件扫描生成目录灵气
    file_count = 0
    dir_count = 0
    ext_counts: dict[str, int] = {}
    largest_name = ""
    largest_bytes = 0
    recent_24h = 0
    cutoff = time.time() - 86400
    try:
        for entry in p.iterdir():
            if entry.is_dir():
                dir_count += 1
            elif entry.is_file():
                file_count += 1
                ext = entry.suffix.lower() or "(无后缀)"
                ext_counts[ext] = ext_counts.get(ext, 0) + 1
                try:
                    st = entry.stat()
                    if st.st_size > largest_bytes:
                        largest_bytes = st.st_size
                        largest_name = entry.name
                    if st.st_mtime >= cutoff:
                        recent_24h += 1
                except OSError:
                    pass
    except PermissionError:
        return {"ok": False, "path": str(p), "is_git_repo": False, "error": f"无权限读取目录：{p}"}

    top_exts = sorted(ext_counts.items(), key=lambda kv: kv[1], reverse=True)[:5]
    resentment = min(92, max(10, 22 + (15 if file_count > 40 else 0) + (12 if largest_bytes > 50 * 1024 * 1024 else 0) + 8))
    score = 100 - resentment
    return {
        "ok": True,
        "path": str(p),
        "repo_name": p.name or str(p),
        "is_git_repo": False,
        "branch": None,
        "fengshui_score": score,
        "resentment_level": resentment,
        "aura_title": "散修洞府 · 未结 Git 阵法",
        "dir_stats": {
            "files": file_count,
            "dirs": dir_count,
            "recent_24h_files": recent_24h,
            "largest_file": largest_name or "无",
            "largest_kb": round(largest_bytes / 1024.0, 1),
            "top_extensions": [{"ext": k, "count": v} for k, v in top_exts],
        },
        "findings": [
            "此目录并非 Git 仓库（已按真实顶层文件系统扫描，未伪造提交记录）",
            f"顶层共 {file_count} 个文件、{dir_count} 个子目录，24 小时内变动 {recent_24h} 个文件",
        ],
        "advice": [
            "若是代码或文档工程，建议运行 git init 建档护体，便于版本回退。",
            "保持顶层整洁，将备份与临时文件归入 .gitignore。",
        ],
    }


# ---------------------------------------------------------------------------
# 7. 十二时辰择吉 & 变量/项目名赛博五格测吉
# ---------------------------------------------------------------------------

ACTION_PROFILES: dict[str, dict[str, Any]] = {
    "上线发版": {"good_hours": [9, 10, 14, 15, 16], "bad_hours": [0, 1, 2, 3, 4, 22, 23]},
    "重构合入": {"good_hours": [9, 10, 11, 14, 15], "bad_hours": [0, 1, 2, 3, 17, 18, 23]},
    "压测跑批": {"good_hours": [2, 3, 4, 13, 14, 21], "bad_hours": [9, 10, 15, 16]},
    "删库迁移": {"good_hours": [10, 14], "bad_hours": [0, 1, 2, 3, 4, 5, 17, 18, 19, 20, 21, 22, 23]},
    "复习攻坚": {"good_hours": [8, 9, 10, 15, 16, 19, 20], "bad_hours": [1, 2, 3, 4, 13]},
    "摸鱼回血": {"good_hours": [12, 13, 17, 18, 21, 22], "bad_hours": [9, 10]},
}


def _evaluate_identifier(identifier: str) -> dict[str, Any]:
    raw = identifier.strip()
    if not raw:
        return {}

    # 代码命名风格真实检测
    if re.match(r"^[a-z][a-z0-9]*(_[a-z0-9]+)*$", raw):
        style = "snake_case"
    elif re.match(r"^[A-Z][A-Z0-9]*(_[A-Z0-9]+)*$", raw):
        style = "UPPER_SNAKE_CASE"
    elif re.match(r"^[a-z][a-zA-Z0-9]*$", raw):
        style = "camelCase"
    elif re.match(r"^[A-Z][a-zA-Z0-9]*$", raw):
        style = "PascalCase"
    elif re.match(r"^[a-z0-9]+(-[a-z0-9]+)+$", raw):
        style = "kebab-case"
    else:
        style = "混合/非标准"

    cursed_words = ["tmp", "temp", "final", "real", "new", "old", "test", "copy", "aaa", "xxx", "foo", "bar", "data1", "mgr"]
    hits = [w for w in cursed_words if w in raw.lower()]
    has_trailing_digits = bool(re.search(r"\d+$", raw))
    ascii_sum = sum(ord(c) for c in raw)
    wuge_num = (ascii_sum * 7 + len(raw) * 13) % 81 or 81

    score = 76
    issues: list[str] = []
    if style == "混合/非标准":
        score -= 18
        issues.append("混合大小写或符号，团队阅读阻力偏大")
    if hits:
        score -= min(28, 12 * len(hits))
        issues.append(f"含“怨气后缀词”：{', '.join(hits)}（易沦为 final_v2_real3）")
    if has_trailing_digits:
        score -= 10
        issues.append("末尾带数字序号，语义不够自解释")
    if len(raw) <= 2:
        score -= 16
        issues.append("命名过短，半年后极难猜出真实含义")
    elif len(raw) > 36:
        score -= 8
        issues.append("命名偏长，可适当提炼核心动词/名词")
    else:
        score += 6
    if wuge_num % 9 in (1, 3, 5, 6, 8):
        score += 7
    score = max(12, min(99, score))

    if score >= 85:
        grade = "大吉 · 赏心悦目"
    elif score >= 68:
        grade = "中吉 · 语义尚明"
    elif score >= 48:
        grade = "平 · 略有隐患"
    else:
        grade = "凶 · 怨气扑鼻"

    # 先拆分 camelCase / PascalCase 为下划线单词，再剥离怨气词
    snake = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", raw)
    base_clean = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "_", snake).strip("_").lower()
    for w in ("final", "real", "new", "old", "tmp", "temp", "copy"):
        base_clean = re.sub(rf"(^|_){w}\d*($|_)", r"\1\2", base_clean)
        base_clean = re.sub(r"_+", "_", base_clean).strip("_")
    base_clean = re.sub(r"\d+$", "", base_clean).strip("_")
    base_clean = re.sub(r"_+", "_", base_clean).strip("_") or "core_item"
    pascal = "".join(part.capitalize() for part in base_clean.split("_") if part)
    suggestions = [
        f"{base_clean}_service" if not base_clean.endswith("service") else f"{base_clean}_registry",
        f"resolve_{base_clean}",
        f"{pascal}Context",
    ]

    return {
        "identifier": raw,
        "style": style,
        "length": len(raw),
        "ascii_numerology": wuge_num,
        "score": score,
        "grade": grade,
        "issues": issues or ["命名规范工整，语义明确，自带紫气"],
        "suggestions": suggestions,
    }


def calc_auspicious_moment_and_name(
    action: str = "上线发版",
    identifier: str = "",
    telemetry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """计算未来 24 小时十二时辰择吉矩阵，并可选进行标识符赛博测名。"""
    if telemetry is None:
        telemetry = collect_telemetry()

    now = _dt.datetime.now().astimezone()
    act = action.strip() if action and action.strip() in ACTION_PROFILES else "上线发版"
    profile = ACTION_PROFILES[act]
    gz = compute_ganzhi_and_wuxing(now, telemetry)

    seed_base = f"{now.strftime('%Y-%m-%d')}|{act}|{gz['day_gz']}"
    rng = random.Random(int(hashlib.sha256(seed_base.encode("utf-8")).hexdigest()[:12], 16))

    timeline: list[dict[str, Any]] = []
    for idx, (sh_name, alias, time_range) in enumerate(SHICHEN_NAMES):
        rep_hour = (idx * 2) % 24
        val = 62 + rng.randint(-10, 12)
        if rep_hour in profile["good_hours"] or (rep_hour + 1) % 24 in profile["good_hours"]:
            val += 20
        if rep_hour in profile["bad_hours"] or (rep_hour + 1) % 24 in profile["bad_hours"]:
            val -= 24
        if act == "上线发版" and now.weekday() == 4 and rep_hour >= 15:
            val -= 14
        val = max(12, min(98, val))
        if val >= 78:
            level = "吉"
        elif val >= 52:
            level = "平"
        else:
            level = "凶"
        timeline.append({
            "index": idx,
            "shichen": sh_name,
            "alias": alias,
            "range": time_range,
            "score": val,
            "level": level,
            "is_current": idx == gz["shichen_index"],
        })

    best = max(timeline, key=lambda x: x["score"])
    worst = min(timeline, key=lambda x: x["score"])

    return {
        "action": act,
        "available_actions": list(ACTION_PROFILES.keys()),
        "best_window": best,
        "avoid_window": worst,
        "timeline": timeline,
        "naming": _evaluate_identifier(identifier) if identifier and identifier.strip() else None,
        "ganzhi_day": gz["day_gz"],
        "current_shichen": gz["shichen_name"],
    }


# ---------------------------------------------------------------------------
# 8. 6 大主题镇宅电子灵符生成器（源码注释 ASCII + SVG 渲染数据）
# ---------------------------------------------------------------------------

TALISMAN_THEMES: dict[str, dict[str, str]] = {
    "镇压Bug": {
        "title": "BUG退散灵符",
        "seal": "太上稳码敕令",
        "mantra": "空指针散 · 竞态归零 · 单测全绿 · 永不复发",
        "glyph": "勅令·除虫",
        "palette": "cinnabar",
    },
    "发版平安": {
        "title": "零回滚护体符",
        "seal": "太虚平滑发版",
        "mantra": "灰度如丝 · 监控静默 · 零点安睡 · 周末清闲",
        "glyph": "勅令·平安",
        "palette": "gold",
    },
    "显存不爆": {
        "title": "OOM免疫镇符",
        "seal": "硅基清凉水府",
        "mantra": "张量守序 · 显存留余 · 梯度不炸 · 吞吐翻倍",
        "glyph": "勅令·清凉",
        "palette": "cyan",
    },
    "过审必中": {
        "title": "PR秒合文昌符",
        "seal": "灵台通透印",
        "mantra": "逻辑严密 · 一眼LGTM · 审稿欢喜 · 顺遂通关",
        "glyph": "勅令·必过",
        "palette": "gold",
    },
    "408上岸": {
        "title": "考研登科符",
        "seal": "文曲星君敕",
        "mantra": "数构通神 · 计组明心 · OS稳妥 · 计网全中",
        "glyph": "勅令·登科",
        "palette": "cinnabar",
    },
    "防改需求": {
        "title": "需求冻结结界",
        "seal": "铁壁封版令",
        "mantra": "边界如山 · 排期庄严 · 临时退散 · 绝不返工",
        "glyph": "勅令·封版",
        "palette": "cyan",
    },
}


def _visual_width(text: str) -> int:
    """按终端等宽显示宽度计算（CJK 全角/宽字符=2，其余=1）。"""
    return sum(2 if unicodedata.east_asian_width(ch) in ("F", "W") else 1 for ch in text)


def _pad_visual(text: str, width: int) -> str:
    """按精确等宽宽度居中填充。"""
    cur = _visual_width(text)
    if cur >= width:
        return text
    left = (width - cur) // 2
    right = width - cur - left
    return " " * left + text + " " * right


def draw_cyber_talisman(
    wish: str = "镇压Bug",
    keeper: str = "赛博道友",
    comment_style: str = "python",
    telemetry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """生成可粘贴进源代码的等宽 ASCII 灵符 + 前端 SVG 灵符元数据（零东亚歧义宽度字符）。"""
    if telemetry is None:
        telemetry = collect_telemetry()

    w_key = wish.strip() if wish and wish.strip() in TALISMAN_THEMES else "镇压Bug"
    theme = TALISMAN_THEMES[w_key]
    holder = (keeper or "赛博道友").strip()[:14] or "赛博道友"
    now = _dt.datetime.now().astimezone()
    gz = compute_ganzhi_and_wuxing(now, telemetry)
    serial = hashlib.sha256(f"{w_key}|{holder}|{now.strftime('%Y%m%d%H')}|{telemetry['cpu_percent']}".encode("utf-8")).hexdigest()[:6].upper()
    mantra_ascii = theme["mantra"].replace("·", "/")
    glyph_word = theme["glyph"].split("·")[-1]
    inner_box_w = 20
    inner_line1 = _pad_visual("敕    令", inner_box_w)
    inner_line2 = _pad_visual(f"{glyph_word}  镇  宅", inner_box_w)

    inner = 42
    top_border = "+" + "=" * inner + "+"
    mid_border = "+" + "-" * inner + "+"
    body_lines = [
        top_border,
        "|" + _pad_visual("*  太 虚 赛 博 灵 符  *", inner) + "|",
        top_border,
        "|" + _pad_visual(f"[ {theme['title']} ]", inner) + "|",
        "|" + _pad_visual("+" + "-" * inner_box_w + "+", inner) + "|",
        "|" + _pad_visual("|" + inner_line1 + "|", inner) + "|",
        "|" + _pad_visual("|" + inner_line2 + "|", inner) + "|",
        "|" + _pad_visual("+" + "-" * inner_box_w + "+", inner) + "|",
        "|" + _pad_visual("*  01001101 - 10110010  *", inner) + "|",
        "|" + _pad_visual(mantra_ascii, inner) + "|",
        mid_border,
        "|" + _pad_visual(f"奉符人: {holder} / {gz['day_gz']}日 {gz['shichen_name']}", inner) + "|",
        "|" + _pad_visual(f"CPU {telemetry['cpu_percent']:.0f}% | RAM {telemetry['memory_percent']:.0f}% | NO.{serial}", inner) + "|",
        "|" + _pad_visual(f"印玺:[{theme['seal']}] 急急如律令", inner) + "|",
        top_border,
    ]

    style_key = (comment_style or "python").strip().lower()
    if style_key in ("js", "ts", "java", "go", "rust", "cpp", "c++", "//"):
        ascii_comment = "\n".join(f"// {ln}" for ln in body_lines)
        comment_label = "JS/Go/Rust (//)"
    elif style_key in ("block", "css", "/*"):
        ascii_comment = "/*\n" + "\n".join(f" * {ln}" for ln in body_lines) + "\n */"
        comment_label = "CSS/C Block (/* */)"
    elif style_key in ("plain", "none", "md"):
        ascii_comment = "\n".join(body_lines)
        comment_label = "纯文本 / Markdown"
    else:
        ascii_comment = "\n".join(f"# {ln}" for ln in body_lines)
        comment_label = "Python/Shell (#)"

    return {
        "wish": w_key,
        "available_wishes": list(TALISMAN_THEMES.keys()),
        "title": theme["title"],
        "seal": theme["seal"],
        "mantra": theme["mantra"],
        "glyph": theme["glyph"],
        "palette": theme["palette"],
        "keeper": holder,
        "serial": serial,
        "day_gz": gz["day_gz"],
        "shichen_name": gz["shichen_name"],
        "comment_style": comment_label,
        "ascii_comment": ascii_comment,
        "raw_box": "\n".join(body_lines),
        "telemetry_note": f"CPU {telemetry['cpu_percent']:.1f}% · RAM {telemetry['memory_percent']:.1f}%",
    }


def get_hexagram_index_summary() -> list[dict[str, Any]]:
    """返回完整 64 卦索引列表，供 MCP Resource 与前端速查使用。"""
    items = []
    for (lower, upper), (num, name, grade, classic, cyber, action) in HEXAGRAMS_64.items():
        items.append({
            "number": num,
            "name": name,
            "unicode": chr(0x4DC0 + num - 1),
            "lower": lower,
            "upper": upper,
            "grade": grade,
            "classic_judgment": classic,
            "cyber_interpretation": cyber,
            "action_guide": action,
        })
    items.sort(key=lambda x: x["number"])
    return items


# ---------------------------------------------------------------------------
# 9. 十六类报错驱邪诊断引擎（Bug Demon Exorcism）
# ---------------------------------------------------------------------------

BUG_DEMON_RULES: list[dict[str, Any]] = [
    {
        "id": "oom",
        "pattern": r"cuda out of memory|\boom\b|memoryerror|heap out of memory|alloc.*failed",
        "demon": "显存贪吃蛇 · OOM魔",
        "category": "资源耗尽",
        "severity": "高危红煞",
        "root_cause": "张量批次、缓存或内存对象持续膨胀，触碰了显存或物理内存上限。",
        "steps": [
            "调小 batch_size / max_tokens，或在推理前加 torch.no_grad() / 释放未用引用。",
            "检查是否把大文件、全量查询结果或模型重复加载进循环内存。",
            "关闭占用内存过高的无关标签页或旧进程，再重跑最小复现。",
        ],
        "mantra": "显存留三分余地，模型方能长治久安。",
    },
    {
        "id": "port_busy",
        "pattern": r"eaddrinuse|address already in use|winerror 10048|port.*already",
        "demon": "端口占山王 · 霸口妖",
        "category": "网络/进程",
        "severity": "中危黄煞",
        "root_cause": "上次未退出的旧服务进程或另一工具占用了同一监听端口。",
        "steps": [
            "用 netstat / lsof / Get-NetTCPConnection 查出占用该端口的 PID。",
            "确认是旧残留实例后再结束它，或直接通过 --port 换用空闲端口。",
            "在启动脚本中加入端口检测提示，防止以后静默撞车。",
        ],
        "mantra": "旧魂未散新主难安，先清端口再开坛。",
    },
    {
        "id": "encoding",
        "pattern": r"unicodedecodeerror|unicodeencodeerror|'gbk' codec|utf-8|codec can't",
        "demon": "编码乱码瘴 · 字符煞",
        "category": "编码字符",
        "severity": "中危黄煞",
        "root_cause": "Windows 默认 GBK/CP936 与 UTF-8 文件或标准输出编码不一致。",
        "steps": [
            "所有 open() / read_text() / write_text() 显式传入 encoding='utf-8'。",
            "CLI 入口对 sys.stdout/stderr 调用 reconfigure(encoding='utf-8')。",
            "批处理脚本顶部加上 chcp 65001 >nul 防止中文终端乱码。",
        ],
        "mantra": "天下文字归于 UTF-8，乱码瘴气自然消。",
    },
    {
        "id": "null_ptr",
        "pattern": r"nonetype|nullpointerexception|cannot read propert(y|ies) of (undefined|null)|typeerror:.*null|undefined is not",
        "demon": "空指针幽灵 · 虚无魅",
        "category": "空值边界",
        "severity": "中危黄煞",
        "root_cause": "在上游返回 None / null / undefined 时直接访问了属性、方法或下标。",
        "steps": [
            "沿着报错行回溯那个为 None 的变量是在哪一步丢失或未返回的。",
            "在入口边界显式校验并早返回，使用可选链 (?.) 或默认值兜底。",
            "确认上游函数是否忘记写 return 语句或被异常分支吞掉。",
        ],
        "mantra": "凡入口皆防虚无，空值不再半夜来袭。",
    },
    {
        "id": "missing_module",
        "pattern": r"modulenotfounderror|importerror|cannot find module|no module named",
        "demon": "断链失踪鬼 · 缺包煞",
        "category": "依赖环境",
        "severity": "中危黄煞",
        "root_cause": "依赖未装在当前 Python/Node 解释器环境，或虚拟环境激活错位。",
        "steps": [
            "核对 sys.executable / which python 是否是你安装依赖的同一解释器。",
            "检查本地模块导入路径（工作目录 / sys.path）与文件名大小写拼写。",
            "优先用标准库或按项目说明安装对应依赖后重跑。",
        ],
        "mantra": "环境同源路径清，缺包之鬼无处藏。",
    },
    {
        "id": "bounds",
        "pattern": r"keyerror|indexerror|list index out of range|outofbounds|arrayindexoutofbounds",
        "demon": "越界踏空精 · 悬崖妖",
        "category": "索引边界",
        "severity": "中危黄煞",
        "root_cause": "字典缺少预期键名，或列表/字符串为空及长度不足导致下标越界。",
        "steps": [
            "打印出报错那一刻真实的 dict.keys() 或列表 len()。",
            "改用 dict.get(key, default) 并对空集合加前置长度判断。",
            "检查 <= 与 < 的边界差一错误（off-by-one）。",
        ],
        "mantra": "取键先问在不在，行步必守边界线。",
    },
    {
        "id": "cors",
        "pattern": r"\bcors\b|access-control-allow-origin|blocked by cors|preflight",
        "demon": "跨域结界兽 · 门禁妖",
        "category": "浏览器安全",
        "severity": "中危黄煞",
        "root_cause": "前端页面来源（协议/域名/端口）与后端接口不一致且缺少 CORS 放行头。",
        "steps": [
            "确认是否直接双击了 file:// 打开 HTML；应通过本地 HTTP 服务访问。",
            "同源部署或由后端正确响应 OPTIONS 预检与 Access-Control-Allow-Origin。",
            "检查请求头中是否携带了未在 Allow-Headers 列出的自定义头。",
        ],
        "mantra": "同源则顺，跨域须验通行令牌。",
    },
    {
        "id": "auth_perm",
        "pattern": r"\b401\b|\b403\b|unauthorized|forbidden|permissionerror|eacces|invalid api key",
        "demon": "权限铁门神 · 令牌煞",
        "category": "鉴权/权限",
        "severity": "高危红煞",
        "root_cause": "API Key/Token 失效、未配置，或当前进程缺少目标文件/目录读写权限。",
        "steps": [
            "核对环境变量/本地设置中的密钥是否完整、无多余空格或已过期。",
            "检查目标文件是否被另一程序占用锁定（如 Excel/编辑器/杀软）。",
            "确认鉴权头格式（Bearer <key>）符合接口文档要求。",
        ],
        "mantra": "钥匙对则百门开，切记密钥勿入库。",
    },
    {
        "id": "rate_limit",
        "pattern": r"\b429\b|rate limit|too many requests|quota exceeded|resource_exhausted",
        "demon": "限流雷公 · 频控劫",
        "category": "配额限流",
        "severity": "中危黄煞",
        "root_cause": "短时间并发请求过密或账户配额耗尽，触发服务端限流保护。",
        "steps": [
            "立刻降低并发度，加入指数退避重试（如 1s → 2s → 4s）。",
            "检查代码是否陷入了无间隔死循环重试调用接口。",
            "确认账户剩余额度或切换到备用模型/本地离线模式。",
        ],
        "mantra": "细水长流不惊雷，退避三步路更宽。",
    },
    {
        "id": "timeout",
        "pattern": r"timeout|etimedout|readtimeout|connecttimeout|\b504\b|\b502\b|bad gateway",
        "demon": "断网迷雾妖 · 超时煞",
        "category": "网络超时",
        "severity": "中危黄煞",
        "root_cause": "上游服务响应慢、代理未通、防火墙拦截或目标端口根本未启动。",
        "steps": [
            "先用最小健康检查确认目标地址与端口确实可达。",
            "核对系统代理设置（HTTP_PROXY/HTTPS_PROXY）是否误劫持了本机地址。",
            "给外部请求设置合理超时与清晰的失败提示，勿静默卡死。",
        ],
        "mantra": "雾锁长桥先探灯，连通基线再谈逻辑。",
    },
    {
        "id": "syntax",
        "pattern": r"syntaxerror|indentationerror|unexpected token|unexpected end of json|jsondecodeerror",
        "demon": "括号错位精 · 语法妖",
        "category": "语法/格式",
        "severity": "轻症青煞",
        "root_cause": "少闭合括号/引号、混用缩进，或把 HTML/报错页当 JSON 解析了。",
        "steps": [
            "重点看报错行的上一行末尾是否漏掉逗号、冒号或右括号。",
            "若为 JSON 解析失败，先打印原始响应文本前 200 字符看真实内容。",
            "运行 python -m py_compile 或编辑器格式化一键排查。",
        ],
        "mantra": "一符不苟万象明，看上一行常得真经。",
    },
    {
        "id": "recursion",
        "pattern": r"recursionerror|maximum call stack|stackoverflowerror|stack overflow",
        "demon": "无尽回廊魔 · 死递归",
        "category": "逻辑循环",
        "severity": "高危红煞",
        "root_cause": "递归函数缺少终止条件，或对象引用形成了循环序列化/调用。",
        "steps": [
            "检查递归基线条件是否覆盖了全部边界输入（0、空、负数）。",
            "确认属性 getter/setter 或事件监听是否互相触发形成了环。",
            "必要时将深层递归改写为显式栈迭代，避免栈溢出。",
        ],
        "mantra": "有入必有出，断环方破无尽廊。",
    },
    {
        "id": "concurrency",
        "pattern": r"deadlock|race condition|concurrentmodification|lock timeout|brokenpipe|database is locked",
        "demon": "双龙锁死煞 · 并发魔",
        "category": "并发/锁",
        "severity": "高危红煞",
        "root_cause": "多线程/异步任务竞争同一资源、加锁顺序相反或连接未及时释放。",
        "steps": [
            "检查是否有长耗时 I/O 操作被包裹在锁或事务内部。",
            "统一所有线程的加锁顺序，给锁与数据库连接加上超时。",
            "用最小双线程复现脚本验证竞态，修完补上回归测试。",
        ],
        "mantra": "锁宜短而有序，莫教双龙互噬尾。",
    },
    {
        "id": "file_not_found",
        "pattern": r"filenotfounderror|\benoent\b|no such file or directory|cannot find the path",
        "demon": "路径迷魂阵 · 失踪鬼",
        "category": "路径文件",
        "severity": "轻症青煞",
        "root_cause": "相对路径基准目录不同、文件未提前创建，或路径含空格/反斜杠转义。",
        "steps": [
            "用 Path(__file__).resolve().parent 替代硬编码相对路径。",
            "打印出解析后的绝对路径并核对真实磁盘是否存在该文件。",
            "写入前确保父目录 mkdir(parents=True, exist_ok=True)。",
        ],
        "mantra": "相对易迷绝对明，先验路径再读写。",
    },
    {
        "id": "git_conflict",
        "pattern": r"merge conflict|<<<<<<<|non-fast-forward|unmerged paths|\bconflict\b",
        "demon": "分支裂魂煞 · 冲突妖",
        "category": "版本控制",
        "severity": "中危黄煞",
        "root_cause": "多端同时修改同一段代码，或远端有新提交未先拉取合并。",
        "steps": [
            "先运行 git status 列出全部冲突文件，绝不盲目 git push --force。",
            "逐个打开含 <<<<<<< 标记的文件，确认保留正确逻辑并删除标记。",
            "跑通测试后再 commit，若远端领先则 git pull --rebase 后重推。",
        ],
        "mantra": "强推一时爽，覆水最难收。",
    },
    {
        "id": "sql_err",
        "pattern": r"operationalerror|integrityerror|syntax error at or near|unique constraint|foreign key|sqlite3",
        "demon": "库表锁魂精 · 约束煞",
        "category": "数据库",
        "severity": "高危红煞",
        "root_cause": "表结构未迁移、主键/唯一约束冲突、空字段违规或 SQL 拼接语法错。",
        "steps": [
            "确认目标库路径与迁移版本是否已应用到最新。",
            "检查全部 SQL 使用参数化占位符（? / %s），杜绝字符串直拼。",
            "核对冲突字段约束，必要时使用 upsert 或先查后写。",
        ],
        "mantra": "数据结构先行，库表方能稳如山。",
    },
]

BUG_PRESET_SAMPLES: list[dict[str, str]] = [
    {"label": "显存 OOM", "error": "torch.OutOfMemoryError: CUDA out of memory. Tried to allocate 2.50 GiB"},
    {"label": "端口占用", "error": "OSError: [WinError 10048] Only one usage of each socket address (EADDRINUSE :8792)"},
    {"label": "GBK 乱码", "error": "UnicodeDecodeError: 'gbk' codec can't decode byte 0x80 in position 42"},
    {"label": "空指针", "error": "TypeError: Cannot read properties of undefined (reading 'user_id')"},
    {"label": "CORS 跨域", "error": "Access to fetch at 'http://127.0.0.1:8792/api/status' blocked by CORS policy"},
]


def _detect_language(error_message: str, language: str = "auto") -> str:
    lang = (language or "auto").strip().lower()
    if lang not in ("", "auto"):
        return lang
    low = error_message.lower()
    if any(k in low for k in ("traceback (most recent call last)", "nonetype", "modulenotfounderror", "unicodedecodeerror", "sqlite3")):
        return "python"
    if any(k in low for k in ("typeerror: cannot read properties", "unexpected token", "cors", "enoent", "eaddrinuse")):
        return "javascript/node"
    if any(k in low for k in ("nullpointerexception", "stackoverflowerror", "concurrentmodification")):
        return "java"
    if any(k in low for k in ("merge conflict", "<<<<<<<", "non-fast-forward")):
        return "git"
    if any(k in low for k in ("cuda out of memory", "torch.")):
        return "pytorch/ml"
    return "general"


def exorcise_bug_stacktrace(
    error_message: str,
    language: str = "auto",
    telemetry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """根据真实报错特征匹配 16 类赛博妖魔原型，融合本机实时硬件负载给出驱邪排查清单。"""
    if telemetry is None:
        telemetry = collect_telemetry()

    raw = (error_message or "").strip()
    if not raw:
        return {"ok": False, "error": "请先粘贴一段报错信息或异常栈文本。"}

    detected_lang = _detect_language(raw, language)
    matched_rule = None
    matched_token = ""
    for rule in BUG_DEMON_RULES:
        m = re.search(rule["pattern"], raw, re.I)
        if m:
            matched_rule = rule
            matched_token = m.group(0)
            break

    if matched_rule is None:
        matched_rule = {
            "id": "unknown",
            "demon": "无名玄学怪 · 混沌未知妖",
            "category": "未知异常",
            "severity": "中危黄煞",
            "root_cause": "未命中常见 16 类异常指纹，可能属于业务自定义错误或环境特有现象。",
            "steps": [
                "保留完整报错上下文（入参、命令、版本号、触发步骤），切勿只截最后一行。",
                "搭建最小复现脚本并做二分注释定位，剥离无关业务逻辑。",
                "确认最近一次改动的 git diff，优先排查新增分支与外部依赖。",
            ],
            "mantra": "能复现即能破除，莫被表象乱了道心。",
        }
        matched_token = "未命中预设指纹"

    hw_notes: list[str] = []
    if telemetry["memory_percent"] >= 80:
        hw_notes.append(f"实时内存已占 {telemetry['memory_percent']}%，可能加剧卡顿或 OOM。")
    if telemetry["cpu_percent"] >= 75:
        hw_notes.append(f"实时 CPU 负载高达 {telemetry['cpu_percent']}%，排查超时/并发前请先看资源争抢。")
    if telemetry["disk_percent"] >= 90:
        hw_notes.append(f"实时磁盘已占 {telemetry['disk_percent']}%，谨防写入失败或缓存爆炸。")
    hw_correlation = " ".join(hw_notes) if hw_notes else f"当前硬件状态尚稳（CPU {telemetry['cpu_percent']}% / RAM {telemetry['memory_percent']}%），可排除明显算力窒息。"

    return {
        "ok": True,
        "demon_id": matched_rule["id"],
        "demon_name": matched_rule["demon"],
        "category": matched_rule["category"],
        "severity": matched_rule["severity"],
        "matched_pattern": matched_token,
        "language_detected": detected_lang,
        "root_cause_hint": matched_rule["root_cause"],
        "debug_steps": list(matched_rule["steps"]),
        "hardware_correlation": hw_correlation,
        "calming_mantra": matched_rule["mantra"],
        "error_preview": raw[:280],
        "telemetry_snapshot": {
            "cpu_percent": telemetry["cpu_percent"],
            "memory_percent": telemetry["memory_percent"],
            "disk_percent": telemetry["disk_percent"],
            "iso_time": telemetry["iso_time"],
            "telemetry_source": telemetry["telemetry_source"],
        },
    }


# ---------------------------------------------------------------------------
# 10. 一键发版红绿灯综合体检（Pre-Deploy Composite Audit）
# ---------------------------------------------------------------------------

def evaluate_deploy_readiness(
    service_name: str = "当前项目",
    repo_path: str = ".",
    telemetry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """综合实时硬件天象 + 真实 Git 风水 + 十二时辰择吉 + 六爻卦象，给出 GO / CAUTION / HOLD 结论。"""
    if telemetry is None:
        telemetry = collect_telemetry()

    svc = (service_name or "当前项目").strip()[:40] or "当前项目"
    now = _dt.datetime.now().astimezone()
    git_res = analyze_git_fengshui(repo_path, telemetry=telemetry)
    aus_res = calc_auspicious_moment_and_name("上线发版", telemetry=telemetry)
    hex_res = divine_hexagram(f"发布「{svc}」是否平稳无坑？", telemetry=telemetry)
    tal_res = draw_cyber_talisman("发版平安", keeper=svc[:12], comment_style="python", telemetry=telemetry)

    blockers: list[str] = []
    warnings: list[str] = []
    passed: list[str] = []
    score = 86

    # 1. Git 风水硬检查
    if not git_res.get("ok"):
        warnings.append(f"目录检查未通过：{git_res.get('error')}")
        score -= 10
    elif git_res.get("is_git_repo"):
        wt = git_res["working_tree"]
        cs = git_res["commit_stats"]
        if wt["conflicts"] > 0:
            blockers.append(f"存在 {wt['conflicts']} 个未解决 Git 合并冲突（严禁带冲突上线）")
            score -= 45
        else:
            passed.append("Git 无合并冲突")
        dirty = wt["modified"] + wt["untracked"]
        if dirty >= 5:
            warnings.append(f"工作区有 {dirty} 个未提交变动（建议先提交或 stash 再发版）")
            score -= 12
        elif dirty > 0:
            warnings.append(f"工作区有 {dirty} 个轻量未提交变动，请确认是否纳入本次版本")
            score -= 5
        else:
            passed.append("Git 工作区洁净无残留")
        if cs["panic_ratio"] >= 50:
            warnings.append(f"近 {cs['sampled']} 次提交救火词占比达 {cs['panic_ratio']}%，建议补齐回归测试")
            score -= 10
    else:
        warnings.append("目标目录未初始化 Git 仓库，缺乏版本回退锚点")
        score -= 12

    # 2. 真实硬件天象
    if telemetry["disk_percent"] >= 95:
        blockers.append(f"磁盘占用已达 {telemetry['disk_percent']}%，有写入/日志爆满风险")
        score -= 25
    elif telemetry["disk_percent"] >= 88:
        warnings.append(f"磁盘占用偏高（{telemetry['disk_percent']}%）")
        score -= 8
    else:
        passed.append(f"磁盘空间充足（剩余 {telemetry['disk_free_gb']} GB）")

    if telemetry["cpu_percent"] >= 85:
        warnings.append(f"CPU 负载偏热（{telemetry['cpu_percent']}%），建议等高峰过去再构建发布")
        score -= 12
    else:
        passed.append(f"CPU 负载可控（{telemetry['cpu_percent']}%）")

    if telemetry["memory_percent"] >= 90:
        warnings.append(f"内存水位告急（{telemetry['memory_percent']}%），谨防构建 OOM")
        score -= 12
    else:
        passed.append(f"内存水位健康（{telemetry['memory_percent']}%）")

    # 3. 时令与十二时辰
    cur_slot = next((s for s in aus_res["timeline"] if s["is_current"]), aus_res["best_window"])
    if now.weekday() == 4 and now.hour >= 15:
        warnings.append("当下正值周五下午敏感时段，无灰度/回滚开关建议延至周一")
        score -= 12
    if cur_slot["level"] == "凶":
        warnings.append(f"当前「{cur_slot['shichen']}」发版吉分偏低（{cur_slot['score']}分），更宜在「{aus_res['best_window']['shichen']}」({aus_res['best_window']['range']}) 发布")
        score -= 8
    else:
        passed.append(f"当前「{cur_slot['shichen']}」适合发布节奏（{cur_slot['score']}分 · {cur_slot['level']}）")

    # 4. 卦象辅助（轻量修正，不压倒真实工程阻塞项）
    hex_grade = hex_res["primary"]["grade"]
    if "凶" in hex_grade:
        warnings.append(f"占得警醒卦「{hex_res['primary']['name']}」，请双倍复核回滚方案与监控")
        score -= 6
    else:
        passed.append(f"卦象加持：第 {hex_res['primary']['number']} 卦「{hex_res['primary']['name']}」（{hex_grade}）")

    score = max(5, min(99, score))
    if blockers or score < 48:
        verdict_code = "HOLD"
        verdict_label = "红灯封板 · 强烈建议暂缓"
    elif warnings or score < 76:
        verdict_code = "CAUTION"
        verdict_label = "黄灯灰度 · 谨慎观察"
    else:
        verdict_code = "GO"
        verdict_label = "绿灯放行 · 顺滑上线"

    return {
        "ok": True,
        "service_name": svc,
        "repo_path": git_res.get("path", repo_path),
        "readiness_score": score,
        "verdict_code": verdict_code,
        "verdict_label": verdict_label,
        "blockers": blockers,
        "warnings": warnings,
        "passed_checks": passed,
        "best_window": aus_res["best_window"],
        "current_window": cur_slot,
        "hexagram_summary": {
            "number": hex_res["primary"]["number"],
            "name": hex_res["primary"]["name"],
            "grade": hex_grade,
            "action_guide": hex_res["primary"]["action_guide"],
        },
        "git_summary": {
            "is_git_repo": git_res.get("is_git_repo", False),
            "branch": git_res.get("branch"),
            "fengshui_score": git_res.get("fengshui_score"),
            "aura_title": git_res.get("aura_title"),
        },
        "release_talisman": tal_res,
        "telemetry_snapshot": {
            "cpu_percent": telemetry["cpu_percent"],
            "memory_percent": telemetry["memory_percent"],
            "disk_percent": telemetry["disk_percent"],
            "iso_time": telemetry["iso_time"],
            "telemetry_source": telemetry["telemetry_source"],
        },
    }
