from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.auth import current_user, machine_only
from app.access import can_see
from app.api.deps import get_service, get_workers
from app.api.schemas import (
    CreateIncidentResponse,
    EvaluationResultItem,
    IncidentOut,
    ReviewIn,
    RulesEvaluationIn,
    ViolationIn,
)
from app.domain.enums import Action
from app.observability.metrics import metrics
from app.workers import WorkerDirectory
from app.service import (
    IncidentAlreadyResolved,
    IncidentNotFound,
    IncidentService,
    InvalidReview,
    ReviewForbidden,
    InvalidViolation,
)

router = APIRouter()


@router.get("/health", tags=["health"])
def health():
    return {"status": "ok"}


@router.post("/incidents", response_model=CreateIncidentResponse, tags=["incidents"], dependencies=[Depends(machine_only)])
def create_incident(body: ViolationIn, response: Response, svc: IncidentService = Depends(get_service)):
    """Registra uma violação confirmada. Se já houver incidente ABERTO equivalente,
    não cria outro: deduplica (incrementa occurrence_count) e devolve o existente.
    HTTP 201 quando cria; 200 quando deduplica/atualiza."""
    try:
        incident, action = svc.record_violation(body.to_domain())
    except InvalidViolation as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    response.status_code = status.HTTP_201_CREATED if action == Action.CREATED else status.HTTP_200_OK
    return {**incident.to_dict(svc.now()), "action": action.value}


@router.get("/incidents", response_model=list[IncidentOut], tags=["incidents"])
def list_incidents(
    employee_id: Optional[str] = None,
    status: Optional[str] = None,
    severity: Optional[str] = None,
    ppe_type: Optional[str] = None,
    svc: IncidentService = Depends(get_service),
    user: Optional[dict] = Depends(current_user),
    directory: WorkerDirectory = Depends(get_workers),
):
    if user is not None and user["role"] == "FUNCIONARIO":
        employee_id = user["employee_code"]          # só os próprios, não importa o filtro pedido
    now = svc.now()
    found = svc.list(employee_id=employee_id, status=status, severity=severity, ppe_type=ppe_type)
    return [i.to_dict(now) for i in found if can_see(user, i, directory)]


@router.get("/incidents/{incident_id}", response_model=IncidentOut, tags=["incidents"])
def get_incident(incident_id: str, svc: IncidentService = Depends(get_service),
                 user: Optional[dict] = Depends(current_user), directory: WorkerDirectory = Depends(get_workers)):
    inc = svc.get(incident_id)
    if inc is None or not can_see(user, inc, directory):      # 404 igual: não revela que existe
        raise HTTPException(status_code=404, detail="Incidente não encontrado.")
    return inc.to_dict(svc.now())


@router.post("/incidents/{incident_id}/resolve", response_model=IncidentOut, tags=["incidents"], dependencies=[Depends(machine_only)])
def resolve_incident(incident_id: str, svc: IncidentService = Depends(get_service)):
    try:
        inc = svc.resolve_incident(incident_id)
    except IncidentNotFound:
        raise HTTPException(status_code=404, detail="Incidente não encontrado.")
    except IncidentAlreadyResolved:
        raise HTTPException(status_code=409, detail="Incidente já resolvido.")
    return inc.to_dict(svc.now())


@router.post("/incidents/{incident_id}/review", response_model=IncidentOut, tags=["incidents"])
def review_incident(incident_id: str, body: ReviewIn, svc: IncidentService = Depends(get_service),
                    user: Optional[dict] = Depends(current_user), directory: WorkerDirectory = Depends(get_workers)):
    """Parecer humano (CONFIRMED | DISMISSED | INSUFFICIENT_EVIDENCE) com justificativa e revisor.
    Com login (INC_AUTH_MODE=required), só o SUPERVISOR decide; o operador acompanha (leitura).
    Não altera OPEN/RESOLVED nem a conformidade, que continua sendo decidida pelo Rules Engine."""
    # Com login, o revisor é quem está autenticado (o campo `reviewer` do corpo é ignorado).
    if user is not None:
        if user["role"] != "SUPERVISOR":
            raise HTTPException(status_code=403, detail="Somente o supervisor decide a revisão; o operador acompanha.")
        target = svc.get(incident_id)
        if target is not None and not can_see(user, target, directory):     # fora dos setores dele
            raise HTTPException(status_code=404, detail="Incidente não encontrado.")
        reviewer, role, verified = user["username"], user["role"], True
    else:
        reviewer, role, verified = body.reviewer or "", None, False
    try:
        inc = svc.review_incident(incident_id, body.decision, body.note, reviewer, role=role, verified=verified)
    except ReviewForbidden as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except IncidentNotFound:
        raise HTTPException(status_code=404, detail="Incidente não encontrado.")
    except InvalidReview as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return inc.to_dict(svc.now())


@router.post("/incidents/evaluations", response_model=list[EvaluationResultItem], tags=["incidents"], dependencies=[Depends(machine_only)])
def process_evaluation(body: RulesEvaluationIn, svc: IncidentService = Depends(get_service)):
    """FASE 3.5 — integração ponta-a-ponta.

    Único endpoint novo desta fase. Não reimplementa nenhuma regra de negócio:
    apenas expõe via HTTP o método `IncidentService.process_evaluation`, que já
    existia e já era testado (abre/deduplica/idempotência/auto-resolve). Sem
    este endpoint, o comportamento de auto-resolução ao voltar a COMPLIANT e o
    fechamento de EPIs que deixaram de estar em violação não seriam acionáveis
    via API — só POST /incidents (abre 1 violação) e POST /incidents/{id}/resolve
    (resolve por id) existiam, e nenhum dos dois cobre esse fluxo agregado.
    Espera o dict de ComplianceEvaluation do Rules Engine; source_cameras deve
    ser preenchido pela camada de integração a partir do EmployeeSafetyState do
    FusionService antes de enviar (o Rules Engine não carrega essa informação).
    """
    now = svc.now()
    results = svc.process_evaluation(body.to_domain())
    return [{"action": action.value, "incident": inc.to_dict(now)} for inc, action in results]


@router.get("/incidents/metrics/snapshot", tags=["observability"])
def incident_metrics():
    return metrics.snapshot()
