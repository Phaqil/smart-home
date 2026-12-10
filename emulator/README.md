# Демо на Raspberry Pi OS в QEMU

Этот каталог запускает проект внутри настоящей Raspberry Pi OS (arm64) на
эмуляторе QEMU — без Raspberry Pi и без SD-карты на 3 ГБ. Всё, что нужно
гостевой системе, лежит в одном `app-initramfs.cpio.gz`: ядро грузит его в
память, внутри уже стоит Python 3.13 (aarch64), FastAPI, Uvicorn и сам проект.

## Быстрый старт

1. Установить QEMU: <https://www.qemu.org/download/#windows>  
   Либо положить портативную сборку в `emulator\qemu\` так, чтобы файл
   `emulator\qemu\qemu-system-aarch64.exe` существовал.
2. Дважды щёлкнуть `start-smart-home.bat`.
3. Дождаться строки `Ready: http://127.0.0.1:8080/` — браузер откроется сам.

Первый запуск скачивает `kernel8.img`, `bcm2710-rpi-3-b.dtb` и
`app-initramfs.cpio.gz` (около 66 МБ) из раздела Releases этого репозитория.
Дальше они лежат рядом с батником и интернет уже не нужен.

Остановить: `stop-smart-home.bat` (или закрыть окно `Smart Home QEMU`).

## Что лежит рядом

| Файл | Что это |
|---|---|
| `start-smart-home.bat` | запуск эмулятора и открытие страницы |
| `stop-smart-home.bat` | остановка |
| `kernel8.img` | ядро Raspberry Pi OS (arm64), 10 МБ |
| `bcm2710-rpi-3-b.dtb` | device tree для Raspberry Pi 3B |
| `app-initramfs.cpio.gz` | образ гостевой системы: Python, пакеты, проект |
| `qemu.log` | консоль гостя, появляется после запуска |

Большие файлы не лежат в git: они скачиваются из Releases и перечислены в
`.gitignore`. В репозитории только скрипты и этот файл.

## Как это работает

```
start-smart-home.bat
   └─ QEMU (raspi3b, arm64)
        ├─ kernel8.img + app-initramfs.cpio.gz
        ├─ usb-net: 10.0.2.15 внутри гостя
        ├─ проброс порта: 127.0.0.1:8080 → гость:8000
        └─ uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Батник ищет QEMU в таком порядке:

1. `emulator\qemu\qemu-system-aarch64.exe` рядом с собой;
2. переменная окружения `QEMU_EXE` (полный путь к exe);
3. `qemu-system-aarch64.exe` в `PATH`;
4. `%ProgramFiles%\qemu\` и `%ProgramFiles(x86)%\qemu\`.

Пути нигде не зашиты: батник берёт свой каталог через `%~dp0`, поэтому папку
можно скопировать на другой компьютер, на флешку или в другую папку — всё
продолжит работать при условии, что QEMU установлен (или лежит в `qemu\`).

## Проверка, что это действительно ARM

Внутри гостя:

```
uname -m                  → aarch64
cat /proc/device-tree/model → Raspberry Pi 3 Model B
python3 -V                → Python 3.13.5
```

Снаружи, с Windows:

```
curl http://127.0.0.1:8080/api/health   → {"status":"ok"}
curl http://127.0.0.1:8080/api/devices  → 8 устройств
```

## Ограничения

- устройства по-прежнему mock: команды и состояние настоящие, GPIO имитируется;
- у эмулятора нет RTC, поэтому время в журнале начинается с 1970 года;
- это демонстрация, а не замена реальному Raspberry Pi;
- `qemu.log` пишется при каждом запуске и в git не попадает.

## Лицензия на образы

`kernel8.img` и `bcm2710-rpi-3-b.dtb` — из Raspberry Pi OS (ядро Linux,
GPLv2). Исходники: <https://github.com/raspberrypi/linux>. Остальное —
файлы этого проекта.
