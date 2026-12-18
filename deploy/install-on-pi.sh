#!/usr/bin/env bash
# Установка «Умного дома» на настоящий Raspberry Pi (Raspberry Pi OS / Debian).
#
# Скрипт создаёт .venv в каталоге проекта, ставит зависимости из requirements.txt
# и (если не указан --no-service) заводит службу systemd smart-home.service,
# которая поднимает API на 0.0.0.0:8000 и перезапускает его при сбоях.
#
# Запуск на Raspberry Pi из корня склонированного репозитория:
#     sudo bash deploy/install-on-pi.sh
#
# Повторный запуск безопасен: обновляет зависимости и перезапускает службу.

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/.." && pwd)"
VENV="$PROJECT_DIR/.venv"
HOST="0.0.0.0"
PORT="8000"
SERVICE=1
RUN_USER="${SUDO_USER:-$(id -un)}"
UNIT_NAME="smart-home.service"
UNIT_PATH="/etc/systemd/system/$UNIT_NAME"
TEMPLATE="$PROJECT_DIR/deploy/smart-home.service.template"

usage() {
  cat <<EOF
Установка «Умного дома» на Raspberry Pi (aarch64/armhf, Raspberry Pi OS).

Использование: sudo bash $(basename "$0") [--port N] [--host ADDR] [--no-service]

  --port N       порт API (по умолчанию 8000)
  --host ADDR    адрес прослушивания (по умолчанию 0.0.0.0 — вся сеть)
  --no-service   только создать .venv и поставить зависимости, без systemd
  -h, --help     эта справка

После установки API будет доступно по адресу http://<IP-платы>:<PORT>/,
проверка: curl http://127.0.0.1:<PORT>/api/health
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
    --host)
      [ $# -ge 2 ] || { echo "Ошибка: --host требует адрес" >&2; exit 2; }
      HOST="$2"
      shift 2
      ;;
    --host=*)
      HOST="${1#*=}"
      shift
      ;;
    --no-service)
      SERVICE=0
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
  ''|*[!0-9]*) echo "Ошибка: порт должен быть числом, а не '$PORT'" >&2; exit 2 ;;
esac
if [ "$PORT" -lt 1 ] || [ "$PORT" -gt 65535 ]; then
  echo "Ошибка: порт вне диапазона 1..65535" >&2
  exit 2
fi

if [ ! -f "$PROJECT_DIR/app/main.py" ] || [ ! -f "$PROJECT_DIR/requirements.txt" ]; then
  echo "Ошибка: $PROJECT_DIR не похож на репозиторий smart-home" >&2
  exit 1
fi

case "$(uname -s)" in
  Linux) ;;
  *)
    echo "Ошибка: скрипт рассчитан на Linux (Raspberry Pi OS). Для QEMU и Windows смотрите emulator/README.md." >&2
    exit 1
    ;;
esac

ARCH="$(uname -m)"
case "$ARCH" in
  aarch64|arm64) ;;
  armv7l|armv6l)
    echo "Внимание: $ARCH (32 бита). Готовые wheel могут быть не для всех пакетов;"
    echo "надёжнее 64-битная Raspberry Pi OS (aarch64)."
    ;;
  *)
    echo "Внимание: архитектура $ARCH — это не Raspberry Pi, но установка продолжится."
    ;;
esac

if ! command -v python3 >/dev/null 2>&1; then
  echo "Ошибка: нет python3. На Raspberry Pi OS выполните: sudo apt-get update && sudo apt-get install -y python3 python3-venv" >&2
  exit 1
fi

if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "Ошибка: нужен Python 3.10 или новее, а установлен $(python3 -V 2>&1)." >&2
  echo "На старых выпусках Raspberry Pi OS обновите систему до Bookworm/Trixie." >&2
  exit 1
fi

SUDO=""
if [ "$(id -u)" -ne 0 ]; then
  if [ "$SERVICE" -eq 1 ]; then
    echo "Ошибка: для установки службы нужен root. Запустите: sudo bash deploy/install-on-pi.sh" >&2
    exit 1
  fi
  if command -v sudo >/dev/null 2>&1; then
    SUDO="sudo"
  fi
fi

