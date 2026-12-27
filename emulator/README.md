# Демо на Raspberry Pi OS в QEMU

Этот каталог запускает проект внутри настоящей Raspberry Pi OS (arm64) на
эмуляторе QEMU — без Raspberry Pi и без SD-карты на 3 ГБ. Всё, что нужно
гостевой системе, лежит в одном `app-initramfs.cpio.gz`: ядро грузит его в
память, внутри уже стоит Python 3.13 (aarch64), FastAPI, Uvicorn, pytest и
сам проект. При загрузке гость сам прогоняет 43 теста и поднимает сервер.

## Быстрый старт

Нужен только QEMU: <https://www.qemu.org/download/>

- **Windows:** дважды щёлкнуть `start-smart-home.bat` (либо из Git Bash —
  `./start-smart-home.sh`).
- **Linux:** `sudo apt install qemu-system-arm` (Debian/Ubuntu), затем
  `./start-smart-home.sh`.
- **macOS:** `brew install qemu`, затем `./start-smart-home.sh`.

Скрипт запускает QEMU, ждёт ответа `/api/health` (первый запуск занимает
около 1–2 минут: загрузка, pytest внутри гостя, старт Uvicorn) и открывает
<http://127.0.0.1:8080/>.

Остановить: `stop-smart-home.bat` / `./stop-smart-home.sh`.

### Параметры `start-smart-home.sh`

```
./start-smart-home.sh [--port N] [--no-browser] [--rebuild]
```

- `--port N` — локальный порт вместо 8080;
- `--no-browser` — не открывать браузер;
- `--rebuild` — пересобрать `app-initramfs.cpio.gz` из текущего кода проекта
  (нужен `python3` или `python`).

## Что лежит в каталоге

| Файл | Что это |
|---|---|
| `start-smart-home.bat`, `stop-smart-home.bat` | запуск и остановка в Windows |
| `start-smart-home.sh`, `stop-smart-home.sh` | то же для Linux/macOS/Git Bash |
| `update-initramfs.py` | пересборка образа из текущего кода проекта |
| `guest-init.sh` | скрипт `/init`, который выполняется внутри гостя |
| `kernel8.img` | ядро Raspberry Pi OS (arm64), 10 МБ |
| `bcm2710-rpi-3-b.dtb` | device tree для Raspberry Pi 3B |
| `app-initramfs.cpio.gz` | образ гостевой системы: Python, пакеты, проект |
| `qemu.log` | консоль гостя, появляется после запуска (в git не попадает) |
| `qemu.pid` | pid запущенного эмулятора (в git не попадает) |

Образы лежат в репозитории, поэтому после `git clone` интернет для запуска не
нужен. Если файлов нет (например, скачали только скрипты), `.bat` и `.sh`
скачают их из раздела Releases (`qemu-demo-v2`).

## Как это работает

```
start-smart-home.(bat|sh)
   └─ QEMU (raspi3b, arm64)
        ├─ kernel8.img + bcm2710-rpi-3-b.dtb + app-initramfs.cpio.gz
        ├─ usb-net: 10.0.2.15 внутри гостя
        ├─ проброс порта: 127.0.0.1:8080 → гость:8000
        └─ /init (guest-init.sh):
             1. монтирует /proc, /sys, /dev, /tmp;
             2. поднимает usb0 (модули cdc_ether/rndis_host из /opt/mods);
             3. запускает pytest: 43 passed;
             4. стартует uvicorn app.main:app --host 0.0.0.0 --port 8000
                и перезапускает его, если процесс упал.
```

Скрипты ищут QEMU в таком порядке:

1. переменная окружения `QEMU_EXE` (полный путь к исполняемому файлу);
2. `emulator/qemu/qemu-system-aarch64.exe` (Windows) или
   `emulator/qemu/qemu-system-aarch64`;
