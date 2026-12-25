@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0corrige_configuracao_xml.ps1" %*
pause
