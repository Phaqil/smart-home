# Умный дом

Учебный проект по теме «Интернет вещей». Делаю умный дом на Python: есть API,
устройства, датчики и сценарии. Реального Raspberry Pi пока нет, поэтому всё
работает в mock-режиме: команды и состояние настоящие, а вместо GPIO —
программная имитация. Позже mock-слой можно заменить на железо, не меняя API.

Проект специально без сложной архитектуры: FastAPI, JSON-файлы и обычный
JavaScript. Главное — чтобы можно было запустить, подёргать `curl` и показать
историю разработки в git.

![Веб-страница проекта](docs/screenshot.png)

## Что умеет

- показывает список устройств;
- включает, выключает и переключает лампы и розетки;
- меняет яркость диммера;
- показывает датчики температуры, влажности, освещённости и движения;
- обновляет показания датчиков в mock-режиме;
- запускает сценарии: «Вечер», «Ночь», «Ушёл из дома», «Утро»;
- пишет журнал последних действий;
- отдаёт всё через REST API;
- имеет простую веб-страницу для демонстрации.

## Структура

```text
smart-home/
├── app/
│   ├── main.py          # FastAPI и маршруты
│   ├── models.py        # модели запросов и ответов
│   ├── devices.py       # логика команд для устройств
│   ├── storage.py       # чтение конфигов и сохранение состояния
│   └── static/          # простая веб-страница
├── data/
│   ├── devices.json     # список устройств
│   ├── scenarios.json   # сценарии
│   └── state.json       # создаётся автоматически, в git не попадает
├── tests/
│   └── test_api.py
├── docs/
│   ├── screenshot.png
│   ├── ПРОВЕРКА.md     # что и как я проверял
│   ├── ЭМУЛЯТОР.md     # запуск в QEMU
│   └── arm64-qemu.log  # лог прогона на ARM
├── emulator/
│   ├── start-smart-home.bat  # демо в QEMU в один клик
│   ├── stop-smart-home.bat
│   └── README.md
├── .github/
│   └── workflows/
│       └── tests.yml   # pytest + проверка запуска
├── requirements.txt
├── run.py
└── README.md
```

## Запуск

Нужен Python 3.10 или новее.

### Windows

```powershell
cd "Современная технология Интернет вещей\smart-home"
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

### Linux / macOS

```bash
cd smart-home
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

После запуска:

- веб-страница: <http://127.0.0.1:8000/>
- документация API: <http://127.0.0.1:8000/docs>

Остановить сервер — `Ctrl+C`.

## API

Все примеры ниже рассчитаны на запущенный сервер.

### Проверка

```bash
curl http://127.0.0.1:8000/api/health
```

```json
{"status": "ok"}
```

### Устройства

```bash
curl http://127.0.0.1:8000/api/devices
curl http://127.0.0.1:8000/api/devices/living_room_lamp
```

### Команды

Linux/macOS:

```bash
curl -X POST http://127.0.0.1:8000/api/devices/living_room_lamp/commands \
  -H "Content-Type: application/json" \
  -d '{"command":"on"}'
```

Windows PowerShell: у `curl.exe` в PowerShell бывают проблемы с кавычками
внутри JSON, поэтому проще использовать `Invoke-RestMethod`:

```powershell
$body = @{ command = "on" } | ConvertTo-Json
Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/devices/living_room_lamp/commands" `
  -ContentType "application/json" `
  -Body $body
```

Доступные команды:

| Команда | Что делает | Пример `value` |
|---|---|---|
| `on` | включить | — |
| `off` | выключить | — |
| `toggle` | переключить | — |
| `set` | задать яркость диммера | `25` |

Для `set` в PowerShell:

```powershell
$body = @{ command = "set"; value = 25 } | ConvertTo-Json
Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/devices/bedroom_lamp/commands" `
  -ContentType "application/json" `
  -Body $body
```

### Датчики

```bash
curl http://127.0.0.1:8000/api/sensors
```

Обновить mock-показания:

```bash
curl -X POST http://127.0.0.1:8000/api/simulate
```

В PowerShell:

```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/simulate"
```

### Сценарии

```bash
curl http://127.0.0.1:8000/api/scenarios
curl -X POST http://127.0.0.1:8000/api/scenarios/evening/run
```

В PowerShell:

```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/scenarios/evening/run"
```

### Журнал

```bash
curl "http://127.0.0.1:8000/api/events?limit=10"
```

## Как добавить устройство

Открыть `data/devices.json` и добавить объект в массив `devices`:

```json
{
  "id": "garage_lamp",
  "name": "Лампа в гараже",
  "type": "switch",
  "room": "Гараж",
  "capabilities": ["switch"],
  "state": {
    "on": false
  }
}
```

Поддерживаемые типы:

- `switch` — обычный выключатель, команды `on`, `off`, `toggle`;
- `dimmer` — лампа с яркостью, команды `on`, `off`, `toggle`, `set`;
- `sensor` — датчик со значением, например температура или влажность;
- `motion` — датчик движения.

После изменения `devices.json` сервер нужно перезапустить. Если менялись
начальные состояния, можно удалить `data/state.json`: он создастся заново.

## Как добавить сценарий

Открыть `data/scenarios.json` и добавить сценарий:

```json
{
  "id": "guest",
  "name": "Гости",
  "description": "Включить свет в прихожей и гостиной",
  "actions": [
    {"device_id": "hall_lamp", "command": "on"},
    {"device_id": "living_room_lamp", "command": "on"}
  ]
}
```

