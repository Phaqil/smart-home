const $ = (selector) => document.querySelector(selector);

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[char]);
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });

  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const detail = data.detail;
    if (Array.isArray(detail)) {
      const text = detail
        .map((item) => item.msg || "")
        .filter(Boolean)
        .join("; ");
      throw new Error(text || `Ошибка ${response.status}`);
    }
    throw new Error(detail || `Ошибка ${response.status}`);
  }

  return response.json();
}

function setStatus(text, ok = true) {
  const status = $("#status");
  status.textContent = text;
  status.className = "status " + (ok ? "ok" : "error");
}

function stateText(device) {
  if (device.type === "switch") {
    return device.state.on ? "Включено" : "Выключено";
  }

  if (device.type === "dimmer") {
    return device.state.on
      ? `Включено, ${device.state.brightness}%`
      : "Выключено";
  }

  if (device.type === "motion") {
    return device.state.motion ? "Есть движение" : "Движения нет";
  }

  if (device.type === "sensor") {
    return `${device.state.value} ${device.state.unit || ""}`;
  }

  return "";
}

function buttonRow(items) {
  const row = document.createElement("div");
  row.className = "buttons";

  for (const [label, handler] of items) {
    const button = document.createElement("button");
    button.className = "btn small";
    button.type = "button";
    button.textContent = label;
    button.onclick = handler;
    row.append(button);
  }

  return row;
}

function deleteButton(device) {
  const button = document.createElement("button");
  button.className = "btn small danger";
  button.type = "button";
  button.textContent = "Удалить";
  button.onclick = () => deleteDevice(device);
  return button;
}

function deviceCard(device) {
  const card = document.createElement("article");
  card.className = "card device";

  const stateClass = device.state.on ? "on" : "off";
  card.innerHTML = `
    <div class="card-top">
      <span class="badge">${escapeHtml(device.room)}</span>
      <span class="state ${stateClass}">${escapeHtml(stateText(device))}</span>
    </div>
    <h3>${escapeHtml(device.name)}</h3>
    <p class="muted">id: ${escapeHtml(device.id)}</p>
  `;

  if (device.type === "switch") {
    const row = buttonRow([
      ["Включить", () => command(device.id, "on")],
      ["Выключить", () => command(device.id, "off")],
      ["Переключить", () => command(device.id, "toggle")],
    ]);
    row.append(deleteButton(device));
    card.append(row);
  }

  if (device.type === "dimmer") {
    const controls = document.createElement("div");
    controls.className = "dimmer";
    controls.innerHTML = `
      <input type="range" min="0" max="100" value="${Number(device.state.brightness) || 0}">
      <button class="btn small" type="button">Задать</button>
    `;

    const range = controls.querySelector("input");
    controls.querySelector("button").onclick = () =>
      command(device.id, "set", Number(range.value));

    card.append(controls);
    const row = buttonRow([
      ["Включить", () => command(device.id, "on")],
      ["Выключить", () => command(device.id, "off")],
    ]);
    row.append(deleteButton(device));
    card.append(row);
  }

  return card;
}

const openHistory = new Set();

const HISTORY_METRIC_TITLES = {
  temperature: "температура",
  humidity: "влажность",
  light: "освещённость",
  motion: "движение",
};

function formatNumber(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) {
    return "—";
  }
  return Number.isInteger(number)
    ? String(number)
    : number.toFixed(1).replace(".", ",");
}

function formatHistoryValue(metric, value, unit) {
  if (metric === "motion") {
    return Number(value) >= 0.5 ? "есть" : "нет";
  }
  const text = formatNumber(value);
  return unit ? `${text} ${unit}` : text;
}

function formatHistoryTime(iso) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  return date.toLocaleTimeString("ru-RU", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function svgElement(tag, attributes = {}) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) {
    element.setAttribute(name, String(value));
  }
  return element;
}

