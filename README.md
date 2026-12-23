# Умный дом

Учебный проект по теме «Интернет вещей». Делаю умный дом на Python: есть API,
устройства, датчики и сценарии. Реального Raspberry Pi пока нет, поэтому всё
работает в mock-режиме: команды и состояние настоящие, а вместо GPIO —
программная имитация. Позже mock-слой можно заменить на железо, не меняя API.

Проект специально без сложной архитектуры: FastAPI, JSON-файлы и обычный
JavaScript. Главное — чтобы можно было запустить, подёргать `curl` и показать
историю разработки в git.

> **Это тестовый проект умного дома.** Я собрал его, чтобы проверить идеи и
> архитектуру, поэтому он не претендует на готовый продукт и может не
> отражать конечный вариант: API, интерфейс и набор функций ещё будут меняться.

![Веб-страница проекта](docs/screenshot.png)

## Что умеет

- показывает список устройств;
- добавляет и удаляет устройства и датчики из интерфейса по шаблонам;
- группирует устройства по комнатам: фильтр по комнате, счётчики и команды
  «включить всё» / «выключить всё» для комнаты;
- выполняет правила «если — то» из JSON при обновлении показаний датчиков;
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
│   ├── rules.py         # проверка условий правил и валидация rules.json
│   ├── storage.py       # чтение конфигов и сохранение состояния
│   └── static/          # простая веб-страница
├── data/
│   ├── devices.json     # список устройств
│   ├── scenarios.json   # сценарии
│   ├── rules.json       # правила «если — то»
│   └── state.json       # создаётся автоматически, в git не попадает
├── tests/
│   └── test_api.py
├── docs/
│   ├── screenshot.png
│   ├── ПРОВЕРКА.md     # что и как я проверял
│   ├── ЭМУЛЯТОР.md     # запуск в QEMU
│   └── arm64-qemu.log  # лог прогона на ARM
├── emulator/
│   ├── start-smart-home.bat  # демо в QEMU в один клик (Windows)
│   ├── start-smart-home.sh   # то же для Linux/macOS/Git Bash
│   ├── stop-smart-home.bat / .sh
│   ├── guest-init.sh         # /init внутри гостя
│   ├── update-initramfs.py   # пересборка образа из текущего кода
│   ├── kernel8.img           # ядро Raspberry Pi OS (arm64)
│   ├── bcm2710-rpi-3-b.dtb   # device tree Raspberry Pi 3B
│   ├── app-initramfs.cpio.gz # гостевая система: Python 3.13, пакеты, проект
│   └── README.md
├── deploy/
│   ├── install-on-pi.sh      # установка на настоящий Raspberry Pi
│   ├── smart-home.service.template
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

Каталог шаблонов для добавления устройств:

```bash
curl http://127.0.0.1:8000/api/device-templates
```

Добавить устройство по шаблону (`lamp`, `socket`, `dimmer`,
`temperature_sensor`, `humidity_sensor`, `light_sensor`, `motion_sensor`):

```bash
curl -X POST http://127.0.0.1:8000/api/devices \
  -H "Content-Type: application/json" \
  -d '{"template":"lamp","name":"Лампа в гараже","room":"Гараж"}'
```

Сервер сам придумает `id` (`lamp_1`, `lamp_2`, …), сохранит устройство в
`data/devices.json` и вернёт `201` с объектом устройства. Удалить устройство:

```bash
curl -X DELETE http://127.0.0.1:8000/api/devices/lamp_1
```

В PowerShell:

```powershell
$body = @{ template = "lamp"; name = "Лампа в гараже"; room = "Гараж" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/devices" `
  -ContentType "application/json" -Body $body
Invoke-RestMethod -Method Delete -Uri "http://127.0.0.1:8000/api/devices/lamp_1"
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

### Комнаты

> **Статус:** функция комнат и групп находится на этапе тестирования и
> требует более глубокого анализа и доработки при получении информации о
> необходимых изменениях.

Комната — это поле `room` у устройства, отдельного файла с комнатами нет.
Сводка по комнатам:

```bash
curl http://127.0.0.1:8000/api/rooms
```

```json
[
  {"name": "Гостиная", "devices": 5, "sensors": 3, "actuators": 2, "on": 0},
  {"name": "Кухня", "devices": 1, "sensors": 0, "actuators": 1, "on": 0}
]
```

`devices` — всего устройств в комнате, `sensors` — датчики, `actuators` —
устройства, которыми можно управлять (`switch`, `dimmer`), `on` — сколько
из них сейчас включено.

Команда всей комнате:

```bash
curl -X POST "http://127.0.0.1:8000/api/rooms/Гостиная/commands" \
  -H "Content-Type: application/json" \
  -d '{"command":"on"}'
```

