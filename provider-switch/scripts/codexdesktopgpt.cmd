@echo off
setlocal
if defined CODEX_HOME (set "XCODEX_HOME=%CODEX_HOME%") else (set "XCODEX_HOME=%USERPROFILE%\.codex")
if /I "%~1"=="--dry-run" (
  powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%XCODEX_HOME%\provider-switch\windows\codex-desktop-switch.ps1" openai -DryRun
) else (
  powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%XCODEX_HOME%\provider-switch\windows\codex-desktop-switch.ps1" openai %*
)
exit /b %ERRORLEVEL%
