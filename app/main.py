from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .models import (
    CommandRequest,
    CommandResult,
    DeleteDeviceResult,
    Device,
    DeviceCreate,
    DeviceTemplate,
    Event,
    RoomCommandResult,
    RoomSummary,
    Rule,
    RuleRunResult,
    Scenario,
    ScenarioResult,
    SensorHistory,
    SimulateResult,
)
from .storage import Storage

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"


def create_app(data_dir: Path | None = None) -> FastAPI:
    app = FastAPI(
        title="Умный дом",
        version="0.1.0",
        description="Учебный API умного дома. Устройства пока работают в mock-режиме.",
    )

    storage = Storage(data_dir or BASE_DIR / "data")
    app.state.storage = storage

    # Чтобы потом можно было спокойно дергать API с Android-приложения.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/devices", response_model=list[Device])
    def list_devices() -> list[dict]:
        return storage.list_devices()

    @app.get("/api/device-templates", response_model=list[DeviceTemplate])
    def list_device_templates() -> list[dict]:
        return storage.list_device_templates()

    @app.post("/api/devices", response_model=Device, status_code=201)
    def create_device(request: DeviceCreate) -> dict:
        try:
            return storage.create_device(request.template, request.name, request.room)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))

    @app.get("/api/devices/{device_id}", response_model=Device)
    def get_device(device_id: str) -> dict:
        device = storage.get_device(device_id)
        if device is None:
            raise HTTPException(status_code=404, detail="Устройство не найдено")
        return device

    @app.delete("/api/devices/{device_id}", response_model=DeleteDeviceResult)
    def delete_device(device_id: str) -> dict:
        try:
            device = storage.delete_device(device_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Устройство не найдено")
        return {"device": device, "message": "Устройство удалено"}

    @app.post("/api/devices/{device_id}/commands", response_model=CommandResult)
    def send_command(device_id: str, request: CommandRequest) -> dict:
        try:
            device, message = storage.command(device_id, request.command, request.value)
        except KeyError:
            raise HTTPException(status_code=404, detail="Устройство не найдено")
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))

        return {"device": device, "message": message}

    @app.get("/api/rooms", response_model=list[RoomSummary])
    def list_rooms() -> list[dict]:
        return storage.list_rooms()

    @app.post("/api/rooms/{room}/commands", response_model=RoomCommandResult)
    def send_room_command(room: str, request: CommandRequest) -> dict:
        try:
            return storage.command_room(room, request.command, request.value)
        except KeyError:
            raise HTTPException(status_code=404, detail="Комната не найдена")
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))

    @app.get("/api/sensors", response_model=list[Device])
    def list_sensors() -> list[dict]:
        return storage.list_sensors()

    @app.get("/api/sensors/{device_id}/history", response_model=SensorHistory)
    def get_sensor_history(
        device_id: str,
        limit: int = Query(default=50, ge=1, le=500),
    ) -> dict:
        try:
            return storage.get_sensor_history(device_id, limit)
        except KeyError:
            raise HTTPException(status_code=404, detail="Устройство не найдено")
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))

    @app.get("/api/rules", response_model=list[Rule])
    def list_rules() -> list[dict]:
        return storage.list_rules()

    @app.post("/api/rules/run", response_model=list[RuleRunResult])
    def run_rules() -> list[dict]:
        return storage.evaluate_rules()

    @app.post("/api/rules/{rule_id}/run", response_model=RuleRunResult)
    def run_rule(rule_id: str) -> dict:
        try:
            return storage.run_rule(rule_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Правило не найдено")

    @app.post("/api/simulate", response_model=SimulateResult)
    def simulate_sensors() -> dict:
        devices = storage.simulate_sensors()
        rules = storage.evaluate_rules()
        return {
            "message": "Показания датчиков обновлены",
            "devices": devices,
            "rules": rules,
        }

    @app.get("/api/scenarios", response_model=list[Scenario])
    def list_scenarios() -> list[dict]:
        return storage.list_scenarios()

    @app.post("/api/scenarios/{scenario_id}/run", response_model=ScenarioResult)
    def run_scenario(scenario_id: str) -> dict:
        try:
            return storage.run_scenario(scenario_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Сценарий не найден")

    @app.get("/api/events", response_model=list[Event])
    def list_events(limit: int = Query(default=20, ge=1, le=100)) -> list[dict]:
        return storage.list_events(limit)

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    return app


app = create_app()
