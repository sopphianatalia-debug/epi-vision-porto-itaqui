"""Nome, cargo e setor do trabalhador do incidente. Só o supervisor consulta; o operador vê apenas o código."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException

from app.access import user_sectors
from app.api.deps import get_workers
from app.auth import current_user
from app.workers import DirectoryDisabled, DirectoryUnavailable, WorkerDirectory, WorkerNotFound

router = APIRouter(tags=["workers"])


@router.get("/workers/{employee_code}")
def worker(employee_code: str, user: Optional[dict] = Depends(current_user),
           directory: WorkerDirectory = Depends(get_workers)):
    if user is None:
        raise HTTPException(status_code=503, detail="Consulta de trabalhador exige login ativo (INC_AUTH_MODE=required).")
    if user["role"] != "SUPERVISOR":
        raise HTTPException(status_code=403, detail="Somente supervisor.")
    try:
        data = directory.lookup(employee_code)
        sector = (data.get("sector") or "").strip().upper()
        if not sector or sector not in user_sectors(user):        # fora dos setores dele (ou sem setor): não revela
            raise WorkerNotFound(employee_code)
        return data
    except WorkerNotFound:
        raise HTTPException(status_code=404, detail="Trabalhador não encontrado no cadastro.")
    except DirectoryDisabled as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except DirectoryUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc))
