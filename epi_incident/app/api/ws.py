"""
WebSocket de eventos de incidente: ws://.../api/v1/ws/incidents

Ao conectar, recebe {"type":"SNAPSHOT","incidents":[...abertos...]}; depois recebe cada evento do
barramento (INCIDENT_CREATED / UPDATED / RESOLVED / REVIEWED) como {"type": "...", ...payload}.
É só difusão: não decide nada e não altera incidentes. O cliente deve manter uma consulta REST
periódica como reserva (a conexão pode cair).
"""
from __future__ import annotations

import asyncio
import threading
from typing import Optional

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from app.access import can_see, can_see_employee
from app.api.deps import get_hub, get_service, get_workers
from app.auth import verify_token
from app.config import get_settings
from app.workers import WorkerDirectory

router = APIRouter()


class WsHub:
    """Ponte entre o EventBus (síncrono, chamado de threads) e os clientes WebSocket (asyncio)."""

    def __init__(self) -> None:
        self._clients: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = set()
        self._lock = threading.Lock()

    def subscribe(self) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue]:
        item = (asyncio.get_running_loop(), asyncio.Queue(maxsize=200))
        with self._lock:
            self._clients.add(item)
        return item

    def unsubscribe(self, item) -> None:
        with self._lock:
            self._clients.discard(item)

    @property
    def clients(self) -> int:
        with self._lock:
            return len(self._clients)

    def on_event(self, event_type, payload: dict) -> None:
        """Handler do EventBus. Nunca levanta erro (não pode derrubar o serviço)."""
        message = {"type": getattr(event_type, "value", str(event_type)), **payload}
        with self._lock:
            targets = list(self._clients)
        for loop, queue in targets:
            try:
                loop.call_soon_threadsafe(self._offer, queue, message)
            except RuntimeError:  # loop fechado
                pass

    @staticmethod
    def _offer(queue: asyncio.Queue, message: dict) -> None:
        if queue.full():          # cliente lento: descarta o mais antigo, mantém o fluxo
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        queue.put_nowait(message)


@router.websocket("/ws/incidents")
async def incidents_ws(ws: WebSocket, token: Optional[str] = None,
                       directory: WorkerDirectory = Depends(get_workers)):
    """Com INC_AUTH_MODE=required, exige ?token=<JWT do epi_auth> (o navegador não manda cabeçalho no WebSocket).
    Cada cliente só recebe o que pode ver (mesma regra do REST: funcionário o próprio, supervisor os setores dele)."""
    user = None
    if get_settings().auth_mode == "required":
        user = verify_token(token) if token else None
        if user is None:
            await ws.close(code=4401)
            return
    svc = get_service()
    hub = get_hub()
    await ws.accept()
    sub = hub.subscribe()
    try:
        now = svc.now()
        visible = await asyncio.to_thread(
            lambda: [i.to_dict(now) for i in svc.list(status="OPEN") if can_see(user, i, directory)])
        await ws.send_json({"type": "SNAPSHOT", "incidents": visible})
        while True:
            message = await sub[1].get()
            # consulta de setor pode ir ao cadastro (rede): fora do laço de eventos
            if await asyncio.to_thread(can_see_employee, user, message.get("employee_id"), directory):
                await ws.send_json(message)
    except WebSocketDisconnect:
        pass
    finally:
        hub.unsubscribe(sub)
