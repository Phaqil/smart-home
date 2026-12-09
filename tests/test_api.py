import json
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


def write_data(data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "devices.json").write_text(
        json.dumps(DEVICES, ensure_ascii=False),
        encoding="utf-8",
    )
    (data_dir / "scenarios.json").write_text(
        json.dumps(SCENARIOS, ensure_ascii=False),
        encoding="utf-8",
    )


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    data_dir = tmp_path / "data"
    write_data(data_dir)
    return TestClient(create_app(data_dir))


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
