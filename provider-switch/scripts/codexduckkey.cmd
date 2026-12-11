@echo off
setlocal
if defined CODEX_HOME (set "XCODEX_HOME=%CODEX_HOME%") else (set "XCODEX_HOME=%USERPROFILE%\.codex")
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%XCODEX_HOME%\provider-switch\windows\set-duckcoding-key.ps1"
exit /b %ERRORLEVEL%
