from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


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
