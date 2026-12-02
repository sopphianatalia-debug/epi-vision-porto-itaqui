"""Quem pode ver qual incidente. Regra única, usada por lista, detalhe, revisão, evidência, trabalhador e WebSocket.

- FUNCIONARIO: só incidentes do próprio código (claim `employee_code` do token).
- SUPERVISOR: só incidentes de funcionários cujo setor (do cadastro) está nos setores do token. Sem setores no
  token, ou setor desconhecido (cadastro fora do ar, funcionário inexistente): NÃO vê (falha fechada).
- OPERADOR: acompanha como antes (somente leitura; a imagem segue limitada ao que a regra de evidência permite).
- Sem login (INC_AUTH_MODE=off, só desenvolvimento): sem restrição.
O servidor decide; esconder na tela não é controle de acesso.
"""
from __future__ import annotations

from typing import Optional


def _norm(value) -> str:
    return (str(value) if value is not None else "").strip().upper()


def user_sectors(user: dict) -> set[str]:
    return {_norm(s) for s in (user.get("sectors") or ()) if _norm(s)}


def can_see_employee(user: Optional[dict], employee_id: Optional[str], directory) -> bool:
    if user is None:
        return True
    role = user.get("role")
    if role == "OPERADOR":
        return True
    if role == "FUNCIONARIO":
        code = user.get("employee_code")
        return bool(code) and employee_id == code
    if role == "SUPERVISOR":
        sectors = user_sectors(user)
        if not sectors or not employee_id:
            return False
        sector = directory.sector_of(employee_id)
        return sector is not None and _norm(sector) in sectors
    return False


def can_see(user: Optional[dict], incident, directory) -> bool:
    return can_see_employee(user, incident.employee_id, directory)
