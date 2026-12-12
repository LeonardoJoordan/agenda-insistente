@echo off
rem Agenda pela linha de comando (e servidor MCP: "agendactl mcp").
set "DIR=%~dp0"
set "PY=%DIR%.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
set "PYTHONPATH=%DIR%;%PYTHONPATH%"
"%PY%" -m agenda.cli %*
