"""Web Thing server: HTTPS REST + secure WebSocket (full resource design)."""
import asyncio
import hmac
import secrets
import time
from collections import OrderedDict
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import datetime
from pathlib import Path
from typing import Literal, Optional

from fastapi import (Depends, FastAPI, Header, HTTPException, Query, Request,
                     WebSocket, WebSocketDisconnect)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import config as cfg
from controller import ControllerError
from thing_description import SCHEMAS, SENSOR_SCHEMAS, build_td
from util import utc_now

STATIC = Path(__file__).parent / "static"
RID = Field(min_length=1, max_length=64)


class ModeBody(BaseModel):
    mode: Literal["AUTO", "FORCE_ON", "FORCE_OFF"]
    requestId: str = RID


class ReconcileBody(BaseModel):
    count: int = Field(ge=0, le=1000)
    reason: str = Field(min_length=1, max_length=200)
    requestId: str = RID


class CapacityBody(BaseModel):
    capacity: int = Field(ge=1, le=500)
    requestId: str = RID


class OffDelayBody(BaseModel):
    seconds: int = Field(ge=10, le=86400)
    requestId: str = RID


class EnergyConfigBody(BaseModel):
    lampPowerW: float = Field(ge=0, le=1000)
    systemOverheadW: float = Field(ge=0, le=1000)
    requestId: str = RID


class ShareBody(BaseModel):
    hours: int = Field(ge=1, le=168)


def stamp(payload: dict) -> dict:
    """Every response carries a timestamp."""
    return {**payload, "time": utc_now()}


def _iso(value: Optional[str]) -> Optional[str]:
    if value is not None:
        try:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            raise HTTPException(422, "use ISO-8601 timestamps, e.g. 2026-11-21T08:00:00Z")
    return value


