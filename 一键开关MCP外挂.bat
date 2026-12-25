@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 赛博赛半仙 · MCP 总开关
echo.
echo === 当前 Antigravity MCP 外挂状态 ===
python install_mcp.py --status
echo.
echo [1] 开启/挂载 cyber-code-almanac（自动备份原配置）
echo [2] 关闭/卸载 cyber-code-almanac（自动备份原配置）
echo [3] 查看主流客户端接入配置 JSON
echo [0] 退出
echo.
set /p CHOICE=请输入数字并回车: 
if "%CHOICE%"=="1" (
  python install_mcp.py --install
) else if "%CHOICE%"=="2" (
  python install_mcp.py --uninstall
) else if "%CHOICE%"=="3" (
  python install_mcp.py --print-configs
) else (
  echo 已退出。
)
echo.
pause
