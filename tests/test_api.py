import json
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


DEVICES = {
    "devices": [
        {
            "id": "lamp",
            "name": "Лампа",
            "type": "switch",
            "room": "Тест",
            "capabilities": ["switch"],
            "state": {"on": False},
        },
        {
            "id": "dimmer",
            "name": "Диммер",
            "type": "dimmer",
            "room": "Тест",
            "capabilities": ["switch", "brightness"],
            "state": {"on": False, "brightness": 50},
        },
        {
            "id": "temp",
            "name": "Температура",
            "type": "sensor",
            "room": "Тест",
            "capabilities": ["temperature"],
            "state": {"value": 22.0, "unit": "°C"},
        },
        {
            "id": "motion",
            "name": "Движение",
            "type": "motion",
            "room": "Тест",
            "capabilities": ["motion"],
            "state": {"motion": False, "value": False},
        },
    ]
}

SCENARIOS = {
    "scenarios": [
        {
            "id": "evening",
            "name": "Вечер",
            "description": "Включить лампу и приглушить диммер",
            "actions": [
                {"device_id": "lamp", "command": "on"},
                {"device_id": "dimmer", "command": "set", "value": 30},
            ],
        },
        {
            "id": "broken",
            "name": "Сломанный сценарий",
            "description": "Ссылается на несуществующее устройство",
            "actions": [{"device_id": "nope", "command": "on"}],
        },
    ]
}


def write_data(data_dir: Path, rules: list[dict] | None = None) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "devices.json").write_text(
        json.dumps(DEVICES, ensure_ascii=False),
        encoding="utf-8",
    )
    (data_dir / "scenarios.json").write_text(
        json.dumps(SCENARIOS, ensure_ascii=False),
        encoding="utf-8",
    )
    (data_dir / "rules.json").write_text(
        json.dumps({"rules": rules or []}, ensure_ascii=False),
        encoding="utf-8",
    )


def make_client(tmp_path: Path, rules: list[dict] | None = None) -> TestClient:
    data_dir = tmp_path / "data"
    write_data(data_dir, rules)
    return TestClient(create_app(data_dir))


def make_rule(
    rule_id: str,
    when: dict,
    actions: list[dict],
    *,
    name: str | None = None,
    enabled: bool = True,
) -> dict:
    return {
        "id": rule_id,
        "name": name or rule_id,
        "description": "",
        "enabled": enabled,
        "when": when,
        "actions": actions,
    }


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    return make_client(tmp_path)