# python3-venv в Raspberry Pi OS не всегда стоит по умолчанию.
if ! python3 -c 'import venv, ensurepip' >/dev/null 2>&1; then
  if command -v apt-get >/dev/null 2>&1; then
    echo "Установка python3-venv через apt-get ..."
    $SUDO apt-get update
    $SUDO apt-get install -y python3-venv
  else
    echo "Ошибка: в Python нет модуля venv/ensurepip, а apt-get недоступен. Поставьте python3-venv вручную." >&2
    exit 1
  fi
fi

echo "== 1/3 Виртуальное окружение: $VENV"
if [ ! -x "$VENV/bin/python" ]; then
  python3 -m venv "$VENV"
fi

echo "== 2/3 Зависимости из requirements.txt"
"$VENV/bin/python" -m pip install --disable-pip-version-check -q -r "$PROJECT_DIR/requirements.txt"

if [ "$(id -u)" -eq 0 ] && [ -n "${SUDO_USER:-}" ] && [ "$SUDO_USER" != "root" ]; then
  RUN_GROUP="$(id -gn "$RUN_USER")"
  chown -R "$RUN_USER:$RUN_GROUP" "$VENV" "$PROJECT_DIR/data" 2>/dev/null || true
else
  RUN_GROUP="$(id -gn "$RUN_USER")"
fi

if [ "$SERVICE" -eq 0 ]; then
  echo "== Готово (без службы). Запуск вручную:"
  echo "   cd \"$PROJECT_DIR\" && \"$VENV/bin/python\" -m uvicorn app.main:app --host $HOST --port $PORT"
  exit 0
fi

if [ ! -d /run/systemd/system ] || ! command -v systemctl >/dev/null 2>&1; then
  echo "Внимание: systemd недоступен. Зависимости установлены, но службу создать нельзя." >&2
  echo "Запуск вручную: cd \"$PROJECT_DIR\" && \"$VENV/bin/python\" -m uvicorn app.main:app --host $HOST --port $PORT" >&2
  exit 1
fi

echo "== 3/3 Служба systemd: $UNIT_NAME"
TMP_UNIT="$(mktemp)"
trap 'rm -f "$TMP_UNIT"' EXIT

sed \
  -e "s|@PROJECT_DIR@|$PROJECT_DIR|g" \
  -e "s|@VENV@|$VENV|g" \
  -e "s|@USER@|$RUN_USER|g" \
  -e "s|@GROUP@|$RUN_GROUP|g" \
  -e "s|@HOST@|$HOST|g" \
  -e "s|@PORT@|$PORT|g" \
  "$TEMPLATE" > "$TMP_UNIT"

$SUDO install -m 644 "$TMP_UNIT" "$UNIT_PATH"
$SUDO systemctl daemon-reload
$SUDO systemctl enable "$UNIT_NAME" >/dev/null
$SUDO systemctl restart "$UNIT_NAME"

if [ "$HOST" = "0.0.0.0" ] || [ "$HOST" = "::" ]; then
  CHECK_HOST="127.0.0.1"
else
  CHECK_HOST="$HOST"
fi

echo "Жду ответа API на http://$CHECK_HOST:$PORT/api/health ..."
ok=0
i=0
while [ "$i" -lt 20 ]; do
  if "$VENV/bin/python" - "$CHECK_HOST" "$PORT" <<'PY' >/dev/null 2>&1
import json
import sys
import urllib.request

host, port = sys.argv[1], sys.argv[2]
with urllib.request.urlopen(f"http://{host}:{port}/api/health", timeout=2) as response:
    data = json.load(response)
raise SystemExit(0 if data.get("status") == "ok" else 1)
PY
  then
    ok=1
    break
  fi
  sleep 1
  i=$((i + 1))
done

if [ "$ok" -ne 1 ]; then
  echo "Служба не ответила за 20 секунд. Посмотрите журнал: sudo journalctl -u $UNIT_NAME -n 50 --no-pager" >&2
  exit 1
fi

echo
echo "Готово: API работает."
PI_IP="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
if [ -n "$PI_IP" ]; then
  echo "  Страница и API: http://$PI_IP:$PORT/"
else
  echo "  Страница и API: http://<IP-платы>:$PORT/"
fi
echo "  Проверка:       curl http://127.0.0.1:$PORT/api/health"
echo "  Журнал:         sudo journalctl -u $UNIT_NAME -f"
echo "  Автозапуск:     включён (systemctl is-enabled $UNIT_NAME)"
echo "  Обновление:     cd \"$PROJECT_DIR\" && git pull && sudo bash deploy/install-on-pi.sh"