```json
{
  "room": "Гостиная",
  "command": "on",
  "results": [
    {"device_id": "living_room_lamp", "device_name": "Лампа в гостиной", "ok": true, "message": "Включено"}
  ],
  "message": "Комната «Гостиная»: выполнено 1 из 1"
}
```

Для комнаты доступны те же команды `on`, `off`, `toggle` и `set` (яркость
для диммеров). Они применяются ко всем управляемым устройствам комнаты;
датчики пропускаются. Если команда не подходит конкретному устройству
(например, `set` для обычного выключателя), оно попадёт в `results` с
`"ok": false`, а остальные выполнятся. Неизвестная комната — `404`,
неизвестная команда или неверная яркость — `400`. Имя комнаты в URL можно
писать в любом регистре, кириллицу при необходимости кодируйте
(`%D0%93...`). В PowerShell:

```powershell
$body = @{ command = "off" } | ConvertTo-Json
Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/api/rooms/Гостиная/commands" `
  -ContentType "application/json" `
  -Body $body
```

На странице комнаты показываются чипами над списком устройств: чип
фильтрует и устройства, и датчики, а под чипами появляется панель
«Включить всё» / «Выключить всё» для выбранной комнаты.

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

Сразу после обновления показаний сервер проверяет правила из
`data/rules.json` и выполняет подходящие действия (см. раздел «Правила»).

### Правила

Правила «если — то» лежат в `data/rules.json`. Условие проверяет поле
`state` устройства (`value`, `motion` и т. п.) операцией `<`, `<=`, `>`,
`>=`, `==`, `!=`; если условие выполнено, по очереди выполняются команды из
`actions`.

```bash
curl http://127.0.0.1:8000/api/rules
curl -X POST http://127.0.0.1:8000/api/rules/run
curl -X POST http://127.0.0.1:8000/api/rules/cold_living_room/run
```

Ответ `GET /api/rules`:

```json
[
  {
    "id": "cold_living_room",
    "name": "Обогрев гостиной",
    "description": "Если температура в гостиной ниже 18 °C — включить обогреватель",
    "enabled": true,
    "when": {"device_id": "temperature_living", "field": "value", "op": "<", "value": 18},
    "actions": [{"device_id": "living_room_heater", "command": "on"}],
    "triggers": 0,
    "last_triggered": null
  }
]
```

`POST /api/rules/{id}/run` проверяет одно правило (неизвестный `id` —
`404`), `POST /api/rules/run` — все правила. `POST /api/simulate` тоже
возвращает поле `rules` с результатом проверки. Для каждого правила в
ответе есть `matched` (условие выполнено), `results` (что сделано с каждым
устройством) и `message`. Если сработало хотя бы одно правило, оно пишет
событие типа `rule` в журнал, а счётчик `triggers` и время
`last_triggered` видны в `GET /api/rules`. Счётчики ведутся в памяти
процесса; изменения устройств сохраняются в `data/state.json`.

Выключенное правило (`"enabled": false`), отсутствующее устройство в
условии или неподходящее поле не роняют сервер: правило просто не
сработает, а в `message` будет причина. Если устройство из `actions` не
найдено или команда ему не подходит, остальные действия всё равно
выполняются, а проблемный шаг попадёт в `results` с `"ok": false`.

В интерфейсе блок «Правила» показывает условия и действия, позволяет
проверить одно правило кнопкой «Проверить» или сразу все кнопкой
«Проверить правила».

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

Проще всего — на веб-странице: нажать «Добавить устройство», выбрать шаблон
(лампа, розетка, диммер или датчик), ввести название и комнату. Устройство
сразу появится в списке, а его `id` вида `lamp_1` сгенерируется само.
Удалить устройство можно кнопкой «Удалить» на его карточке или запросом
`DELETE /api/devices/{id}`.

Через API это выглядит так:

```bash
curl -X POST http://127.0.0.1:8000/api/devices \
  -H "Content-Type: application/json" \
  -d '{"template":"socket","name":"Розетка в гараже","room":"Гараж"}'
```

Изменения сохраняются в `data/devices.json`, перезапуск сервера не нужен.
Если сценарий ссылается на удалённое устройство, он не падает: при запуске
этот шаг просто вернёт «Устройство не найдено».

Можно по-прежнему добавить устройство руками в `data/devices.json`:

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

После ручной правки `devices.json` сервер нужно перезапустить. Если менялись
начальные состояния, можно удалить `data/state.json`: он создастся заново.

Поддерживаемые типы:

- `switch` — обычный выключатель, команды `on`, `off`, `toggle`;
- `dimmer` — лампа с яркостью, команды `on`, `off`, `toggle`, `set`;
- `sensor` — датчик со значением, например температура или влажность;
- `motion` — датчик движения.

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

