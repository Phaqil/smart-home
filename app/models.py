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


class SimulateResult(BaseModel):
    message: str
    devices: list[Device]


class Event(BaseModel):
    time: str
    type: str
    message: str
