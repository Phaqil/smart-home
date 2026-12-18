@echo off
setlocal
title Smart Home - Raspberry Pi emulator
set "DIR=%~dp0"
set "PORT=8080"
set "TAG=qemu-demo-v2"
set "BASE=https://github.com/Phaqil/smart-home/releases/download/%TAG%"
set "PF=%ProgramFiles%"
set "PF86=%ProgramFiles(x86)%"

rem ---------------------------------------------------------------- already up?
call :health
if not errorlevel 1 goto open

rem ---------------------------------------------------------------- find qemu
set "QEMU="
if exist "%DIR%qemu\qemu-system-aarch64.exe" set "QEMU=%DIR%qemu\qemu-system-aarch64.exe"
if not defined QEMU if defined QEMU_EXE if exist "%QEMU_EXE%" set "QEMU=%QEMU_EXE%"
if not defined QEMU for %%I in (qemu-system-aarch64.exe) do if exist "%%~$PATH:I" set "QEMU=%%~$PATH:I"
if not defined QEMU if exist "%PF%\qemu\qemu-system-aarch64.exe" set "QEMU=%PF%\qemu\qemu-system-aarch64.exe"
if not defined QEMU if exist "%PF86%\qemu\qemu-system-aarch64.exe" set "QEMU=%PF86%\qemu\qemu-system-aarch64.exe"
if defined QEMU goto have_qemu

echo.
echo QEMU is not installed.
echo   1. Download it: https://www.qemu.org/download/#windows
echo   2. Or unpack the portable build into: "%DIR%qemu"
echo      so that "%DIR%qemu\qemu-system-aarch64.exe" exists.
echo.
pause
exit /b 1
:have_qemu

rem ---------------------------------------------------------------- image files
call :need kernel8.img
if errorlevel 1 exit /b 1
call :need bcm2710-rpi-3-b.dtb
if errorlevel 1 exit /b 1
call :need app-initramfs.cpio.gz
if errorlevel 1 exit /b 1

rem ---------------------------------------------------------------- start
tasklist /FI "IMAGENAME eq qemu-system-aarch64.exe" 2>nul | find /I "qemu-system-aarch64.exe" >nul
if not errorlevel 1 (
  echo Emulator is already running, waiting for the API ...
  goto wait
)

echo Starting Raspberry Pi OS (arm64) in QEMU ...
rem /D and relative file names: the repo path itself may contain non-ASCII characters.
start "Smart Home QEMU" /min /D "%DIR%" "%QEMU%" -M raspi3b -m 1024 ^
  -kernel kernel8.img -dtb bcm2710-rpi-3-b.dtb ^
  -initrd app-initramfs.cpio.gz ^
  -netdev user,id=net0,hostfwd=tcp:127.0.0.1:%PORT%-:8000 -device usb-net,netdev=net0 ^
  -append "console=ttyAMA1,115200 rdinit=/init" ^
  -serial "file:qemu.log" -display none

:wait
echo Waiting for the web interface (first start 20-60 seconds) ...
set /a tries=0
:loop
ping -n 3 127.0.0.1 >nul
call :health
if not errorlevel 1 goto open
set /a tries+=1
if %tries% lss 180 goto loop
echo.
echo The API did not answer in 6 minutes.
echo See the guest console log: "%DIR%qemu.log"
pause
exit /b 1

:open
start "" "http://127.0.0.1:%PORT%/"
echo Ready: http://127.0.0.1:%PORT%/
echo To stop the emulator run stop-smart-home.bat
ping -n 4 127.0.0.1 >nul
exit /b 0

rem ---------------------------------------------------------------- helpers
:health
curl.exe -s -f --max-time 3 "http://127.0.0.1:%PORT%/api/health" 2>nul | findstr /C:"\"status\":\"ok\"" >nul
exit /b %errorlevel%

:need
if exist "%DIR%%~1" exit /b 0
echo Downloading %~1 ...
curl.exe -L -f --retry 3 -o "%DIR%%~1" "%BASE%/%~1"
if errorlevel 1 (
  echo Failed to download %~1
  echo Check the internet connection or copy the file next to this .bat manually.
  if exist "%DIR%%~1" del "%DIR%%~1"
  pause
  exit /b 1
)
exit /b 0
