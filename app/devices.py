from __future__ import annotations

import copy
import math
from typing import Any


DEVICE_TEMPLATES: dict[str, dict[str, Any]] = {
    "lamp": {
        "title": "Лампа",
        "type": "switch",
        "capabilities": ["switch"],
        "state": {"on": False},
    },
    "socket": {
        "title": "Розетка",
        "type": "switch",
        "capabilities": ["switch"],
        "state": {"on": False},
    },
    "dimmer": {
        "title": "Диммер",
        "type": "dimmer",
        "capabilities": ["switch", "brightness"],
        "state": {"on": False, "brightness": 50},
    },
    "temperature_sensor": {
        "title": "Датчик температуры",
        "type": "sensor",
        "capabilities": ["temperature"],
        "state": {"value": 22.0, "unit": "°C"},
    },
    "humidity_sensor": {
        "title": "Датчик влажности",
        "type": "sensor",
        "capabilities": ["humidity"],
        "state": {"value": 45.0, "unit": "%"},
    },
    "light_sensor": {
        "title": "Датчик освещённости",
        "type": "sensor",
        "capabilities": ["light"],
        "state": {"value": 300.0, "unit": "lx"},
    },
    "motion_sensor": {
        "title": "Датчик движения",
        "type": "motion",
        "capabilities": ["motion"],
        "state": {"motion": False, "value": False},
    },
}


def list_device_templates() -> list[dict[str, Any]]:
    """Возвращает каталог шаблонов для добавления устройств."""
    return [
        {
            "id": template_id,
            "title": template["title"],
            "type": template["type"],
            "capabilities": list(template["capabilities"]),
            "state": copy.deepcopy(template["state"]),
        }
        for template_id, template in DEVICE_TEMPLATES.items()
    ]


def is_number(value: Any) -> bool:
    """True для конечного числа, но не для bool, NaN и бесконечности."""
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return True
    return isinstance(value, float) and math.isfinite(value)


def apply_command(device: dict[str, Any], command: str, value: Any = None) -> str:
    """Меняет состояние устройства и возвращает короткое сообщение."""
    device_type = device["type"]
    state = device["state"]

    if device_type == "switch":
        if command == "on":
            state["on"] = True
        elif command == "off":
            state["on"] = False
        elif command == "toggle":
            state["on"] = not state.get("on", False)
        else:
            raise ValueError("Для выключателя доступны команды: on, off, toggle")

        return "Включено" if state["on"] else "Выключено"

    if device_type == "dimmer":
        if command == "on":
            state["on"] = True
            if state.get("brightness", 0) == 0:
                state["brightness"] = 100
        elif command == "off":
            state["on"] = False
        elif command == "toggle":
            state["on"] = not state.get("on", False)
            if state["on"] and state.get("brightness", 0) == 0:
                state["brightness"] = 100
        elif command == "set":
            if not is_number(value):
                raise ValueError("Для команды set нужно число от 0 до 100")
            if not 0 <= value <= 100:
                raise ValueError("Яркость должна быть от 0 до 100")

            brightness = int(value)
            state["brightness"] = brightness
            state["on"] = brightness > 0
        else:
            raise ValueError("Для диммера доступны команды: on, off, toggle, set")

        if state["on"]:
            return f"Включено, яркость {state.get('brightness', 0)}%"
        return "Выключено"

    if device_type in ("sensor", "motion"):
        raise ValueError("Датчик только показывает значения, управлять им нельзя")

    raise ValueError(f"Неизвестный тип устройства: {device_type}")