function historyChart(history) {
  const width = 240;
  const height = 96;
  const padX = 10;
  const padY = 12;
  const points = history.points || [];
  const svg = svgElement("svg", {
    class: "history-chart",
    viewBox: `0 0 ${width} ${height}`,
    role: "img",
    "aria-label": `График: ${history.metric}`,
  });

  for (const y of [padY, height / 2, height - padY]) {
    svg.append(
      svgElement("line", {
        class: "history-grid",
        x1: padX,
        y1: y,
        x2: width - padX,
        y2: y,
      })
    );
  }

  if (points.length === 0) {
    return svg;
  }

  const values = points.map((point) => Number(point.value));
  let min = Math.min(...values);
  let max = Math.max(...values);
  if (min === max) {
    const spread = Math.max(Math.abs(min) * 0.1, 1);
    min -= spread;
    max += spread;
  }

  const innerWidth = width - padX * 2;
  const innerHeight = height - padY * 2;
  const coords = points.map((point, index) => {
    const x = points.length === 1
      ? width / 2
      : padX + (index * innerWidth) / (points.length - 1);
    const y = padY + ((max - Number(point.value)) * innerHeight) / (max - min);
    return { x, y };
  });

  svg.append(
    svgElement("polyline", {
      class: "history-line",
      points: coords
        .map(({ x, y }) => `${x.toFixed(1)},${y.toFixed(1)}`)
        .join(" "),
    })
  );

  if (coords.length <= 30) {
    for (const { x, y } of coords) {
      svg.append(
        svgElement("circle", {
          class: "history-dot",
          cx: x.toFixed(1),
          cy: y.toFixed(1),
          r: 2.6,
        })
      );
    }
  }

  return svg;
}

function renderHistory(box, history) {
  const points = history.points || [];
  const title = document.createElement("p");
  title.className = "history-title";
  title.textContent =
    `История: ${HISTORY_METRIC_TITLES[history.metric] || history.metric}`;
  box.replaceChildren(title);

  if (points.length === 0) {
    box.append(emptyNotice("Пока нет измерений — нажмите «Обновить показания»"));
    return;
  }

  box.append(historyChart(history));

  const values = points.map((point) => Number(point.value));
  const unit = history.unit || "";
  const stats = document.createElement("p");
  stats.className = "history-stats";
  stats.textContent =
    `Точек: ${points.length} · ` +
    `мин: ${formatHistoryValue(history.metric, Math.min(...values), unit)} · ` +
    `макс: ${formatHistoryValue(history.metric, Math.max(...values), unit)} · ` +
    `последнее: ${formatHistoryValue(history.metric, values[values.length - 1], unit)}`;
  box.append(stats);

  const list = document.createElement("ol");
  list.className = "history-points";
  for (const point of points.slice(-5).reverse()) {
    const item = document.createElement("li");
    const time = document.createElement("time");
    time.textContent = formatHistoryTime(point.time);
    const value = document.createElement("span");
    value.textContent = formatHistoryValue(
      history.metric,
      point.value,
      unit
    );
    item.append(time, value);
    list.append(item);
  }
  box.append(list);
}

async function loadHistory(device, box, button) {
  button.disabled = true;
  try {
    const history = await api(
      `/api/sensors/${encodeURIComponent(device.id)}/history?limit=30`
    );
    renderHistory(box, history);
    box.hidden = false;
    button.textContent = "Скрыть историю";
  } catch (error) {
    openHistory.delete(device.id);
    box.hidden = true;
    button.textContent = "История";
    setStatus(error.message, false);
  } finally {
    button.disabled = false;
  }
}

function toggleHistory(device, box, button) {
  if (openHistory.has(device.id)) {
    openHistory.delete(device.id);
    box.hidden = true;
    button.textContent = "История";
    return;
  }

  openHistory.add(device.id);
  loadHistory(device, box, button);
}

