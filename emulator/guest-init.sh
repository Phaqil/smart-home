#!/bin/busybox sh
# /init внутри app-initramfs.cpio.gz: запускается ядром как PID 1.
# Монтирует псевдофайловые системы, поднимает сеть QEMU (usb-net),
# прогоняет тесты, запускает uvicorn и следит, чтобы сервер был жив.

/bin/busybox --install -s /bin
mount -t proc proc /proc 2>/dev/null
mount -t sysfs sys /sys 2>/dev/null
mount -t devtmpfs dev /dev 2>/dev/null
mount -t tmpfs tmpfs /tmp 2>/dev/null
mknod -m 622 /dev/console c 5 1 2>/dev/null

export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
export LD_LIBRARY_PATH=/usr/lib/aarch64-linux-gnu
export HOME=/root
export PYTHONDONTWRITEBYTECODE=1

echo "=== SMART HOME: RASPBERRY PI IN QEMU ==="
echo "arch: $(uname -m)"
echo "model: $(cat /proc/device-tree/model 2>/dev/null)"
/usr/bin/python3 -V
/usr/bin/python3 -c "import fastapi, uvicorn; print('fastapi', fastapi.__version__, 'uvicorn', uvicorn.__version__)" || echo "IMPORT FAILED"

echo "=== NETWORK ==="
ip link set lo up 2>/dev/null
insmod /opt/mods/cdc_ether.ko 2>/dev/null || echo "insmod cdc_ether: skipped"
insmod /opt/mods/rndis_host.ko 2>/dev/null || echo "insmod rndis_host: skipped"

IFACE=""
i=0
while [ "$i" -lt 20 ]; do
  for path in /sys/class/net/*; do
    name=$(basename "$path")
    [ "$name" = "lo" ] && continue
    IFACE="$name"
  done
  [ -n "$IFACE" ] && break
  i=$((i + 1))
  sleep 1
done
echo "iface=$IFACE"
if [ -n "$IFACE" ]; then
  ip link set "$IFACE" up
  ip addr add 10.0.2.15/24 dev "$IFACE" 2>/dev/null
  ip route add default via 10.0.2.2 2>/dev/null
  ip addr show "$IFACE"
fi

cd /root/proj || exit 1

echo "=== TESTS ==="
/usr/bin/python3 -m pytest -q -p no:cacheprovider tests >/tmp/pytest.log 2>&1
PYTEST_RC=$?
echo "pytest_rc=$PYTEST_RC"
tail -n 5 /tmp/pytest.log

echo "=== SERVER ==="
# Каждая загрузка начинается с исходных состояний из devices.json.
rm -f /root/proj/data/state.json

start_server() {
  /usr/bin/python3 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 >/tmp/uv.log 2>&1 &
  UV_PID=$!

  i=0
  while [ "$i" -lt 90 ]; do
    if /usr/bin/python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2).read()" >/dev/null 2>&1; then
      break
    fi
    kill -0 "$UV_PID" 2>/dev/null || break
    i=$((i + 1))
    sleep 1
  done

  cat /tmp/uv.log
  if /usr/bin/python3 -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2).read().decode())"; then
    echo "=== READY: http://127.0.0.1:8000/ ==="
  else
    echo "=== SERVER FAILED ==="
  fi
}

start_server
while true; do
  sleep 30
  if ! kill -0 "$UV_PID" 2>/dev/null; then
    wait "$UV_PID" 2>/dev/null
    echo "=== SERVER EXITED, RESTARTING ==="
    start_server
  fi
done
