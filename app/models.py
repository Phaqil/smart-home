from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator


class DeviceTemplate(BaseModel):
    id: str
    title: str
    type: str
    capabilities: list[str] = Field(default_factory=list)
    state: dict[str, Any] = Field(default_factory=dict)


class DeviceCreate(BaseModel):
    template: str = Field(min_length=1)
    name: str = Field(min_length=1, max_length=80)
    room: str = Field(min_length=1, max_length=80)

    @field_validator("template", "name", "room")
    @classmethod
    def strip_and_check(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Поле не может быть пустым")
        return value


class Device(BaseModel):
    id: str
    name: str
    type: str
    room: str
    capabilities: list[str] = Field(default_factory=list)
    state: dict[str, Any] = Field(default_factory=dict)


class CommandRequest(BaseModel):
    command: str
    value: Any | None = None


class CommandResult(BaseModel):
    device: Device
    message: str


class DeleteDeviceResult(BaseModel):
    device: Device
    message: str


class RoomSummary(BaseModel):
    name: str
    devices: int
    sensors: int
    actuators: int
    on: int


class RoomCommandItem(BaseModel):
    device_id: str
    device_name: str
    ok: bool
    message: str


class RoomCommandResult(BaseModel):
    room: str
    command: str
    results: list[RoomCommandItem]
    message: str


class ScenarioAction(BaseModel):
    device_id: str
    command: str
    value: Any | None = None


class Scenario(BaseModel):
    id: str
    name: str
    description: str = ""
    actions: list[ScenarioAction] = Field(default_factory=list)


class ScenarioResult(BaseModel):
    scenario_id: str
    scenario_name: str
    results: list[dict[str, Any]]


class RuleCondition(BaseModel):
    device_id: str
    op: str
    value: Any
    field: str = "value"


class RuleAction(BaseModel):
    device_id: str
    command: str
    value: Any | None = None


class Rule(BaseModel):
    id: str
    name: str
    description: str = ""
    enabled: bool = True
    when: RuleCondition
    actions: list[RuleAction] = Field(default_factory=list)
    triggers: int = 0
    last_triggered: str | None = None


class RuleRunResult(BaseModel):
    rule_id: str
    rule_name: str
    matched: bool
    results: list[dict[str, Any]] = Field(default_factory=list)
    message: str


class SimulateResult(BaseModel):
    message: str
    devices: list[Device]
    rules: list[RuleRunResult] = Field(default_factory=list)


class HistoryPoint(BaseModel):
    time: str
    value: float


class SensorHistory(BaseModel):
    device_id: str
    name: str
    room: str
    metric: str
    unit: str = ""
    points: list[HistoryPoint] = Field(default_factory=list)


class Event(BaseModel):
    time: str
    type: str
    message: str
