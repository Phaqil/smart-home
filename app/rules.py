from __future__ import annotations

from typing import Any, Callable

RULE_OPERATORS: dict[str, Callable[[Any, Any], bool]] = {
    "<": lambda actual, expected: actual < expected,
    "<=": lambda actual, expected: actual <= expected,
    ">": lambda actual, expected: actual > expected,
    ">=": lambda actual, expected: actual >= expected,
    "==": lambda actual, expected: actual == expected,
    "!=": lambda actual, expected: actual != expected,
}


def validate_rules(rules: Any) -> None:
    """Проверяет структуру правил из rules.json и понятно ругается на опечатки."""
    if not isinstance(rules, list):
        raise ValueError("В rules.json поле rules должно быть списком")

    seen: set[str] = set()
    for rule in rules:
        if not isinstance(rule, dict):
            raise ValueError("Каждое правило должно быть объектом")

        rule_id = rule.get("id")
        if not isinstance(rule_id, str) or not rule_id.strip():
            raise ValueError("У правила не указан id")
        if rule_id in seen:
            raise ValueError(f"Правило {rule_id} описано дважды")
        seen.add(rule_id)

        name = rule.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"У правила {rule_id} не указано name")

        if "description" in rule and not isinstance(rule["description"], str):
            raise ValueError(f"Правило {rule_id}: description должно быть строкой")

        if "enabled" in rule and not isinstance(rule["enabled"], bool):
            raise ValueError(f"Правило {rule_id}: enabled должно быть true или false")

        when = rule.get("when")
        if not isinstance(when, dict):
            raise ValueError(f"Правило {rule_id}: нет условия when")

        device_id = when.get("device_id")
        if not isinstance(device_id, str) or not device_id.strip():
            raise ValueError(f"Правило {rule_id}: в when не указан device_id")

        operation = when.get("op")
        if operation not in RULE_OPERATORS:
            available = ", ".join(RULE_OPERATORS)
            raise ValueError(
                f"Правило {rule_id}: операция условия должна быть одной из: {available}"
            )

        if "value" not in when:
            raise ValueError(f"Правило {rule_id}: в when не указано value")

        if "field" in when and (
            not isinstance(when["field"], str) or not when["field"].strip()
        ):
            raise ValueError(f"Правило {rule_id}: field должно быть непустой строкой")

        actions = rule.get("actions")
        if not isinstance(actions, list) or not actions:
            raise ValueError(f"Правило {rule_id}: нужен непустой список actions")

        for action in actions:
            if not isinstance(action, dict):
                raise ValueError(f"Правило {rule_id}: действие должно быть объектом")

            action_device = action.get("device_id")
            if not isinstance(action_device, str) or not action_device.strip():
                raise ValueError(f"Правило {rule_id}: у действия не указан device_id")

            command = action.get("command")
            if not isinstance(command, str) or not command.strip():
                raise ValueError(f"Правило {rule_id}: у действия не указана command")


def evaluate_condition(device: dict[str, Any], condition: dict[str, Any]) -> bool:
    """Сверяет поле state устройства с условием правила."""
    operation = condition.get("op")
    comparator = RULE_OPERATORS.get(operation)
    if comparator is None:
        available = ", ".join(RULE_OPERATORS)
        raise ValueError(
            f"Неизвестная операция условия: {operation}. Доступны: {available}"
        )

    field = condition.get("field", "value")
    state = device.get("state", {})
    if field not in state:
        raise ValueError(f"У устройства «{device['name']}» нет поля «{field}»")

    actual = state[field]
    expected = condition.get("value")
    try:
        return bool(comparator(actual, expected))
    except TypeError:
        raise ValueError(f"Нельзя сравнить {actual!r} и {expected!r}")
