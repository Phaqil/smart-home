#!/usr/bin/env bash
# Остановка эмулятора, запущенного start-smart-home.sh (Linux/macOS/Git Bash).

set -u

DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
PIDFILE="$DIR/qemu.pid"
IS_WINDOWS=0
case "$(uname -s 2>/dev/null)" in
  MINGW*|MSYS*|CYGWIN*) IS_WINDOWS=1 ;;
esac

stopped=0

if [ -f "$PIDFILE" ]; then
  PID="$(cat "$PIDFILE" 2>/dev/null || true)"
  if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
    kill "$PID" 2>/dev/null || true
    i=0
    while [ "$i" -lt 10 ] && kill -0 "$PID" 2>/dev/null; do
      sleep 1
      i=$((i + 1))
    done
    if kill -0 "$PID" 2>/dev/null; then
      kill -9 "$PID" 2>/dev/null || true
    fi
    stopped=1
  fi
  rm -f "$PIDFILE"
fi

if [ "$stopped" -eq 0 ] && [ "$IS_WINDOWS" = 0 ]; then
  if command -v pkill >/dev/null 2>&1; then
    if pkill -f "qemu-system-aarch64.*app-initramfs.cpio.gz" 2>/dev/null; then
      stopped=1
    fi
  fi
fi

if [ "$stopped" -eq 0 ] && [ "$IS_WINDOWS" = 1 ] && command -v taskkill >/dev/null 2>&1; then
  if tasklist 2>/dev/null | grep -qi "qemu-system-aarch64.exe"; then
    taskkill //IM qemu-system-aarch64.exe //F >/dev/null 2>&1 && stopped=1
  fi
fi

if [ "$stopped" -eq 1 ]; then
  echo "Эмулятор остановлен."
else
  echo "Эмулятор не запущен."
fi
exit 0