function sensorCard(device) {
  const card = document.createElement("article");
  card.className = "card sensor";

  let value = device.state.value;
  let badge = "датчик";
  let active = true;

  if (device.type === "motion") {
    value = device.state.motion ? "есть" : "нет";
    badge = "движение";
    active = Boolean(device.state.motion);
  }

  card.innerHTML = `
    <div class="card-top">
      <span class="badge">${escapeHtml(device.room)}</span>
      <span class="state ${active ? "on" : "off"}">${escapeHtml(badge)}</span>
    </div>
    <h3>${escapeHtml(device.name)}</h3>
    <p class="value">${escapeHtml(value)} ${escapeHtml(device.state.unit || "")}</p>
    <p class="muted">id: ${escapeHtml(device.id)}</p>
  `;

  const row = document.createElement("div");
  row.className = "buttons";

  const historyButton = document.createElement("button");
  historyButton.className = "btn small ghost";
  historyButton.type = "button";
  historyButton.textContent = "История";
  historyButton.onclick = () => toggleHistory(device, historyBox, historyButton);

  const historyBox = document.createElement("div");
  historyBox.className = "history";
  historyBox.hidden = true;

  row.append(historyButton, deleteButton(device));
  card.append(row, historyBox);

  if (openHistory.has(device.id)) {
    historyBox.hidden = false;
    historyButton.textContent = "Скрыть историю";
    loadHistory(device, historyBox, historyButton);
  }

  return card;
}

async function deleteDevice(device) {
  if (!confirm(`Удалить устройство «${device.name}»?`)) {
    return;
  }

  try {
    await api(`/api/devices/${encodeURIComponent(device.id)}`, {
      method: "DELETE",
    });
    openHistory.delete(device.id);
    setStatus("Устройство удалено");
    await loadAll();
  } catch (error) {
    setStatus(error.message, false);
  }
}

async function createDevice(event) {
  event.preventDefault();

  const body = {
    template: $("#templateSelect").value,
    name: $("#deviceName").value.trim(),
    room: $("#deviceRoom").value.trim(),
  };

  try {
    const device = await api("/api/devices", {
      method: "POST",
      body: JSON.stringify(body),
    });
    $("#deviceForm").reset();
    $("#deviceForm").hidden = true;
    setStatus(`Добавлено: ${device.name}`);
    await loadAll();
  } catch (error) {
    setStatus(error.message, false);
  }
}

async function loadTemplates() {
  const templates = await api("/api/device-templates");
  const select = $("#templateSelect");

  select.replaceChildren(
    ...templates.map((template) => {
      const option = document.createElement("option");
      option.value = template.id;
      option.textContent = template.title;
      return option;
    })
  );
}

async function command(deviceId, commandName, value = null) {
  try {
    const body = { command: commandName };
    if (value !== null) {
      body.value = value;
    }

    await api(`/api/devices/${deviceId}/commands`, {
      method: "POST",
      body: JSON.stringify(body),
    });

    setStatus("Команда выполнена");
    await loadAll();
  } catch (error) {
    setStatus(error.message, false);
  }
}

async function runScenario(scenarioId) {
  try {
    await api(`/api/scenarios/${scenarioId}/run`, { method: "POST" });
    setStatus("Сценарий выполнен");
    await loadAll();
  } catch (error) {
    setStatus(error.message, false);
  }
}

let selectedRoom = null;
let devicesById = {};
let rulesCache = [];

function deviceName(deviceId) {
  return devicesById[deviceId] ? devicesById[deviceId].name : deviceId;
}

function formatRuleValue(value) {
  if (value === true) {
    return "да";
  }
  if (value === false) {
    return "нет";
  }
  return String(value);
}

