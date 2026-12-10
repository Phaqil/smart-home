@echo off
setlocal
taskkill /IM qemu-system-aarch64.exe /F >nul 2>&1
if errorlevel 1 (
  echo Emulator is not running.
) else (
  echo Emulator stopped.
)
ping -n 3 127.0.0.1 >nul
exit /b 0
