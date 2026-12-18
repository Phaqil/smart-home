#!/usr/bin/env bash
# Запуск демо «Умный дом» в QEMU (Raspberry Pi 3B, arm64) на Linux/macOS/Windows (Git Bash).
# Windows-пользователям проще дважды щёлкнуть по start-smart-home.bat.

set -u

DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
PORT="${PORT:-8080}"
TAG="${TAG:-qemu-demo-v2}"
BASE="https://github.com/Phaqil/smart-home/releases/download/$TAG"
OPEN_BROWSER=1
REBUILD=0

usage() {
  cat <<EOF
Запуск умного дома в QEMU (Raspberry Pi 3, arm64).

Использование: $(basename "$0") [--port N] [--no-browser] [--rebuild]

  --port N       локальный порт (по умолчанию 8080)
  --no-browser   не открывать браузер
  --rebuild      пересобрать app-initramfs.cpio.gz из текущего кода проекта
                 (нужен python3; ядро и гостевые пакеты берутся из образа)
  -h, --help     эта справка

QEMU ищется так: \$QEMU_EXE, рядом в emulator/qemu/, затем в PATH.
Недостающие kernel8.img, bcm2710-rpi-3-b.dtb и app-initramfs.cpio.gz
скачиваются из раздела Releases.
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --port)
      [ $# -ge 2 ] || { echo "Ошибка: --port требует число" >&2; exit 2; }
      PORT="$2"
      shift 2
      ;;
    --port=*)
      PORT="${1#*=}"
      shift
      ;;
    --no-browser)
      OPEN_BROWSER=0
      shift
      ;;
    --rebuild)
      REBUILD=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Неизвестный параметр: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

case "$PORT" in
  ''|*[!0-9]*)
    echo "Ошибка: порт должен быть числом, а не '$PORT'" >&2
    exit 2
    ;;
esac

IS_WINDOWS=0
case "$(uname -s 2>/dev/null)" in
  MINGW*|MSYS*|CYGWIN*) IS_WINDOWS=1 ;;
esac

# ---------------------------------------------------------------- helpers
have() {
  command -v "$1" >/dev/null 2>&1
}

find_python() {
  if have python3; then
    echo python3
  elif have python; then
    echo python
  else
    echo ""
  fi
}

# Путь, который поймёт нативный qemu-system-aarch64.exe из Git Bash.
qemu_path() {
  if [ "$IS_WINDOWS" = 1 ] && have cygpath; then
    cygpath -w "$1"
  else
    echo "$1"
  fi
}

health_ok() {
  local body
  if have curl; then
    body="$(curl -fsS --max-time 3 "http://127.0.0.1:$PORT/api/health" 2>/dev/null)" || return 1
  elif have wget; then
    body="$(wget -q -T 3 -O - "http://127.0.0.1:$PORT/api/health" 2>/dev/null)" || return 1
  elif [ -n "$PYTHON" ]; then
    body="$("$PYTHON" -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:$PORT/api/health', timeout=3).read().decode())" 2>/dev/null)" || return 1
  else
    return 1
  fi
  printf '%s' "$body" | grep -q '"status"[[:space:]]*:[[:space:]]*"ok"'
}

download() {
  local url="$1" dest="$2"
  if have curl; then
    curl -fL --retry 3 --connect-timeout 15 -o "$dest.part" "$url" || return 1
  elif have wget; then
    wget -T 20 -O "$dest.part" "$url" || return 1
  else
    echo "Нужен curl или wget, чтобы скачать $dest" >&2
    return 1
  fi
  mv "$dest.part" "$dest"
}

open_browser() {
  local url="$1"
  if [ "$OPEN_BROWSER" != 1 ]; then
    return 0
  fi
  if [ "$IS_WINDOWS" = 1 ]; then
    cmd.exe /c start "" "$url" >/dev/null 2>&1 || true
  elif have xdg-open; then
    xdg-open "$url" >/dev/null 2>&1 &
  elif have open; then
    open "$url" >/dev/null 2>&1 &
  fi
}

# ---------------------------------------------------------------- python / rebuild
PYTHON="$(find_python)"
if [ "$REBUILD" = 1 ]; then
  if [ -z "$PYTHON" ]; then
    echo "Ошибка: для --rebuild нужен python3 (или python) в PATH" >&2
    exit 1
  fi
  echo "Пересборка app-initramfs.cpio.gz из текущего кода проекта ..."
  "$PYTHON" "$DIR/update-initramfs.py" || exit 1
fi

# ---------------------------------------------------------------- already running?
if health_ok; then
  echo "Умный дом уже запущен: http://127.0.0.1:$PORT/"
  open_browser "http://127.0.0.1:$PORT/"
  exit 0
fi

# ---------------------------------------------------------------- find QEMU
QEMU=""
if [ -n "${QEMU_EXE:-}" ] && [ -x "$QEMU_EXE" ]; then
  QEMU="$QEMU_EXE"
fi
if [ -z "$QEMU" ]; then
  for candidate in "$DIR/qemu/qemu-system-aarch64.exe" "$DIR/qemu/qemu-system-aarch64"; do
    if [ -x "$candidate" ]; then
      QEMU="$candidate"
      break
    fi
  done
