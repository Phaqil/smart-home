const $ = (selector) => document.querySelector(selector);

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });

  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.detail || `Ошибка ${response.status}`);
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

function deviceCard(device) {
  const card = document.createElement("article");
  card.className = "card device";

  const stateClass = device.state.on ? "on" : "off";
  card.innerHTML = `
    <div class="card-top">
      <span class="badge">${device.room}</span>
      <span class="state ${stateClass}">${stateText(device)}</span>
    </div>
    <h3>${device.name}</h3>
    <p class="muted">id: ${device.id}</p>
  `;

  if (device.type === "switch") {
    card.append(
      buttonRow([
        ["Включить", () => command(device.id, "on")],
        ["Выключить", () => command(device.id, "off")],
        ["Переключить", () => command(device.id, "toggle")],
      ])
    );
  }

  if (device.type === "dimmer") {
    const controls = document.createElement("div");
    controls.className = "dimmer";
    controls.innerHTML = `
      <input type="range" min="0" max="100" value="${device.state.brightness ?? 0}">
      <button class="btn small" type="button">Задать</button>
    `;

    const range = controls.querySelector("input");
    controls.querySelector("button").onclick = () =>
      command(device.id, "set", Number(range.value));

    card.append(controls);
    card.append(
      buttonRow([
        ["Включить", () => command(device.id, "on")],
        ["Выключить", () => command(device.id, "off")],
      ])
    );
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
      <span class="badge">${device.room}</span>
      <span class="state ${active ? "on" : "off"}">${badge}</span>
    </div>
    <h3>${device.name}</h3>
    <p class="value">${value} ${device.state.unit || ""}</p>
    <p class="muted">id: ${device.id}</p>
  `;

  return card;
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
}

async function loadScenarios() {
  const scenarios = await api("/api/scenarios");
  const box = $("#scenarios");

  box.replaceChildren(
    ...scenarios.map((scenario) => {
      const button = document.createElement("button");
      button.className = "scenario";
      button.type = "button";
      button.innerHTML = `<strong>${scenario.name}</strong><span>${scenario.description}</span>`;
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

  loadAll()
    .then(() => setStatus("Готово"))
    .catch((error) => setStatus(error.message, false));
});