function renderRules() {
  const box = $("#rules");
  if (!box) {
    return;
  }

  if (rulesCache.length === 0) {
    box.replaceChildren(emptyNotice("Правил пока нет — добавьте их в data/rules.json"));
    return;
  }

  box.replaceChildren(
    ...rulesCache.map((rule) => {
      const card = document.createElement("article");
      card.className = "rule" + (rule.enabled ? "" : " disabled");

      const condition = rule.when;
      const conditionText =
        `${deviceName(condition.device_id)} (${condition.field}) ` +
        `${condition.op} ${formatRuleValue(condition.value)}`;
      const actionsText = rule.actions
        .map((action) => {
          const value =
            action.value !== undefined && action.value !== null
              ? ` ${action.value}`
              : "";
          return `${deviceName(action.device_id)}: ${action.command}${value}`;
        })
        .join("; ");
      const badgeClass = rule.enabled
        ? rule.triggers > 0
          ? "on"
          : "off"
        : "off";
      const badgeText = rule.enabled
        ? `срабатывало: ${rule.triggers}`
        : "выключено";

      card.innerHTML = `
        <div class="card-top">
          <span class="badge">правило</span>
          <span class="state ${badgeClass}">${escapeHtml(badgeText)}</span>
        </div>
        <h3>${escapeHtml(rule.name)}</h3>
        ${rule.description ? `<p class="muted">${escapeHtml(rule.description)}</p>` : ""}
        <p class="rule-text">Если ${escapeHtml(conditionText)} → ${escapeHtml(actionsText)}</p>
        <p class="muted">id: ${escapeHtml(rule.id)}</p>
      `;

      const row = document.createElement("div");
      row.className = "buttons";
      const button = document.createElement("button");
      button.className = "btn small";
      button.type = "button";
      button.textContent = "Проверить";
      button.onclick = () => runRule(rule.id);
      row.append(button);
      card.append(row);

      return card;
    })
  );
}

async function loadRules() {
  rulesCache = await api("/api/rules");
  renderRules();
}

async function runRule(ruleId) {
  try {
    const result = await api(`/api/rules/${encodeURIComponent(ruleId)}/run`, {
      method: "POST",
    });
    setStatus(result.message);
    await loadAll();
  } catch (error) {
    setStatus(error.message, false);
  }
}

async function runAllRules() {
  try {
    const results = await api("/api/rules/run", { method: "POST" });
    const fired = results.filter((item) => item.matched).length;
    setStatus(`Сработало правил: ${fired} из ${results.length}`);
    await loadAll();
  } catch (error) {
    setStatus(error.message, false);
  }
}

function roomChip(label, active, title, onClick) {
  const chip = document.createElement("button");
  chip.className = "chip" + (active ? " active" : "");
  chip.type = "button";
  chip.textContent = label;
  chip.title = title;
  chip.setAttribute("aria-pressed", String(active));
  chip.onclick = onClick;
  return chip;
}

function renderRooms(rooms, devices) {
  const chips = $("#roomChips");
  const total = devices.length;

  chips.replaceChildren(
    roomChip(
      `Все (${total})`,
      selectedRoom === null,
      "Показать все комнаты",
      () => selectRoom(null)
    ),
    ...rooms.map((room) =>
      roomChip(
        `${room.name} (${room.devices})`,
        selectedRoom === room.name,
        `Устройств: ${room.devices}, включено ${room.on} из ${room.actuators}`,
        () => selectRoom(room.name)
      )
    )
  );

  const panel = $("#roomPanel");
  const activeRoom = rooms.find((room) => room.name === selectedRoom);
  if (!activeRoom) {
    panel.hidden = true;
    return;
  }

  panel.hidden = false;
  $("#roomPanelTitle").textContent =
    `Комната «${activeRoom.name}»: включено ${activeRoom.on} из ${activeRoom.actuators}`;
  $("#roomOn").disabled = activeRoom.actuators === 0;
  $("#roomOff").disabled = activeRoom.actuators === 0;
}

function selectRoom(roomName) {
  selectedRoom = roomName;
  loadDevices().catch((error) => setStatus(error.message, false));
}

async function commandRoom(commandName) {
  if (!selectedRoom) {
    return;
  }

  try {
    const result = await api(
      `/api/rooms/${encodeURIComponent(selectedRoom)}/commands`,
      {
        method: "POST",
        body: JSON.stringify({ command: commandName }),
      }
    );
    setStatus(result.message);
    await loadAll();
  } catch (error) {
    setStatus(error.message, false);
  }
}

function emptyNotice(text) {
  const notice = document.createElement("p");
  notice.className = "muted empty";
  notice.textContent = text;
  return notice;
}