3. `qemu-system-aarch64` в `PATH`;
4. Windows: `%ProgramFiles%\qemu\` и `%ProgramFiles(x86)%\qemu\`;
   Linux/macOS: `/opt/homebrew/bin`, `/usr/local/bin`.

Пути нигде не зашиты: скрипт берёт свой каталог. В Windows QEMU запускается с
рабочим каталогом `emulator/` и относительными именами файлов — поэтому
репозиторий можно держать даже в папке с кириллицей в пути.

## Проверка, что это действительно ARM

Внутри гостя (см. `qemu.log`):

```
=== SMART HOME: RASPBERRY PI IN QEMU ===
arch: aarch64
model: Raspberry Pi 3 Model B
Python 3.13.5
fastapi 0.166.0 uvicorn 0.56.0
iface=usb0
=== TESTS ===
pytest_rc=0
43 passed, 1 warning in 58.45s
=== SERVER ===
Uvicorn running on http://0.0.0.0:8000
=== READY: http://127.0.0.1:8000/ ===
```

Снаружи, с компьютера:

```
curl http://127.0.0.1:8080/api/health
curl http://127.0.0.1:8080/api/device-templates
curl http://127.0.0.1:8080/api/rooms
curl -X POST http://127.0.0.1:8080/api/devices \
  -H "Content-Type: application/json" \
  -d '{"template":"lamp","name":"Лампа в гараже","room":"Garage"}'
curl -X POST http://127.0.0.1:8080/api/rooms/Garage/commands \
  -H "Content-Type: application/json" \
  -d '{"command":"on"}'
curl -X DELETE http://127.0.0.1:8080/api/devices/lamp_1
curl http://127.0.0.1:8080/api/rules
curl -X POST http://127.0.0.1:8080/api/rules/run
curl http://127.0.0.1:8080/api/sensors/temperature_living/history
```

У комнат с кириллическими названиями (например, `Гостиная`) имя в URL
придётся кодировать: `%D0%93%D0%BE%D1%81%D1%82%D0%B8%D0%BD%D0%B0%D1%8F`
(в Python — `urllib.parse.quote("Гостиная")`).

## Обновить образ после правок проекта

`app-initramfs.cpio.gz` — это гостевая система (Python 3.13, FastAPI, pytest,
модули сети) плюс текущий код проекта. Когда меняются файлы в `app/`, `data/`,
`tests/`, достаточно пересобрать образ:

```bash
python emulator/update-initramfs.py
# или
./emulator/start-smart-home.sh --rebuild --no-browser
```

Скрипт читает образ, заменяет `/init` на `guest-init.sh` и целиком
перекладывает `/root/proj` (`app/`, `data/` кроме `state.json`, `tests/`,
`requirements.txt`, `run.py`, без `__pycache__` и `.pytest_cache`), сохраняя
Python и пакеты. Работает на любой ОС, где есть Python 3, — QEMU для
пересборки не нужен. Результат детерминированный: повторная сборка даёт тот
же файл.

Ядро `kernel8.img` и `bcm2710-rpi-3-b.dtb` при этом не меняются.

## Настоящий Raspberry Pi

Для реальной платы этот образ не нужен: там ставится обычная Raspberry Pi OS,
а проект разворачивается скриптом из [`../deploy/README.md`](../deploy/README.md).

## Ограничения

- устройства по-прежнему mock: команды и состояние настоящие, GPIO имитируется;
- у эмулятора нет RTC, поэтому время в журнале начинается с 1970 года;
- `data/state.json` при каждой загрузке гостя создаётся заново из `devices.json`;
- это демонстрация, а не замена реальному Raspberry Pi.

## Лицензия на образы

`kernel8.img` и `bcm2710-rpi-3-b.dtb` — из Raspberry Pi OS (ядро Linux,
GPLv2), исходники: <https://github.com/raspberrypi/linux>. Внутри образа
также busybox (GPLv2), Python (PSF), FastAPI/Uvicorn и другие пакеты под их
собственными лицензиями. Скрипты и код проекта — этого репозитория.