def create_app(controller, tunnel=None) -> FastAPI:
    app = FastAPI(title="Smart Classroom Thing")
    # Compose: other web apps may READ (GET) from this Thing; changes (POST/PUT) stay same-origin only
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], allow_headers=["*"])
    seen: "OrderedDict[str, dict]" = OrderedDict()            # request-ID deduplication

    share_tokens, fails = {}, {}                  # temporary manager links; failed-login throttle

    def _auth(request, authorization, master_only):
        ip = request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "?")
        now = time.time()
        recent = [t for t in fails.get(ip, []) if now - t < 60]
        if len(recent) >= 10:
            raise HTTPException(429, "too many failed attempts; wait a minute")
        supplied = authorization.removeprefix("Bearer ").strip()
        master = hmac.compare_digest(supplied.encode(), cfg.MANAGER_TOKEN.encode())
        guest = not master_only and share_tokens.get(supplied, 0) > now
        if not (master or guest):
            fails[ip] = recent + [now]
            raise HTTPException(401, "manager token required")
        fails.pop(ip, None)

    def require_manager(request: Request, authorization: str = Header(default="")):
        _auth(request, authorization, False)

    def require_master(request: Request, authorization: str = Header(default="")):
        _auth(request, authorization, True)

    manager = [Depends(require_manager)]

    def execute_once(request_id, fn):
        if request_id in seen:
            return seen[request_id]
        try:
            result = stamp({"ok": True, "requestId": request_id, **controller.submit(fn).result(timeout=3)})
        except ControllerError as exc:
            raise HTTPException(409, str(exc))
        except FutureTimeout:
            raise HTTPException(503, "controller busy")
        seen[request_id] = result
        while len(seen) > 200:
            seen.popitem(last=False)
        return result

    # ---- root, dashboard ----
    @app.get("/")
    def thing_description(request: Request):
        return build_td(str(request.base_url))

    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/ui", include_in_schema=False)
    def dashboard():
        return FileResponse(STATIC / "index.html")

    # ---- properties ----
    def register_property(name):
        @app.get(f"/properties/{name}", name=name)
        def read():
            return stamp(controller.latest()[1][name])

    for prop in SCHEMAS:
        register_property(prop)

    @app.put("/properties/capacity", dependencies=manager)
    def put_capacity(body: CapacityBody):
        return execute_once(body.requestId, lambda: controller.set_capacity(body.capacity))

    @app.put("/properties/offDelay", dependencies=manager)
    def put_off_delay(body: OffDelayBody):
        return execute_once(body.requestId, lambda: controller.set_off_delay(body.seconds))

    # ---- sensors (diagnostics) ----
    def register_sensor(name):
        @app.get(f"/sensors/{name}", name="sensor_" + name)
        def read():
            return stamp(controller.latest()[1]["sensors"][name])

    for sensor in SENSOR_SCHEMAS:
        register_sensor(sensor)

    # ---- actions & auth ----
    @app.post("/actions/setMode", dependencies=manager)
    def set_mode(body: ModeBody):
        return execute_once(body.requestId, lambda: controller.set_mode(body.mode))

    @app.post("/actions/reconcileCount", dependencies=manager)
    def reconcile_count(body: ReconcileBody):
        return execute_once(body.requestId, lambda: controller.reconcile(body.count, body.reason))

    @app.post("/auth/login", dependencies=manager)
    def login():
        return stamp({"ok": True, "role": "manager"})

    @app.post("/auth/shareToken", dependencies=[Depends(require_master)])
    def share_token(body: ShareBody):
        """Share: temporary manager access for a colleague (expires, ends on restart)."""
        token = secrets.token_urlsafe(24)
        share_tokens[token] = time.time() + body.hours * 3600
        return stamp({"token": token, "expiresInHours": body.hours,
                      "publicUrl": tunnel.url if tunnel else None})

    @app.get("/info")
    def info():
        return {"publicUrl": tunnel.url if tunnel else None}

    # ---- Find: Thing Description discovery (W3C WoT Discovery) ----
    @app.get("/.well-known/wot")
    def well_known(request: Request):
        return build_td(str(request.base_url))

    @app.get("/things")
    def things(request: Request):
        return [build_td(str(request.base_url))]

    @app.get("/things/{thing_id}")
    def thing(thing_id: str, request: Request):
        td = build_td(str(request.base_url))
        if td["id"] != thing_id:
            raise HTTPException(404, "unknown thing")
        return td

    # ---- history ----
    @app.get("/history/occupancy")
    def history(from_: Optional[str] = Query(None, alias="from"), to: Optional[str] = None):
        return stamp({"history": controller.db.history(_iso(from_), _iso(to))})

    @app.get("/history/events")
    def event_history(from_: Optional[str] = Query(None, alias="from"), to: Optional[str] = None):
        return stamp({"events": controller.db.events(_iso(from_), _iso(to))})

    # ---- energy ----
    @app.get("/energy/daily")
    def energy_daily():
        return stamp({"days": controller.energy.days()})

    @app.get("/energy/weekly")
    def energy_weekly():
        return stamp({"weeks": controller.energy.weeks()})

    @app.get("/energy/cumulative")
    def energy_cumulative():
        return stamp(controller.energy.summary())

    @app.get("/energy/config")
    def energy_config():
        return stamp(controller.energy.config())

    @app.put("/energy/config", dependencies=manager)
    def put_energy_config(body: EnergyConfigBody):
        return execute_once(body.requestId,
                            lambda: controller.set_energy_config(body.lampPowerW, body.systemOverheadW))

    # ---- WebSocket event streams ----
    @app.websocket("/events/stateChanged")
    async def state_changed(ws: WebSocket):
        await ws.accept()
        last_seq, last_sent = -1, 0.0
        try:
            while True:
                seq, state = controller.latest()
                now = time.monotonic()
                if seq != last_seq or now - last_sent >= cfg.HEARTBEAT_S:
                    await ws.send_json({"seq": seq, "time": utc_now(), "fullState": state})
                    last_seq, last_sent = seq, now
                await asyncio.sleep(0.2)
        except (WebSocketDisconnect, RuntimeError):
            pass

    def register_stream(kind):
        @app.websocket(f"/events/{kind}", name="stream_" + kind)
        async def stream(ws: WebSocket):
            await ws.accept()
            last = controller.alert_seq                       # only events from now on
            try:
                while True:
                    current = controller.alert_seq
                    for event in controller.alerts_since(kind, last):
                        await ws.send_json(event)
                    last = current
                    await asyncio.sleep(0.5)
            except (WebSocketDisconnect, RuntimeError):
                pass

    for kind in ("uncertainty", "capacityAlert"):
        register_stream(kind)

    return app
