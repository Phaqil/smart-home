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
  row.append(deleteButton(device));
  card.append(row);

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

async function loadDevices() {
  const devices = await api("/api/devices");

  const actuators = devices.filter((device) =>
    ["switch", "dimmer"].includes(device.type)
  );
  const sensors = devices.filter((device) =>
    ["sensor", "motion"].includes(device.type)
  );

  const devicesBox = $("#devices");
  devicesBox.replaceChildren(...actuators.map(deviceCard));

  const sensorsBox = $("#sensors");
  sensorsBox.replaceChildren(...sensors.map(sensorCard));

  const rooms = [...new Set(devices.map((device) => device.room))].sort((a, b) =>
    a.localeCompare(b, "ru")
  );
  $("#roomsList").replaceChildren(
    ...rooms.map((room) => {
      const option = document.createElement("option");
      option.value = room;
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
  await Promise.all([loadDevices(), loadScenarios(), loadEvents()]);
}

async function simulateSensors() {
  try {
    await api("/api/simulate", { method: "POST" });
    setStatus("Показания обновлены");
    await loadAll();
  } catch (error) {
    setStatus(error.message, false);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  $("#refresh").onclick = () => loadAll().catch((error) => setStatus(error.message, false));
  $("#simulate").onclick = simulateSensors;
  $("#addDeviceBtn").onclick = () => {
    $("#deviceForm").hidden = false;
    $("#deviceName").focus();
  };
  $("#cancelDeviceBtn").onclick = () => {
    $("#deviceForm").hidden = true;
  };
  $("#deviceForm").onsubmit = createDevice;

  Promise.all([loadTemplates(), loadAll()])
    .then(() => setStatus("Готово"))
    .catch((error) => setStatus(error.message, false));
});