Сценарий — это просто список команд для устройств. Если устройство не найдено,
сценарий продолжит выполнение, а в ответе будет ошибка по этому шагу.

## Mock-режим и Raspberry Pi

Сейчас устройства не подключены к GPIO. Команды меняют состояние в
`data/state.json`, а датчики обновляются случайными значениями через
`POST /api/simulate`.

Когда появится Raspberry Pi, можно будет:

1. добавить работу с GPIO в `app/devices.py`;
2. оставить те же самые команды `on`, `off`, `toggle`, `set`;
3. не менять API и веб-страницу.

То есть текущий проект — это заготовка: интерфейс уже есть, останется
подставить реальное железо.

## Тесты

```bash
pytest
```

Тесты проверяют API, команды, сценарии, датчики и сохранение состояния.
Тот же набор я прогнал в Raspberry Pi OS (arm64) под QEMU — тоже
13 passed, сервер отвечает. Подробности — в
[`docs/ЭМУЛЯТОР.md`](docs/ЭМУЛЯТОР.md).

## Демо в эмуляторе в один клик

В папке [`emulator/`](emulator/README.md) лежит запуск проекта внутри
Raspberry Pi OS (arm64) под QEMU:

1. установить QEMU (или положить портативную сборку в `emulator\qemu\`);
2. дважды щёлкнуть `emulator\start-smart-home.bat`;
3. дождаться, пока откроется <http://127.0.0.1:8080/>.

Батник сам скачивает ядро и образ гостевой системы из Releases (около 66 МБ),
запускает QEMU, ждёт ответа `/api/health` и открывает браузер. Остановка —
`emulator\stop-smart-home.bat`. SD-карта на 3 ГБ не нужна: Python, пакеты и
проект лежат в одном `app-initramfs.cpio.gz` и грузятся в память.

Пути не зашиты: батник использует свой каталог (`%~dp0`) и ищет QEMU в
`qemu\`, `PATH` и `Program Files`. Поэтому папку можно скопировать на другой
компьютер и запускать там же.

## GitHub

Выложил проект: **https://github.com/Phaqil/smart-home** — публичный
репозиторий, ветка `main`.

![tests](https://github.com/Phaqil/smart-home/actions/workflows/tests.yml/badge.svg)

Что и как я проверял — [`docs/ПРОВЕРКА.md`](docs/ПРОВЕРКА.md).

Если репозиторий нужно поднять с нуля на другой машине:

```bash
git init -b main
git add .
git commit -m "Первый вариант проекта умного дома"
git remote add origin https://github.com/Phaqil/smart-home.git
git push -u origin main
```

Файл `data/state.json` специально добавлен в `.gitignore`: это состояние
запущенного проекта, а не исходники.

## Ограничения

- нет авторизации;
- состояние хранится в JSON, а не в базе данных;
- журнал событий хранится в памяти и очищается при перезапуске;
- датчики имитируются, реального GPIO нет;
- нет MQTT и фонового опроса железа;
- сервер рассчитан на один процесс.

Для учебного проекта этого достаточно. Если понадобится, можно постепенно
добавить базу данных, авторизацию, MQTT и настоящее железо.

## Планы

Разбил на то, что хочу сделать в первую очередь, и на идеи «на потом».

### Первым делом

- **Быстрое добавление датчиков и устройств из интерфейса.** Каталог шаблонов
  («лампа», «розетка», «датчик температуры», «датчик движения»), форма с
  именем и комнатой, эндпоинты `POST`/`DELETE /api/devices` — без правки JSON.
- **Комнаты и группы.** Поле `room` у устройства, команды «выключить всю
  комнату», фильтр по комнатам в интерфейсе.
- **Движок правил «если — то».** Правила в JSON: «если температура ниже 18 —
  включить обогреватель». Проверяются при каждом обновлении показаний.
- **История показаний и графики.** Буфер или SQLite с метками времени,
  `GET /api/sensors/{id}/history`, графики температуры и влажности на `Chart.js`.

### Развитие

- **Сценарии из интерфейса** — редактор вместо ручной правки `scenarios.json`.
- **Таймеры и расписания** — «включить свет в 19:00», фоновая задача `asyncio`.
- **Журнал событий в SQLite** — переживает перезапуск (сейчас хранится в памяти).
- **Живые обновления через SSE/WebSocket** — состояние без постоянного опроса.
- **Уведомления** — Telegram-бот или всплывашки в браузере на важные события.
- **Статистика энергии** — потребление и «стоимость» по мощности устройств.

### Инфраструктура и интеграции

- **MQTT + mosquitto** — управление и телеметрия через брокер.
- **Авторизация и роли** — `admin`/`guest`, защита изменяющих запросов.
- **Docker + docker-compose** — запуск одной командой, сборка образа в CI.
- **Мост в Home Assistant** — MQTT Discovery, устройства в настоящем HA.
- **Настоящий GPIO на Raspberry Pi** — абстракция mock/`gpiozero`, один код
  и в эмуляторе, и на реальном железе.

### Идеи на будущее

- **PWA** — установка страницы как приложения, офлайн-режим.
- **Голосовое управление** — Web Speech API в браузере или Telegram-бот.
- **План квартиры** — SVG-схема комнат с точками устройств.
- **Геозоны** — сценарии по присутствию.
- **Android-приложение** к этому API.
