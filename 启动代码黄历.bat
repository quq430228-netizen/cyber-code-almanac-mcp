@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 赛博赛半仙 · 太虚代码黄历 MCP v2.0
echo.
echo   正在启动「赛博赛半仙 · 太虚代码黄历」Web HUD 与 Streamable HTTP MCP...
echo   请在浏览器访问: http://127.0.0.1:8792
echo   HTTP MCP 端点 : http://127.0.0.1:8792/mcp
echo.
python server.py
pause