fi
if [ -z "$QEMU" ] && have qemu-system-aarch64; then
  QEMU="$(command -v qemu-system-aarch64)"
fi
if [ -z "$QEMU" ]; then
  for candidate in \
    "/c/Program Files/qemu/qemu-system-aarch64.exe" \
    "/c/Program Files (x86)/qemu/qemu-system-aarch64.exe" \
    "/opt/homebrew/bin/qemu-system-aarch64" \
    "/usr/local/bin/qemu-system-aarch64"; do
    if [ -x "$candidate" ]; then
      QEMU="$candidate"
      break
    fi
  done
fi
if [ -z "$QEMU" ]; then
  cat >&2 <<'EOF'
QEMU не найден.

  1. Установите QEMU: https://www.qemu.org/download/
     (Linux: sudo apt install qemu-system-arm, macOS: brew install qemu,
      Windows: https://www.qemu.org/download/#windows)
  2. Либо распакуйте портативную сборку в emulator/qemu/ так, чтобы
     существовал emulator/qemu/qemu-system-aarch64.exe (или .../qemu-system-aarch64).
  3. Либо укажите полный путь в переменной QEMU_EXE.
EOF
  exit 1
fi

# ---------------------------------------------------------------- images
need_file() {
  local name="$1"
  if [ -s "$DIR/$name" ]; then
    return 0
  fi
  echo "Скачивание $name из Releases ($TAG) ..."
  if ! download "$BASE/$name" "$DIR/$name"; then
    rm -f "$DIR/$name" "$DIR/$name.part"
    echo "Не удалось скачать $name. Проверьте интернет или положите файл в $DIR вручную." >&2
    exit 1
  fi
}

need_file kernel8.img
need_file bcm2710-rpi-3-b.dtb
need_file app-initramfs.cpio.gz

# ---------------------------------------------------------------- already running QEMU?
if [ -f "$DIR/qemu.pid" ]; then
  OLD_PID="$(cat "$DIR/qemu.pid" 2>/dev/null || true)"
  if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
    echo "Эмулятор уже запущен (pid $OLD_PID), жду ответа API ..."
  fi
fi

# ---------------------------------------------------------------- start
KERNEL="$(qemu_path "$DIR/kernel8.img")"
DTB="$(qemu_path "$DIR/bcm2710-rpi-3-b.dtb")"
INITRD="$(qemu_path "$DIR/app-initramfs.cpio.gz")"
SERIAL="file:$(qemu_path "$DIR/qemu.log")"

echo "Запуск Raspberry Pi OS (arm64) в QEMU ..."
echo "Лог гостя: $DIR/qemu.log"

if [ "$IS_WINDOWS" = 1 ]; then
  # На Windows qemu.exe получает только ASCII-аргументы и открывает файлы
  # относительно emulator/: так путь к репозиторию может содержать кириллицу.
  (
    cd "$DIR" || exit 1
    nohup "$QEMU" -M raspi3b -m 1024 \
      -kernel kernel8.img -dtb bcm2710-rpi-3-b.dtb -initrd app-initramfs.cpio.gz \
      -netdev "user,id=net0,hostfwd=tcp:127.0.0.1:$PORT-:8000" -device usb-net,netdev=net0 \
      -append "console=ttyAMA1,115200 rdinit=/init" \
      -serial "file:qemu.log" -display none >/dev/null 2>&1 &
    echo $! > "$DIR/qemu.pid"
  )
else
  nohup "$QEMU" -M raspi3b -m 1024 \
    -kernel "$KERNEL" -dtb "$DTB" -initrd "$INITRD" \
    -netdev "user,id=net0,hostfwd=tcp:127.0.0.1:$PORT-:8000" -device usb-net,netdev=net0 \
    -append "console=ttyAMA1,115200 rdinit=/init" \
    -serial "$SERIAL" -display none >/dev/null 2>&1 &
  echo $! > "$DIR/qemu.pid"
fi
QEMU_PID="$(cat "$DIR/qemu.pid")"

# ---------------------------------------------------------------- wait
echo "Жду ответа API (первый запуск 30-120 секунд: загрузка гостя и pytest внутри) ..."
tries=0
while [ "$tries" -lt 240 ]; do
  if health_ok; then
    URL="http://127.0.0.1:$PORT/"
    echo "Готово: $URL"
    echo "Остановить эмулятор: $(dirname "$0")/stop-smart-home.sh"
    open_browser "$URL"
    exit 0
  fi
  if ! kill -0 "$QEMU_PID" 2>/dev/null; then
    # Процесс мог остаться под другим pid (например, qemu запущен не из этого скрипта).
    if [ "$tries" -gt 2 ]; then
      echo "QEMU завершился, не дождавшись API. Хвост $DIR/qemu.log:" >&2
      tail -n 20 "$DIR/qemu.log" 2>/dev/null >&2 || true
      rm -f "$DIR/qemu.pid"
      exit 1
    fi
  fi
  tries=$((tries + 1))
  if [ $((tries % 15)) -eq 0 ]; then
    echo "  ... ещё жду ($((tries * 2)) с)"
  fi
  sleep 2
done

echo "API не ответил за 8 минут. Смотрите консоль гостя: $DIR/qemu.log" >&2
tail -n 25 "$DIR/qemu.log" 2>/dev/null >&2 || true
exit 1