async function loadDevices() {
  const [devices, rooms] = await Promise.all([
    api("/api/devices"),
    api("/api/rooms"),
  ]);

  devicesById = Object.fromEntries(
    devices.map((device) => [device.id, device])
  );

  const sensorIds = new Set(
    devices
      .filter((device) => ["sensor", "motion"].includes(device.type))
      .map((device) => device.id)
  );
  for (const deviceId of [...openHistory]) {
    if (!sensorIds.has(deviceId)) {
      openHistory.delete(deviceId);
    }
  }

  if (selectedRoom !== null && !rooms.some((room) => room.name === selectedRoom)) {
    selectedRoom = null;
  }

  const visible = selectedRoom === null
    ? devices
    : devices.filter((device) => device.room === selectedRoom);

  const actuators = visible.filter((device) =>
    ["switch", "dimmer"].includes(device.type)
  );
  const sensors = visible.filter((device) =>
    ["sensor", "motion"].includes(device.type)
  );

  const devicesBox = $("#devices");
  devicesBox.replaceChildren(
    ...(actuators.length
      ? actuators.map(deviceCard)
      : [emptyNotice(selectedRoom ? "В этой комнате нет ламп и розеток" : "Устройств пока нет")])
  );

  const sensorsBox = $("#sensors");
  sensorsBox.replaceChildren(
    ...(sensors.length
      ? sensors.map(sensorCard)
      : [emptyNotice(selectedRoom ? "В этой комнате нет датчиков" : "Датчиков пока нет")])
  );

  renderRooms(rooms, devices);
  renderRules();

  $("#roomsList").replaceChildren(
    ...rooms.map((room) => {
      const option = document.createElement("option");
      option.value = room.name;
      return option;
    })
  );
}

async function loadScenarios() {
  const scenarios = await api("/api/scenarios");
  const box = $("#scenarios");

  box.replaceChildren(
    ...scenarios.map((scenario) => {
      const button = document.createElement("button");
      button.className = "scenario";
      button.type = "button";
      button.innerHTML = `<strong>${escapeHtml(scenario.name)}</strong><span>${escapeHtml(scenario.description)}</span>`;
      button.onclick = () => runScenario(scenario.id);
      return button;
    })
  );
}

async function loadEvents() {
  const events = await api("/api/events?limit=10");
  const box = $("#events");

  if (events.length === 0) {
    box.innerHTML = '<li class="muted">Пока пусто</li>';
    return;
  }

  box.replaceChildren(
    ...events
      .slice()
      .reverse()
      .map((event) => {
        const item = document.createElement("li");
        const time = document.createElement("time");
        const text = document.createElement("span");

        const date = new Date(event.time);
        time.textContent = Number.isNaN(date.getTime())
          ? event.time
          : date.toLocaleTimeString("ru-RU", {
              hour: "2-digit",
              minute: "2-digit",
              second: "2-digit",
            });
        text.textContent = event.message;

        item.append(time, text);
        return item;
      })
  );
}

async function loadAll() {
  await Promise.all([loadDevices(), loadScenarios(), loadRules(), loadEvents()]);
}

async function simulateSensors() {
  try {
    const simulated = await api("/api/simulate", { method: "POST" });
    const fired = (simulated.rules || []).filter((item) => item.matched).length;
    setStatus(
      fired
        ? `Показания обновлены, сработало правил: ${fired}`
        : "Показания обновлены"
    );
    await loadAll();
  } catch (error) {
    setStatus(error.message, false);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  $("#refresh").onclick = () => loadAll().catch((error) => setStatus(error.message, false));
  $("#simulate").onclick = simulateSensors;
  $("#runRules").onclick = runAllRules;
  $("#addDeviceBtn").onclick = () => {
    $("#deviceForm").hidden = false;
    $("#deviceName").focus();
  };
  $("#cancelDeviceBtn").onclick = () => {
    $("#deviceForm").hidden = true;
  };
  $("#deviceForm").onsubmit = createDevice;
  $("#roomOn").onclick = () => commandRoom("on");
  $("#roomOff").onclick = () => commandRoom("off");

  Promise.all([loadTemplates(), loadAll()])
    .then(() => setStatus("Готово"))
    .catch((error) => setStatus(error.message, false));
});