## Как добавить правило

Добавить объект в список `rules` в `data/rules.json` и перезапустить сервер:

```json
{
  "id": "cold_living_room",
  "name": "Обогрев гостиной",
  "description": "Если температура в гостиной ниже 18 °C — включить обогреватель",
  "enabled": true,
  "when": {"device_id": "temperature_living", "field": "value", "op": "<", "value": 18},
  "actions": [{"device_id": "living_room_heater", "command": "on"}]
}
```

Поля:

- `id` — уникальный идентификатор правила, `name` — название;
- `enabled` — можно временно выключить правило (`false`);
- `when` — условие: `device_id` датчика (или любого устройства), поле
  `field` в его `state` (по умолчанию `value`), операция `op` и `value`;
- `actions` — непустой список действий `{"device_id", "command", "value"}`
  (то же, что команды устройств: `on`, `off`, `toggle`, `set` с `value`).

При старте сервер проверяет структуру `rules.json`: дубли `id`, неизвестная
операция, пустой список действий и тому подобные опечатки дают понятную
ошибку. В комплекте три правила: «Обогрев гостиной» (ниже 18 °C — включить
обогреватель), «Проветривание» (выше 26 °C — выключить его) и «Свет по
движению» (даёт свет в прихожей при срабатывании датчика движения).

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

### Установка на настоящий Raspberry Pi

Код не привязан к эмулятору, поэтому на плате с Raspberry Pi OS проект
ставится из корня склонированного репозитория одной командой:

```bash
git clone https://github.com/Phaqil/smart-home.git
cd smart-home
sudo bash deploy/install-on-pi.sh
```

Скрипт создаёт `.venv`, ставит зависимости из `requirements.txt`, заводит
службу systemd `smart-home.service` с автозапуском и печатает адрес вида
`http://<IP-платы>:8000/`. Повторный запуск обновляет зависимости и
перезапускает службу. Подробнее — [`deploy/README.md`](deploy/README.md).

## Тесты

```bash
pytest
```

Тесты проверяют API, команды, сценарии, датчики, комнаты, правила «если — то»,
добавление и удаление устройств по шаблонам и сохранение состояния (сейчас
35 тестов). Этот же набор запускается при каждой загрузке гостя в Raspberry Pi OS
(arm64) под QEMU: `35 passed`, сервер отвечает. Подробности — в
[`docs/ЭМУЛЯТОР.md`](docs/ЭМУЛЯТОР.md).

## Демо в эмуляторе в один клик

В папке [`emulator/`](emulator/README.md) лежит запуск проекта внутри
Raspberry Pi OS (arm64) под QEMU:

1. установить QEMU (или положить портативную сборку в `emulator/qemu/`);
2. Windows — дважды щёлкнуть `emulator\start-smart-home.bat`; Linux, macOS
   или Git Bash — запустить `./emulator/start-smart-home.sh`;
3. дождаться, пока откроется <http://127.0.0.1:8080/>.

Ядро `kernel8.img`, device tree `bcm2710-rpi-3-b.dtb` и образ гостевой
системы `app-initramfs.cpio.gz` лежат прямо в `emulator/` (около 60 МБ). Если
их нет, скрипты скачают файлы из раздела Releases (`qemu-demo-v2`). При
загрузке гость сам прогоняет pytest, поднимает Uvicorn на порту 8000 и
перезапускает его при сбое. Остановка — `stop-smart-home.bat` /
`./emulator/stop-smart-home.sh`. SD-карта на 3 ГБ не нужна: Python 3.13
(arm64), пакеты и проект лежат в `app-initramfs.cpio.gz` и грузятся в память.

После правок кода образ пересобирается без QEMU:
`python emulator/update-initramfs.py` (или `start-smart-home.sh --rebuild`).

Пути не зашиты: скрипты берут свой каталог, ищут QEMU в `emulator/qemu/`,
`PATH` и `Program Files`, а в Windows запускают QEMU с относительными путями —
поэтому репозиторий может лежать даже в папке с кириллицей.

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

Уже сделано из первого списка: комнаты и группы (`GET /api/rooms`,
`POST /api/rooms/{room}/commands`, фильтр по комнатам и кнопки «Включить
всё» / «Выключить всё» в интерфейсе), движок правил «если — то»
(`data/rules.json`, `GET /api/rules`, `POST /api/rules/run`,
`POST /api/rules/{id}/run`, проверка при `POST /api/simulate` и блок
«Правила» на странице), добавление и удаление устройств и датчиков из
интерфейса по шаблонам (`POST`/`DELETE /api/devices`).

### Первым делом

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
