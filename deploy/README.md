# Установка на настоящий Raspberry Pi

Проект — обычный Python-сервер (FastAPI + Uvicorn), железа он не требует,
поэтому на реальной Raspberry Pi ставится как обычное приложение Raspberry Pi
OS. Эмулятор для проверки необязателен: те же файлы, что проверяются в QEMU
(`emulator/`), работают и на плате.

## Что нужно

- Raspberry Pi 3/4/5 (рекомендуется 64-битная Raspberry Pi OS Lite, arm64);
- сеть и доступ по SSH (или монитор с клавиатурой);
- Python 3.10 или новее — в Raspberry Pi OS Bookworm (3.11) и Trixie (3.13)
  уже есть.

## Установка

Записать Raspberry Pi OS на SD-карту (Raspberry Pi Imager), загрузиться,
зайти по SSH и выполнить:

```bash
git clone https://github.com/Phaqil/smart-home.git
cd smart-home
sudo bash deploy/install-on-pi.sh
```

Скрипт:

1. проверяет Linux, архитектуру и версию Python;
2. при необходимости доставляет `python3-venv` через `apt-get`;
3. создаёт `.venv` в каталоге проекта и ставит `requirements.txt`;
4. создаёт службу systemd `smart-home.service` (из
   `deploy/smart-home.service.template`) с автозапуском;
5. запускает её и ждёт ответа `/api/health`.

После этого страница доступна с любого устройства в сети:

```
http://<IP-платы>:8000/
```

IP плата печатает сама в конце установки.

## Параметры

```bash
sudo bash deploy/install-on-pi.sh --port 8080 --host 0.0.0.0
sudo bash deploy/install-on-pi.sh --no-service
```

- `--port N` — порт (по умолчанию 8000);
- `--host ADDR` — адрес прослушивания (по умолчанию `0.0.0.0` — вся сеть);
- `--no-service` — только создать `.venv` и поставить зависимости, без
  systemd (не требует root, кроме установки `python3-venv`).

Без службы сервер запускается вручную:

```bash
cd ~/smart-home
.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## Управление службой

```bash
sudo systemctl status smart-home      # состояние
sudo systemctl restart smart-home     # перезапуск
sudo journalctl -u smart-home -f      # журнал
curl http://127.0.0.1:8000/api/health # проверка: {"status":"ok"}
```

Проверка тестами прямо на плате:

```bash
cd ~/smart-home
.venv/bin/python -m pytest -q
```

## Обновление

```bash
cd ~/smart-home
git pull
sudo bash deploy/install-on-pi.sh
```

Скрипт заново поставит зависимости и перезапустит службу.

## Чем это отличается от QEMU

- В QEMU (`emulator/`) запускается готовая initramfs-система с Python 3.13
  (aarch64), куда код проекта упаковывается скриптом
  `emulator/update-initramfs.py`. Она нужна, чтобы проверить проект на
  настоящем ARM-ядре и ARM64-пакетах без платы.
- На настоящей Raspberry Pi стоит обычная Raspberry Pi OS, а код лежит в
  каталоге репозитория и запускается через `.venv` и systemd.
- Устройства в обоих случаях mock: команды и состояние настоящие, GPIO
  имитируется.

## Если что-то не так

- `нужен Python 3.10 или новее` — обновите Raspberry Pi OS (Bookworm/Trixie).
- `для установки службы нужен root` — запускайте через `sudo`.
- Служба не поднялась: `sudo journalctl -u smart-home -n 50 --no-pager`.
- Порт занят: переустановите с `--port 8080`.
