from __future__ import annotations

import copy
import json
import random
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from .devices import DEVICE_TEMPLATES, apply_command, list_device_templates
from .rules import evaluate_condition, validate_rules

ACTUATOR_TYPES = ("switch", "dimmer")
SENSOR_TYPES = ("sensor", "motion")
ROOM_COMMANDS = ("on", "off", "toggle", "set")
HISTORY_LIMIT = 500


class Storage:
    """Простое хранилище на JSON-файлах.

    devices.json — список устройств: его можно менять и через API, и руками.
    scenarios.json — сценарии, его правим руками.
    state.json — текущее состояние, его проект создаёт сам.
    """

    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.devices_path = self.data_dir / "devices.json"
        self.scenarios_path = self.data_dir / "scenarios.json"
        self.rules_path = self.data_dir / "rules.json"
        self.state_path = self.data_dir / "state.json"

        self._lock = threading.RLock()
        self._events: list[dict[str, Any]] = []

        self.devices = self._read_json(self.devices_path)["devices"]
        self.scenarios = self._read_json(self.scenarios_path)["scenarios"]
        self.rules = self._read_json(self.rules_path).get("rules", [])
        validate_rules(self.rules)
        self._rule_stats: dict[str, dict[str, Any]] = {}
        self._history: dict[str, list[dict[str, Any]]] = {}
        self._load_state()
        for device in self.devices:
            if device["type"] in SENSOR_TYPES:
                self._record_history(device)

    def _read_json(self, path: Path) -> dict[str, Any]:
        if not path.exists():
            raise FileNotFoundError(f"Нет файла {path}")

        with path.open(encoding="utf-8") as file:
            return json.load(file)

    def _load_state(self) -> None:
        if not self.state_path.exists():
            self._save_state()
            return

        saved = self._read_json(self.state_path).get("devices", {})
        for device in self.devices:
            if device["id"] in saved:
                device["state"] = saved[device["id"]]

    def _save_devices(self) -> None:
        data = {"devices": self.devices}
        tmp_path = self.devices_path.with_suffix(".tmp")
        tmp_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        tmp_path.replace(self.devices_path)

    def _save_state(self) -> None:
        state = {"devices": {device["id"]: device["state"] for device in self.devices}}
        tmp_path = self.state_path.with_suffix(".tmp")
        tmp_path.write_text(
            json.dumps(state, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        tmp_path.replace(self.state_path)

    def _add_event(self, event_type: str, message: str) -> None:
        self._events.append(
            {
                "time": datetime.now().astimezone().isoformat(timespec="seconds"),
                "type": event_type,
                "message": message,
            }
        )
        self._events = self._events[-100:]

    def list_devices(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self.devices)

    def list_device_templates(self) -> list[dict[str, Any]]:
        return list_device_templates()

    def create_device(self, template_id: str, name: str, room: str) -> dict[str, Any]:
        with self._lock:
            template = DEVICE_TEMPLATES.get(template_id)
            if template is None:
                available = ", ".join(DEVICE_TEMPLATES)
                raise ValueError(
                    f"Неизвестный шаблон устройства: {template_id}. Доступны: {available}"
                )

            device_id = self._next_device_id(template_id)
            device = {
                "id": device_id,
                "name": name,
                "type": template["type"],
                "room": room,
                "capabilities": list(template["capabilities"]),
                "state": copy.deepcopy(template["state"]),
            }
            self.devices.append(device)
            self._save_devices()
            self._save_state()
            self._add_event("device", f"Добавлено устройство «{name}» ({device_id})")
            if device["type"] in SENSOR_TYPES:
                self._record_history(device)
            return copy.deepcopy(device)

    def delete_device(self, device_id: str) -> dict[str, Any]:
        with self._lock:
            device = self._find_device(device_id)
            if device is None:
                raise KeyError(device_id)

            deleted = copy.deepcopy(device)
            self.devices.remove(device)
            self._history.pop(device_id, None)
            self._save_devices()
            self._save_state()
            self._add_event(
                "device",
                f"Удалено устройство «{deleted['name']}» ({device_id})",
            )
            return deleted

    def get_device(self, device_id: str) -> dict[str, Any] | None:
        with self._lock:
            device = self._find_device(device_id)
            return copy.deepcopy(device) if device else None

    def list_sensors(self) -> list[dict[str, Any]]:
        with self._lock:
            sensors = [
                device
                for device in self.devices
                if device["type"] in SENSOR_TYPES
            ]
            return copy.deepcopy(sensors)

    def get_sensor_history(self, device_id: str, limit: int = 50) -> dict[str, Any]:
        with self._lock:
            device = self._find_device(device_id)
            if device is None:
                raise KeyError(device_id)
            if device["type"] not in SENSOR_TYPES:
                raise ValueError("История показаний есть только у датчиков")

            capabilities = device.get("capabilities") or []
            metric = capabilities[0] if capabilities else "value"
            points = self._history.get(device_id, [])
            return {
                "device_id": device["id"],
                "name": device["name"],
                "room": device["room"],
                "metric": metric,
                "unit": device.get("state", {}).get("unit", ""),
                "points": copy.deepcopy(points[-limit:]),
            }

    def list_rooms(self) -> list[dict[str, Any]]:
        with self._lock:
            rooms: dict[str, dict[str, Any]] = {}
            for device in self.devices:
                name = device["room"]
                summary = rooms.setdefault(
                    name,
                    {
                        "name": name,
                        "devices": 0,
                        "sensors": 0,
                        "actuators": 0,
                        "on": 0,
                    },
                )
                summary["devices"] += 1
                if device["type"] in ACTUATOR_TYPES:
                    summary["actuators"] += 1
                    if device.get("state", {}).get("on"):
                        summary["on"] += 1
                else:
                    summary["sensors"] += 1

            return sorted(
                (copy.deepcopy(room) for room in rooms.values()),
                key=lambda room: room["name"].lower(),
            )

    def command_room(
        self,
        room: str,
        command: str,
        value: Any = None,
    ) -> dict[str, Any]:
        with self._lock:
            target = room.strip().casefold()
            devices = [
                device
                for device in self.devices
                if device.get("room", "").strip().casefold() == target
            ]
            if not devices:
                raise KeyError(room)

            canonical = devices[0]["room"]

            if command not in ROOM_COMMANDS:
                raise ValueError(
                    "Для комнаты доступны команды: on, off, toggle, set"
                )
            if command == "set":
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError("Для команды set нужно число от 0 до 100")
                if not 0 <= int(value) <= 100:
                    raise ValueError("Яркость должна быть от 0 до 100")

            results: list[dict[str, Any]] = []
            for device in devices:
                if device["type"] not in ACTUATOR_TYPES:
                    continue

                try:
                    message = apply_command(device, command, value)
                    results.append(
                        {
                            "device_id": device["id"],
                            "device_name": device["name"],
                            "ok": True,
                            "message": message,
                        }
                    )
                except ValueError as error:
                    results.append(
                        {
                            "device_id": device["id"],
                            "device_name": device["name"],
                            "ok": False,
                            "message": str(error),
                        }
                    )

            if results:
                ok_count = sum(1 for item in results if item["ok"])
                message = f"Комната «{canonical}»: выполнено {ok_count} из {len(results)}"
                event_message = f"{message} (команда {command})"
            else:
                message = f"В комнате «{canonical}» нет устройств, которыми можно управлять"
                event_message = f"{message} (команда {command})"

            self._save_state()
            self._add_event("room", event_message)
            return {
                "room": canonical,
                "command": command,
                "results": results,
                "message": message,
            }

    def list_scenarios(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self.scenarios)

    def command(
        self,
        device_id: str,
        command: str,
        value: Any = None,
    ) -> tuple[dict[str, Any], str]:
        with self._lock:
            device = self._find_device(device_id)
            if device is None:
                raise KeyError(device_id)

            message = apply_command(device, command, value)
            self._save_state()
            self._add_event("command", f"{device['name']}: {command} — {message}")
            return copy.deepcopy(device), message

    def run_scenario(self, scenario_id: str) -> dict[str, Any]:
        with self._lock:
            scenario = self._find_scenario(scenario_id)
            if scenario is None:
                raise KeyError(scenario_id)

            results: list[dict[str, Any]] = []
            for action in scenario.get("actions", []):
                device = self._find_device(action["device_id"])
                if device is None:
                    results.append(
                        {
                            "device_id": action["device_id"],
                            "ok": False,
                            "message": "Устройство не найдено",
                        }
                    )
                    continue

                try:
                    message = apply_command(
                        device,
                        action["command"],
                        action.get("value"),
                    )
                    results.append(
                        {
                            "device_id": device["id"],
                            "device_name": device["name"],
                            "ok": True,
                            "message": message,
                        }
                    )
                except ValueError as error:
                    results.append(
                        {
                            "device_id": device["id"],
                            "device_name": device["name"],
                            "ok": False,
                            "message": str(error),
                        }
                    )

            self._save_state()
            self._add_event("scenario", f"Сценарий «{scenario['name']}» выполнен")
            return {
                "scenario_id": scenario["id"],
                "scenario_name": scenario["name"],
                "results": results,
            }

    def list_rules(self) -> list[dict[str, Any]]:
        with self._lock:
            result: list[dict[str, Any]] = []
            for rule in self.rules:
                item = copy.deepcopy(rule)
                item.setdefault("description", "")
                item.setdefault("enabled", True)
                stats = self._rule_stats.get(
                    rule["id"],
                    {"triggers": 0, "last_triggered": None},
                )
                item["triggers"] = stats["triggers"]
                item["last_triggered"] = stats["last_triggered"]
                result.append(item)
            return result

    def run_rule(self, rule_id: str) -> dict[str, Any]:
        with self._lock:
            rule = self._find_rule(rule_id)
            if rule is None:
                raise KeyError(rule_id)
            return self._run_rule(rule)

    def evaluate_rules(self) -> list[dict[str, Any]]:
        with self._lock:
            return [self._run_rule(rule) for rule in self.rules]

    def _run_rule(self, rule: dict[str, Any]) -> dict[str, Any]:
        rule_id = rule["id"]
        name = rule["name"]
        matched = False
        results: list[dict[str, Any]] = []

        if not rule.get("enabled", True):
            message = "Правило выключено"
        else:
            condition = rule["when"]
            condition_device = self._find_device(condition["device_id"])
            if condition_device is None:
                message = "Устройство условия не найдено"
            else:
                try:
                    matched = evaluate_condition(condition_device, condition)
                except ValueError as error:
                    message = f"Ошибка условия: {error}"
                else:
                    if not matched:
                        message = "Условие не выполнено"
                    else:
                        for action in rule["actions"]:
                            device = self._find_device(action["device_id"])
                            if device is None:
                                results.append(
                                    {
                                        "device_id": action["device_id"],
                                        "ok": False,
                                        "message": "Устройство не найдено",
                                    }
                                )
                                continue

                            try:
                                action_message = apply_command(
                                    device,
                                    action["command"],
                                    action.get("value"),
                                )
                                results.append(
                                    {
                                        "device_id": device["id"],
                                        "device_name": device["name"],
                                        "ok": True,
                                        "message": action_message,
                                    }
                                )
                            except ValueError as error:
                                results.append(
                                    {
                                        "device_id": device["id"],
                                        "device_name": device["name"],
                                        "ok": False,
                                        "message": str(error),
                                    }
                                )

                        ok_count = sum(1 for item in results if item["ok"])
                        message = (
                            f"Правило «{name}» сработало: "
                            f"выполнено {ok_count} из {len(results)}"
                        )
                        stats = self._rule_stats.setdefault(
                            rule_id,
                            {"triggers": 0, "last_triggered": None},
                        )
                        stats["triggers"] += 1
                        stats["last_triggered"] = (
                            datetime.now()
                            .astimezone()
                            .isoformat(timespec="seconds")
                        )
                        self._save_state()
                        self._add_event("rule", message)

        return {
            "rule_id": rule_id,
            "rule_name": name,
            "matched": matched,
            "results": results,
            "message": message,
        }

    def simulate_sensors(self) -> list[dict[str, Any]]:
        with self._lock:
            updated: list[dict[str, Any]] = []

            for device in self.devices:
                if device["type"] == "sensor":
                    self._simulate_sensor(device)
                    self._record_history(device)
                    updated.append(device)
                elif device["type"] == "motion":
                    motion = random.random() < 0.2
                    device["state"]["motion"] = motion
                    device["state"]["value"] = motion
                    self._record_history(device)
                    updated.append(device)

            self._save_state()
            self._add_event("sensors", "Значения датчиков обновлены")
            return copy.deepcopy(updated)

    def list_events(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._events[-limit:])

    def _simulate_sensor(self, device: dict[str, Any]) -> None:
        capabilities = device.get("capabilities") or ["value"]
        metric = capabilities[0]
        state = device["state"]
        value = float(state.get("value", 0))

        if metric == "temperature":
            value = min(30.0, max(16.0, value + random.uniform(-0.4, 0.4)))
        elif metric == "humidity":
            value = min(80.0, max(25.0, value + random.uniform(-2.0, 2.0)))
        elif metric == "light":
            value = min(1000.0, max(0.0, value + random.uniform(-40.0, 40.0)))
        else:
            value = value + random.uniform(-1.0, 1.0)

        state["value"] = round(value, 1)

    def _record_history(self, device: dict[str, Any]) -> None:
        state = device.get("state", {})
        if device["type"] == "motion":
            value = 1.0 if state.get("motion") else 0.0
        else:
            try:
                value = float(state.get("value", 0))
            except (TypeError, ValueError):
                value = 0.0

        points = self._history.setdefault(device["id"], [])
        points.append(
            {
                "time": datetime.now().astimezone().isoformat(timespec="seconds"),
                "value": value,
            }
        )
        del points[:-HISTORY_LIMIT]

    def _next_device_id(self, base: str) -> str:
        existing = {device["id"] for device in self.devices}
        number = 1
        while f"{base}_{number}" in existing:
            number += 1
        return f"{base}_{number}"

    def _find_device(self, device_id: str) -> dict[str, Any] | None:
        for device in self.devices:
            if device["id"] == device_id:
                return device
        return None

    def _find_scenario(self, scenario_id: str) -> dict[str, Any] | None:
        for scenario in self.scenarios:
            if scenario["id"] == scenario_id:
                return scenario
        return None

    def _find_rule(self, rule_id: str) -> dict[str, Any] | None:
        for rule in self.rules:
            if rule["id"] == rule_id:
                return rule
        return None