def test_health(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_index_page(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "Умный дом" in response.text


def test_list_devices(client: TestClient) -> None:
    response = client.get("/api/devices")
    assert response.status_code == 200
    assert len(response.json()) == 4


def test_switch_on_and_toggle(client: TestClient) -> None:
    response = client.post("/api/devices/lamp/commands", json={"command": "on"})
    assert response.status_code == 200
    assert response.json()["device"]["state"]["on"] is True

    response = client.post("/api/devices/lamp/commands", json={"command": "toggle"})
    assert response.status_code == 200
    assert response.json()["device"]["state"]["on"] is False


def test_dimmer_set_brightness(client: TestClient) -> None:
    response = client.post(
        "/api/devices/dimmer/commands",
        json={"command": "set", "value": 25},
    )
    assert response.status_code == 200
    assert response.json()["device"]["state"]["brightness"] == 25
    assert response.json()["device"]["state"]["on"] is True


def test_dimmer_rejects_bad_brightness(client: TestClient) -> None:
    response = client.post(
        "/api/devices/dimmer/commands",
        json={"command": "set", "value": 101},
    )
    assert response.status_code == 400


def post_raw_set(client: TestClient, path: str, raw_value: str):
    """Отправляет set с сырым JSON-значением (Infinity и NaN json= не пропускает)."""
    return client.post(
        path,
        content=f'{{"command": "set", "value": {raw_value}}}',
        headers={"Content-Type": "application/json"},
    )


def test_dimmer_rejects_non_numeric_and_out_of_range(client: TestClient) -> None:
    bad_values = [True, False, "50", None, [50], -0.5, 100.5]
    for value in bad_values:
        response = client.post(
            "/api/devices/dimmer/commands",
            json={"command": "set", "value": value},
        )
        assert response.status_code == 400, value

    for raw_value in ("Infinity", "-Infinity", "NaN"):
        response = post_raw_set(client, "/api/devices/dimmer/commands", raw_value)
        assert response.status_code == 400, raw_value

    assert client.get("/api/devices/dimmer").json()["state"] == {
        "on": False,
        "brightness": 50,
    }

    # Дробное число внутри диапазона по-прежнему усекается до целого.
    response = client.post(
        "/api/devices/dimmer/commands",
        json={"command": "set", "value": 40.9},
    )
    assert response.status_code == 200
    assert response.json()["device"]["state"] == {"on": True, "brightness": 40}


def test_unknown_device(client: TestClient) -> None:
    response = client.post("/api/devices/nope/commands", json={"command": "on"})
    assert response.status_code == 404


def test_sensor_cannot_be_controlled(client: TestClient) -> None:
    response = client.post("/api/devices/temp/commands", json={"command": "on"})
    assert response.status_code == 400


def test_simulate_sensors(client: TestClient) -> None:
    response = client.post("/api/simulate")
    assert response.status_code == 200
    assert len(response.json()["devices"]) == 2
    assert response.json()["rules"] == []


def test_run_scenario(client: TestClient) -> None:
    response = client.post("/api/scenarios/evening/run")
    assert response.status_code == 200

    result = response.json()
    assert result["scenario_id"] == "evening"
    assert all(item["ok"] for item in result["results"])

    lamp = client.get("/api/devices/lamp").json()
    assert lamp["state"]["on"] is True


def test_scenario_with_missing_device(client: TestClient) -> None:
    response = client.post("/api/scenarios/broken/run")
    assert response.status_code == 200
    assert response.json()["results"][0]["ok"] is False


def test_events_after_command(client: TestClient) -> None:
    client.post("/api/devices/lamp/commands", json={"command": "on"})
    events = client.get("/api/events").json()
    assert events
    assert events[-1]["type"] == "command"


def test_state_persists(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    write_data(data_dir)

    first_client = TestClient(create_app(data_dir))
    first_client.post("/api/devices/lamp/commands", json={"command": "on"})

    second_client = TestClient(create_app(data_dir))
    lamp = second_client.get("/api/devices/lamp").json()
    assert lamp["state"]["on"] is True


def test_device_templates(client: TestClient) -> None:
    response = client.get("/api/device-templates")
    assert response.status_code == 200

    templates = {item["id"]: item for item in response.json()}
    assert {"lamp", "socket", "dimmer", "temperature_sensor", "motion_sensor"} <= set(templates)
    assert templates["lamp"]["title"] == "Лампа"
    assert templates["lamp"]["type"] == "switch"


def test_create_device_from_template(client: TestClient) -> None:
    response = client.post(
        "/api/devices",
        json={"template": "lamp", "name": "  Лампа в гараже  ", "room": " Гараж "},
    )
    assert response.status_code == 201

    device = response.json()
    assert device["id"] == "lamp_1"
    assert device["name"] == "Лампа в гараже"
    assert device["room"] == "Гараж"
    assert device["type"] == "switch"
    assert device["state"] == {"on": False}

    second = client.post(
        "/api/devices",
        json={"template": "lamp", "name": "Вторая лампа", "room": "Гараж"},
    ).json()
    assert second["id"] == "lamp_2"
    assert len(client.get("/api/devices").json()) == 6

    command = client.post("/api/devices/lamp_1/commands", json={"command": "on"})
    assert command.status_code == 200
    assert command.json()["device"]["state"]["on"] is True

    events = client.get("/api/events").json()
    assert any(event["type"] == "device" for event in events)


def test_create_sensor_and_simulate(client: TestClient) -> None:
    response = client.post(
        "/api/devices",
        json={
            "template": "temperature_sensor",
            "name": "Температура на кухне",
            "room": "Кухня",
        },
    )
    assert response.status_code == 201
    device = response.json()
    assert device["id"] == "temperature_sensor_1"
    assert device["type"] == "sensor"

    simulated = client.post("/api/simulate").json()
    assert len(simulated["devices"]) == 3
    assert any(item["id"] == device["id"] for item in simulated["devices"])


def test_create_device_unknown_template(client: TestClient) -> None:
    response = client.post(
        "/api/devices",
        json={"template": "unknown", "name": "Нечто", "room": "Тест"},
    )
    assert response.status_code == 400
    assert "Неизвестный шаблон" in response.json()["detail"]


def test_create_device_validation(client: TestClient) -> None:
    empty_name = client.post(
        "/api/devices",
        json={"template": "lamp", "name": "   ", "room": "Тест"},
    )
    assert empty_name.status_code == 422

    no_room = client.post(
        "/api/devices",
        json={"template": "lamp", "name": "Лампа"},
    )
    assert no_room.status_code == 422


def test_create_and_delete_device_persist(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    write_data(data_dir)

    first_client = TestClient(create_app(data_dir))
    created = first_client.post(
        "/api/devices",
        json={"template": "socket", "name": "Розетка в гараже", "room": "Гараж"},
    )
    assert created.status_code == 201
    device_id = created.json()["id"]
    assert device_id == "socket_1"

    saved = json.loads((data_dir / "devices.json").read_text(encoding="utf-8"))
    assert any(item["id"] == device_id for item in saved["devices"])

    second_client = TestClient(create_app(data_dir))
    assert second_client.get(f"/api/devices/{device_id}").status_code == 200

    deleted = second_client.delete(f"/api/devices/{device_id}")
    assert deleted.status_code == 200
    assert deleted.json()["device"]["id"] == device_id

    third_client = TestClient(create_app(data_dir))
    assert third_client.get(f"/api/devices/{device_id}").status_code == 404
    saved = json.loads((data_dir / "devices.json").read_text(encoding="utf-8"))
    assert all(item["id"] != device_id for item in saved["devices"])

    state = json.loads((data_dir / "state.json").read_text(encoding="utf-8"))
    assert device_id not in state["devices"]


def test_delete_unknown_device(client: TestClient) -> None:
    response = client.delete("/api/devices/nope")
    assert response.status_code == 404


def create_device(client: TestClient, template: str, name: str, room: str) -> dict:
    response = client.post(
        "/api/devices",
        json={"template": template, "name": name, "room": room},
    )
    assert response.status_code == 201
    return response.json()


def test_list_rooms(client: TestClient) -> None:
    response = client.get("/api/rooms")
    assert response.status_code == 200
    assert response.json() == [
        {
            "name": "Тест",
            "devices": 4,
            "sensors": 2,
            "actuators": 2,
            "on": 0,
        }
    ]

    lamp = create_device(client, "lamp", "Лампа в гараже", "Гараж")
    create_device(client, "motion_sensor", "Движение в гараже", "Гараж")
    create_device(client, "dimmer", "Диммер на кухне", "Кухня")
    client.post(f"/api/devices/{lamp['id']}/commands", json={"command": "on"})

    rooms = {room["name"]: room for room in client.get("/api/rooms").json()}
    assert list(rooms) == ["Гараж", "Кухня", "Тест"]
    assert rooms["Гараж"] == {
        "name": "Гараж",
        "devices": 2,
        "sensors": 1,
        "actuators": 1,
        "on": 1,
    }
    assert rooms["Кухня"]["devices"] == 1
    assert rooms["Кухня"]["actuators"] == 1
    assert rooms["Кухня"]["on"] == 0
    assert rooms["Тест"]["actuators"] == 2


def test_room_command_on_off_toggle(client: TestClient) -> None:
    lamp = create_device(client, "lamp", "Лампа в гараже", "Гараж")
    dimmer = create_device(client, "dimmer", "Диммер в гараже", "Гараж")
    create_device(client, "temperature_sensor", "Температура в гараже", "Гараж")

    response = client.post(
        "/api/rooms/Гараж/commands",
        json={"command": "on"},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["room"] == "Гараж"
    assert result["command"] == "on"
    assert [item["device_id"] for item in result["results"]] == [
        lamp["id"],
        dimmer["id"],
    ]
    assert all(item["ok"] for item in result["results"])
    assert "2 из 2" in result["message"]

    assert client.get(f"/api/devices/{lamp['id']}").json()["state"]["on"] is True
    dimmer_state = client.get(f"/api/devices/{dimmer['id']}").json()["state"]
    assert dimmer_state["on"] is True
    assert dimmer_state["brightness"] == 50

    rooms = {room["name"]: room for room in client.get("/api/rooms").json()}
    assert rooms["Гараж"]["on"] == 2

    # Имя комнаты в URL можно писать в другом регистре.
    response = client.post(
        "/api/rooms/гараж/commands",
        json={"command": "off"},
    )
    assert response.status_code == 200
    assert response.json()["room"] == "Гараж"
    assert client.get(f"/api/devices/{lamp['id']}").json()["state"]["on"] is False
    assert client.get(f"/api/devices/{dimmer['id']}").json()["state"]["on"] is False

    response = client.post(
        "/api/rooms/Гараж/commands",
        json={"command": "toggle"},
    )
    assert response.status_code == 200
    assert client.get(f"/api/devices/{lamp['id']}").json()["state"]["on"] is True
    assert client.get(f"/api/devices/{dimmer['id']}").json()["state"]["on"] is True

    events = client.get("/api/events").json()
    assert events[-1]["type"] == "room"
    assert "Гараж" in events[-1]["message"]


def test_room_command_set_brightness(client: TestClient) -> None:
    lamp = create_device(client, "lamp", "Лампа в гараже", "Гараж")
    dimmer = create_device(client, "dimmer", "Диммер в гараже", "Гараж")

    response = client.post(
        "/api/rooms/Гараж/commands",
        json={"command": "set", "value": 40},
    )
    assert response.status_code == 200
    result = response.json()
    results = {item["device_id"]: item for item in result["results"]}

    assert results[dimmer["id"]]["ok"] is True
    assert results[lamp["id"]]["ok"] is False
    assert "on, off, toggle" in results[lamp["id"]]["message"]
    assert "1 из 2" in result["message"]

    dimmer_state = client.get(f"/api/devices/{dimmer['id']}").json()["state"]
    assert dimmer_state == {"on": True, "brightness": 40}
    assert client.get(f"/api/devices/{lamp['id']}").json()["state"]["on"] is False

    too_bright = client.post(
        "/api/rooms/Гараж/commands",
        json={"command": "set", "value": 150},
    )
    assert too_bright.status_code == 400

    not_a_number = client.post(
        "/api/rooms/Гараж/commands",
        json={"command": "set"},
    )
    assert not_a_number.status_code == 400


def test_room_command_set_rejects_bad_brightness(client: TestClient) -> None:
    bad_values = [True, "40", None, -0.5, 100.5]
    for value in bad_values:
        response = client.post(
            "/api/rooms/Тест/commands",
            json={"command": "set", "value": value},
        )
        assert response.status_code == 400, value

    for raw_value in ("Infinity", "-Infinity", "NaN"):
        response = post_raw_set(client, "/api/rooms/Тест/commands", raw_value)
        assert response.status_code == 400, raw_value

    assert client.get("/api/devices/dimmer").json()["state"] == {
        "on": False,
        "brightness": 50,
    }
    assert client.get("/api/devices/lamp").json()["state"] == {"on": False}

    response = client.post(
        "/api/rooms/Тест/commands",
        json={"command": "set", "value": 40.9},
    )
    assert response.status_code == 200
    results = {item["device_id"]: item for item in response.json()["results"]}
    assert results["dimmer"]["ok"] is True
    assert results["lamp"]["ok"] is False
    assert client.get("/api/devices/dimmer").json()["state"] == {
        "on": True,
        "brightness": 40,
    }


def test_room_command_errors(client: TestClient) -> None:
    unknown_room = client.post(
        "/api/rooms/Коридор/commands",
        json={"command": "on"},
    )
    assert unknown_room.status_code == 404
    assert "Комната не найдена" in unknown_room.json()["detail"]

    unknown_command = client.post(
        "/api/rooms/Тест/commands",
        json={"command": "nonsense"},
    )
    assert unknown_command.status_code == 400
    assert "on, off, toggle, set" in unknown_command.json()["detail"]


def test_room_without_actuators(client: TestClient) -> None:
    create_device(client, "temperature_sensor", "Температура в саду", "Сад")

    response = client.post(
        "/api/rooms/Сад/commands",
        json={"command": "on"},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["results"] == []
    assert "нет устройств" in result["message"]

    events = client.get("/api/events").json()
    assert events[-1]["type"] == "room"


def test_room_command_persists(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    write_data(data_dir)

    first_client = TestClient(create_app(data_dir))
    lamp = create_device(first_client, "lamp", "Лампа в гараже", "Гараж")
    response = first_client.post(
        "/api/rooms/Гараж/commands",
        json={"command": "on"},
    )
    assert response.status_code == 200

    second_client = TestClient(create_app(data_dir))
    assert (
        second_client.get(f"/api/devices/{lamp['id']}").json()["state"]["on"]
        is True
    )
    rooms = {room["name"]: room for room in second_client.get("/api/rooms").json()}
    assert rooms["Гараж"]["on"] == 1

    saved = json.loads((data_dir / "state.json").read_text(encoding="utf-8"))
    assert saved["devices"][lamp["id"]]["on"] is True


def test_index_has_room_controls(client: TestClient) -> None:
    html = client.get("/").text
    for element_id in ("roomChips", "roomPanel", "roomOn", "roomOff"):
        assert f'id="{element_id}"' in html


def test_list_rules(tmp_path: Path) -> None:
    rules = [
        make_rule(
            "warm",
            {"device_id": "temp", "op": "<", "value": 30},
            [{"device_id": "lamp", "command": "on"}],
            name="Тепло",
        )
    ]
    client = make_client(tmp_path, rules)

    response = client.get("/api/rules")
    assert response.status_code == 200
    items = response.json()
    assert len(items) == 1
    assert items[0]["id"] == "warm"
    assert items[0]["name"] == "Тепло"
    assert items[0]["enabled"] is True
    assert items[0]["when"] == {
        "device_id": "temp",
        "field": "value",
        "op": "<",
        "value": 30,
    }
    assert items[0]["triggers"] == 0
    assert items[0]["last_triggered"] is None


def test_simulate_runs_rules(tmp_path: Path) -> None:
    rules = [
        make_rule(
            "lamp_on",
            {"device_id": "temp", "op": "<", "value": 100},
            [{"device_id": "lamp", "command": "on"}],
            name="Включить лампу",
        ),
        make_rule(
            "never",
            {"device_id": "temp", "op": ">", "value": 100},
            [{"device_id": "lamp", "command": "off"}],
            name="Никогда",
        ),
    ]
    client = make_client(tmp_path, rules)

    response = client.post("/api/simulate")
    assert response.status_code == 200
    payload = response.json()
    assert len(payload["devices"]) == 2

    results = {item["rule_id"]: item for item in payload["rules"]}
    assert results["lamp_on"]["matched"] is True
    assert results["lamp_on"]["results"][0]["ok"] is True
    assert "сработало" in results["lamp_on"]["message"]
    assert "1 из 1" in results["lamp_on"]["message"]
    assert results["never"]["matched"] is False
    assert results["never"]["results"] == []
    assert results["never"]["message"] == "Условие не выполнено"

    assert client.get("/api/devices/lamp").json()["state"]["on"] is True

    listed = {item["id"]: item for item in client.get("/api/rules").json()}
    assert listed["lamp_on"]["triggers"] == 1
    assert listed["lamp_on"]["last_triggered"] is not None
    assert listed["never"]["triggers"] == 0
    assert listed["never"]["last_triggered"] is None

    events = client.get("/api/events").json()
    assert events[-1]["type"] == "rule"
    assert "Включить лампу" in events[-1]["message"]

    client.post("/api/simulate")
    listed = {item["id"]: item for item in client.get("/api/rules").json()}
    assert listed["lamp_on"]["triggers"] == 2


def test_motion_rule_and_dimmer_set(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    rules = [
        make_rule(
            "motion_dimmer",
            {"device_id": "motion", "field": "motion", "op": "==", "value": True},
            [{"device_id": "dimmer", "command": "set", "value": 30}],
        )
    ]
    client = make_client(tmp_path, rules)

    monkeypatch.setattr("app.storage.random.random", lambda: 0.0)
    payload = client.post("/api/simulate").json()
    result = payload["rules"][0]
    assert result["matched"] is True
    assert result["results"][0]["ok"] is True
    assert client.get("/api/devices/dimmer").json()["state"] == {
        "on": True,
        "brightness": 30,
    }

    monkeypatch.setattr("app.storage.random.random", lambda: 0.9)
    payload = client.post("/api/simulate").json()
    assert payload["rules"][0]["matched"] is False
    assert payload["rules"][0]["message"] == "Условие не выполнено"


def test_run_rules_manually(tmp_path: Path) -> None:
    rules = [
        make_rule(
            "lamp_on",
            {"device_id": "temp", "op": "<", "value": 100},
            [{"device_id": "lamp", "command": "on"}],
        ),
        make_rule(
            "never",
            {"device_id": "temp", "op": ">", "value": 100},
            [{"device_id": "lamp", "command": "off"}],
        ),
    ]
    client = make_client(tmp_path, rules)

    response = client.post("/api/rules/lamp_on/run")
    assert response.status_code == 200
    assert response.json()["matched"] is True
    assert response.json()["results"][0]["ok"] is True
    assert client.get("/api/devices/lamp").json()["state"]["on"] is True

    response = client.post("/api/rules/never/run")
    assert response.status_code == 200
    assert response.json()["matched"] is False
    assert response.json()["message"] == "Условие не выполнено"

    response = client.post("/api/rules/run")
    assert response.status_code == 200
    results = {item["rule_id"]: item for item in response.json()}
    assert results["lamp_on"]["matched"] is True
    assert results["never"]["matched"] is False

    listed = {item["id"]: item for item in client.get("/api/rules").json()}
    assert listed["lamp_on"]["triggers"] == 2
    assert listed["never"]["triggers"] == 0

    events = client.get("/api/events").json()
    assert any(event["type"] == "rule" for event in events)

    missing = client.post("/api/rules/nope/run")
    assert missing.status_code == 404
    assert "Правило не найдено" in missing.json()["detail"]


def test_rule_disabled_and_missing_devices(tmp_path: Path) -> None:
    rules = [
        make_rule(
            "disabled",
            {"device_id": "temp", "op": "<", "value": 100},
            [{"device_id": "lamp", "command": "on"}],
            enabled=False,
        ),
        make_rule(
            "missing_condition",
            {"device_id": "nope", "op": "<", "value": 100},
            [{"device_id": "lamp", "command": "on"}],
        ),
        make_rule(
            "missing_action",
            {"device_id": "temp", "op": "<", "value": 100},
            [
                {"device_id": "nope", "command": "on"},
                {"device_id": "temp", "command": "on"},
            ],
        ),
        make_rule(
            "bad_field",
            {"device_id": "temp", "field": "on", "op": "==", "value": True},
            [{"device_id": "lamp", "command": "on"}],
        ),
    ]
    client = make_client(tmp_path, rules)

    results = {item["rule_id"]: item for item in client.post("/api/rules/run").json()}

    assert results["disabled"]["matched"] is False
    assert results["disabled"]["message"] == "Правило выключено"
    assert results["missing_condition"]["matched"] is False
    assert results["missing_condition"]["message"] == "Устройство условия не найдено"
    assert results["bad_field"]["matched"] is False
    assert "Ошибка условия" in results["bad_field"]["message"]
    assert "нет поля" in results["bad_field"]["message"]

    action_results = results["missing_action"]
    assert action_results["matched"] is True
    assert action_results["results"][0] == {
        "device_id": "nope",
        "ok": False,
        "message": "Устройство не найдено",
    }
    assert action_results["results"][1]["ok"] is False
    assert "Датчик только показывает" in action_results["results"][1]["message"]
    assert "0 из 2" in action_results["message"]

    listed = {item["id"]: item for item in client.get("/api/rules").json()}
    assert listed["disabled"]["triggers"] == 0
    assert listed["missing_condition"]["triggers"] == 0
    assert listed["missing_action"]["triggers"] == 1
    assert client.get("/api/devices/lamp").json()["state"]["on"] is False

    events = client.get("/api/events").json()
    assert sum(1 for event in events if event["type"] == "rule") == 1


def test_rule_state_persists_but_stats_reset(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    rules = [
        make_rule(
            "lamp_on",
            {"device_id": "temp", "op": "<", "value": 100},
            [{"device_id": "lamp", "command": "on"}],
        )
    ]
    write_data(data_dir, rules)

    first_client = TestClient(create_app(data_dir))
    assert first_client.post("/api/simulate").status_code == 200

    second_client = TestClient(create_app(data_dir))
    assert second_client.get("/api/devices/lamp").json()["state"]["on"] is True
    rules_after = second_client.get("/api/rules").json()
    assert rules_after[0]["triggers"] == 0
    assert rules_after[0]["last_triggered"] is None


def test_invalid_rules_rejected(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    write_data(
        data_dir,
        [
            make_rule(
                "bad_op",
                {"device_id": "temp", "op": "~=", "value": 20},
                [{"device_id": "lamp", "command": "on"}],
            )
        ],
    )
    with pytest.raises(ValueError, match="операция условия"):
        create_app(data_dir)

    duplicate_dir = tmp_path / "dup"
    write_data(
        duplicate_dir,
        [
            make_rule(
                "same",
                {"device_id": "temp", "op": "<", "value": 30},
                [{"device_id": "lamp", "command": "on"}],
            ),
            make_rule(
                "same",
                {"device_id": "temp", "op": ">", "value": 20},
                [{"device_id": "lamp", "command": "off"}],
            ),
        ],
    )
    with pytest.raises(ValueError, match="описано дважды"):
        create_app(duplicate_dir)

    empty_actions_dir = tmp_path / "no_actions"
    write_data(
        empty_actions_dir,
        [make_rule("no_actions", {"device_id": "temp", "op": "<", "value": 30}, [])],
    )
    with pytest.raises(ValueError, match="непустой список actions"):
        create_app(empty_actions_dir)


def test_index_has_rules_controls(client: TestClient) -> None:
    html = client.get("/").text
    assert 'id="rules"' in html
    assert 'id="runRules"' in html
    assert "Правила" in html


def test_sensor_history_initial_and_after_simulate(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    response = client.get("/api/sensors/temp/history")
    assert response.status_code == 200
    history = response.json()
    assert history["device_id"] == "temp"
    assert history["name"] == "Температура"
    assert history["room"] == "Тест"
    assert history["metric"] == "temperature"
    assert history["unit"] == "°C"
    assert len(history["points"]) == 1
    assert history["points"][0]["value"] == 22.0
    datetime.fromisoformat(history["points"][0]["time"])

    monkeypatch.setattr("app.storage.random.uniform", lambda low, high: 0.5)
    monkeypatch.setattr("app.storage.random.random", lambda: 0.9)
    assert client.post("/api/simulate").status_code == 200

    history = client.get("/api/sensors/temp/history").json()
    assert [point["value"] for point in history["points"]] == [22.0, 22.5]
    times = [datetime.fromisoformat(point["time"]) for point in history["points"]]
    assert times[0] <= times[1]
    assert history["points"][-1]["value"] == client.get(
        "/api/devices/temp"
    ).json()["state"]["value"]


def test_motion_sensor_history(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    history = client.get("/api/sensors/motion/history").json()
    assert history["metric"] == "motion"
    assert history["unit"] == ""
    assert [point["value"] for point in history["points"]] == [0.0]

    monkeypatch.setattr("app.storage.random.random", lambda: 0.0)
    assert client.post("/api/simulate").status_code == 200

    history = client.get("/api/sensors/motion/history").json()
    assert [point["value"] for point in history["points"]] == [0.0, 1.0]


def test_sensor_history_limit_and_errors(client: TestClient) -> None:
    for _ in range(5):
        assert client.post("/api/simulate").status_code == 200

    full = client.get("/api/sensors/temp/history").json()
    assert len(full["points"]) == 6

    limited = client.get("/api/sensors/temp/history?limit=3").json()
    assert limited["points"] == full["points"][-3:]

    assert client.get("/api/sensors/temp/history?limit=0").status_code == 422
    assert client.get("/api/sensors/temp/history?limit=501").status_code == 422

    missing = client.get("/api/sensors/nope/history")
    assert missing.status_code == 404
    assert "Устройство не найдено" in missing.json()["detail"]

    lamp = client.get("/api/sensors/lamp/history")
    assert lamp.status_code == 400
    assert "только у датчиков" in lamp.json()["detail"]


def test_sensor_history_for_new_and_recreated_sensor(client: TestClient) -> None:
    created = create_device(
        client,
        "temperature_sensor",
        "Температура в гараже",
        "Гараж",
    )
    device_id = created["id"]
    assert device_id == "temperature_sensor_1"

    history = client.get(f"/api/sensors/{device_id}/history").json()
    assert [point["value"] for point in history["points"]] == [22.0]

    assert client.post("/api/simulate").status_code == 200
    history = client.get(f"/api/sensors/{device_id}/history").json()
    assert len(history["points"]) == 2

    assert client.delete(f"/api/devices/{device_id}").status_code == 200
    assert client.get(f"/api/sensors/{device_id}/history").status_code == 404

    recreated = create_device(
        client,
        "temperature_sensor",
        "Температура в гараже",
        "Гараж",
    )
    assert recreated["id"] == device_id
    history = client.get(f"/api/sensors/{device_id}/history").json()
    assert [point["value"] for point in history["points"]] == [22.0]


def test_sensor_history_is_in_memory(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    write_data(data_dir)

    first_client = TestClient(create_app(data_dir))
    assert first_client.post("/api/simulate").status_code == 200
    first_history = first_client.get("/api/sensors/temp/history").json()
    assert len(first_history["points"]) == 2

    second_client = TestClient(create_app(data_dir))
    second_history = second_client.get("/api/sensors/temp/history").json()
    assert len(second_history["points"]) == 1
    assert second_history["points"][0]["value"] == first_client.get(
        "/api/devices/temp"
    ).json()["state"]["value"]


def test_index_has_sensor_history_controls(client: TestClient) -> None:
    response = client.get("/static/app.js")
    assert response.status_code == 200
    assert "/history?limit=" in response.text
    assert "historyChart" in response.text
