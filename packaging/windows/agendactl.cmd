@echo off
rem Agenda Insistente pela linha de comando (e servidor MCP: "agendactl mcp").
rem Fica na pasta do programa; chama o próprio executável com "ctl".
"%~dp0AgendaInsistente.exe" ctl %*
exit /b %ERRORLEVEL%
