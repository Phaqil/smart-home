from __future__ import annotations

from typing import Any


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
            if not isinstance(value, (int, float)):
                raise ValueError("Для команды set нужно число от 0 до 100")

            brightness = int(value)
            if not 0 <= brightness <= 100:
                raise ValueError("Яркость должна быть от 0 до 100")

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
