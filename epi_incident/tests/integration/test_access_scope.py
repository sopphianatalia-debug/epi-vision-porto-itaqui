"""Controle de acesso por papel: funcionário só o próprio; supervisor só o setor dele; operador como antes."""
import pytest

from app.api.deps import get_workers
from app.main import app
from tests.conftest import PREFIX, FakeDirectory
from tests.integration.test_api import _body
from tests.integration.test_auth_mode import tok
from tests.integration.test_evidence import DET, b64, ev, png  # noqa: F401  (fixture `ev`)

CAIS, PIER = "CAIS_2", "PIER_BORDO"
SECTORS = {"FUNC-A": CAIS, "FUNC-A2": CAIS, "FUNC-B": PIER, "FUNC-X": None}


@pytest.fixture
def world(ev):  # noqa: F811
    from app.api.deps import get_service
    client, svc = ev
    get_service.cache_clear()                      # serviço novo por teste (senão a deduplicação reaproveita incidentes)
    app.dependency_overrides[get_workers] = lambda: FakeDirectory(SECTORS, default=None)
    ids = {}
    for code in ("FUNC-A", "FUNC-A2", "FUNC-B", "FUNC-X"):
        ids[code] = client.post(f"{PREFIX}/incidents", json=_body(employee_id=code, evaluation_id="E-" + code)).json()["incident_id"]
    yield client, ids, svc
    app.dependency_overrides.pop(get_workers, None)
    get_service.cache_clear()


def _list(client, headers, **params):
    r = client.get(f"{PREFIX}/incidents", headers=headers, params=params)
    assert r.status_code == 200
    return sorted(i["employee_id"] for i in r.json())


def _fun(code):
    return tok("joao", "FUNCIONARIO", "João", employee_code=code)


def _sup(*sectors):
    return tok("ana", "SUPERVISOR", "Ana", sectors=list(sectors))


# ------------------------------------------------------------------ funcionário
def test_employee_lists_only_own_incidents_even_if_filter_asks_for_another(world):
    client, ids, _ = world
    assert _list(client, _fun("FUNC-A")) == ["FUNC-A"]
    assert _list(client, _fun("FUNC-A"), employee_id="FUNC-B") == ["FUNC-A"]


def test_employee_cannot_open_someone_elses_incident(world):
    client, ids, _ = world
    assert client.get(f"{PREFIX}/incidents/{ids['FUNC-A']}", headers=_fun("FUNC-A")).status_code == 200
    other = client.get(f"{PREFIX}/incidents/{ids['FUNC-A2']}", headers=_fun("FUNC-A"))     # mesmo setor, outra pessoa
    assert other.status_code == 404
    missing = client.get(f"{PREFIX}/incidents/INC-999999", headers=_fun("FUNC-A"))
    assert other.json() == missing.json()                          # não revela se existe


def test_employee_cannot_review_or_see_workers(world):
    client, ids, _ = world
    r = client.post(f"{PREFIX}/incidents/{ids['FUNC-A']}/review", headers=_fun("FUNC-A"),
                    json={"decision": "DISMISSED", "note": "foi um engano meu"})
    assert r.status_code == 403
    assert client.get(f"{PREFIX}/workers/FUNC-A", headers=_fun("FUNC-A")).status_code == 403


def test_employee_token_without_code_is_rejected(world):
    client, _, _ = world
    assert client.get(f"{PREFIX}/incidents", headers=tok("x", "FUNCIONARIO", "Sem código")).status_code == 401


def test_employee_sees_own_evidence_read_only_and_access_is_logged(world):
    client, ids, svc = world
    for code in ("FUNC-A", "FUNC-A2"):
        up = client.post(f"{PREFIX}/incidents/{ids[code]}/evidence", json={"image_base64": b64(png()), "detections": DET})
        assert up.status_code == 201
    # revisado (não está mais PENDING): operador perderia o acesso, o dono continua vendo a própria
    client.post(f"{PREFIX}/incidents/{ids['FUNC-A']}/review", headers=_sup(CAIS),
                json={"decision": "CONFIRMED", "note": "sem capacete mesmo"})
    me = _fun("FUNC-A")
    lst = client.get(f"{PREFIX}/incidents/{ids['FUNC-A']}/evidence", headers=me)
    assert lst.status_code == 200 and len(lst.json()) == 1
    eid = lst.json()[0]["evidence_id"]
    img = client.get(f"{PREFIX}/incidents/{ids['FUNC-A']}/evidence/{eid}/image", headers=me)
    assert img.status_code == 200 and img.headers["cache-control"] == "private, no-store"

    # a de outra pessoa: 404, nunca 403 nem imagem
    assert client.get(f"{PREFIX}/incidents/{ids['FUNC-A2']}/evidence", headers=me).status_code == 404
    other_eid = svc.list(svc_incident(client, ids["FUNC-A2"]), _sup(CAIS) and {"role": "SUPERVISOR", "username": "t"})[0]["evidence_id"]
    assert client.get(f"{PREFIX}/incidents/{ids['FUNC-A2']}/evidence/{other_eid}/image", headers=me).status_code == 404
    # e a de A pelo caminho do incidente de A2 não vale
    assert client.get(f"{PREFIX}/incidents/{ids['FUNC-A2']}/evidence/{eid}/image", headers=me).status_code == 404

    # só leitura e sem trilha: não apaga, não vê o registro de acessos
    assert client.delete(f"{PREFIX}/incidents/{ids['FUNC-A']}/evidence/{eid}", headers=me).status_code == 403
    assert client.get(f"{PREFIX}/incidents/{ids['FUNC-A']}/evidence-access-log", headers=me).status_code == 403
    log = client.get(f"{PREFIX}/incidents/{ids['FUNC-A']}/evidence-access-log", headers=_sup(CAIS)).json()
    assert any(e["action"] == "VIEW" and e["username"] == "joao" and e["role"] == "FUNCIONARIO" for e in log)


def svc_incident(client, incident_id):
    from app.api.deps import get_service
    return get_service().get(incident_id)


# ------------------------------------------------------------------ supervisor por setor
def test_supervisor_sees_only_employees_of_his_sectors(world):
    client, ids, _ = world
    assert _list(client, _sup(CAIS)) == ["FUNC-A", "FUNC-A2"]
    assert _list(client, _sup(PIER)) == ["FUNC-B"]
    assert _list(client, _sup(CAIS, PIER)) == ["FUNC-A", "FUNC-A2", "FUNC-B"]
    assert _list(client, _sup("pier_bordo")) == ["FUNC-B"]               # maiúsculas/minúsculas não importam


def test_supervisor_cannot_open_review_or_see_evidence_of_other_sector(world):
    client, ids, _ = world
    sup = _sup(CAIS)
    assert client.get(f"{PREFIX}/incidents/{ids['FUNC-B']}", headers=sup).status_code == 404
    assert client.post(f"{PREFIX}/incidents/{ids['FUNC-B']}/review", headers=sup,
                       json={"decision": "CONFIRMED", "note": "de outro setor"}).status_code == 404
    client.post(f"{PREFIX}/incidents/{ids['FUNC-B']}/evidence", json={"image_base64": b64(png()), "detections": DET})
    assert client.get(f"{PREFIX}/incidents/{ids['FUNC-B']}/evidence", headers=sup).status_code == 404
    assert client.get(f"{PREFIX}/incidents/{ids['FUNC-B']}/evidence-access-log", headers=sup).status_code == 404
    # do setor dele, normal
    ok = client.post(f"{PREFIX}/incidents/{ids['FUNC-A']}/review", headers=sup,
                     json={"decision": "CONFIRMED", "note": "visto na evidência"})
    assert ok.status_code == 200 and ok.json()["reviewed_by"] == "ana"
    # o incidente de outro setor segue sem revisão
    assert svc_incident(client, ids["FUNC-B"]).review_status == "PENDING"


def test_supervisor_only_looks_up_workers_of_his_sectors(world):
    client, _, _ = world
    assert client.get(f"{PREFIX}/workers/FUNC-A", headers=_sup(CAIS)).status_code == 200
    assert client.get(f"{PREFIX}/workers/FUNC-B", headers=_sup(CAIS)).status_code == 404


def test_supervisor_without_sectors_or_with_unknown_sector_sees_nothing(world):
    client, ids, _ = world
    nosec = tok("ana", "SUPERVISOR", "Ana", sectors=[])
    assert _list(client, nosec) == []
    assert client.get(f"{PREFIX}/incidents/{ids['FUNC-A']}", headers=nosec).status_code == 404
    # cadastro sem o setor do FUNC-X (None): fica escondido de todo supervisor, falha fechada
    assert "FUNC-X" not in _list(client, _sup(CAIS, PIER))


def test_directory_down_hides_incidents_from_supervisors_but_not_from_employees_or_operators(world):
    client, ids, _ = world
    app.dependency_overrides[get_workers] = lambda: FakeDirectory({}, default=None)        # cadastro indisponível
    assert _list(client, _sup(CAIS, PIER)) == []
    assert _list(client, _fun("FUNC-A")) == ["FUNC-A"]
    assert len(_list(client, tok("bia", "OPERADOR", "Bia"))) == 4


# ------------------------------------------------------------------ operador não muda
def test_operator_behaviour_is_unchanged(world):
    client, ids, _ = world
    bia = tok("bia", "OPERADOR", "Bia")
    assert len(_list(client, bia)) == 4
    assert client.get(f"{PREFIX}/workers/FUNC-A", headers=bia).status_code == 403
    assert client.post(f"{PREFIX}/incidents/{ids['FUNC-A']}/review", headers=bia,
                       json={"decision": "DISMISSED", "note": "operador não decide"}).status_code == 403
    client.post(f"{PREFIX}/incidents/{ids['FUNC-A']}/evidence", json={"image_base64": b64(png()), "detections": DET})
    assert client.get(f"{PREFIX}/incidents/{ids['FUNC-A']}/evidence", headers=bia).status_code == 200      # pendente
    client.post(f"{PREFIX}/incidents/{ids['FUNC-A']}/review", headers=_sup(CAIS),
                json={"decision": "CONFIRMED", "note": "revisado pelo supervisor"})
    assert client.get(f"{PREFIX}/incidents/{ids['FUNC-A']}/evidence", headers=bia).status_code == 403     # já revisado


# ------------------------------------------------------------------ tempo real
def _ws(client, headers):
    return client.websocket_connect(f"{PREFIX}/ws/incidents?token={headers['Authorization'][7:]}")


def test_ws_snapshot_and_events_are_filtered_per_user(world):
    client, ids, _ = world
    with _ws(client, _fun("FUNC-A")) as emp, _ws(client, _sup(PIER)) as sup:
        e_snap, s_snap = emp.receive_json(), sup.receive_json()
        assert [i["employee_id"] for i in e_snap["incidents"]] == ["FUNC-A"]
        assert [i["employee_id"] for i in s_snap["incidents"]] == ["FUNC-B"]
        # eventos: primeiro de B (o funcionário A não pode receber), depois de A (o supervisor do PIER não pode)
        client.post(f"{PREFIX}/incidents", json=_body(employee_id="FUNC-B", evaluation_id="E2-B", rule_id="R-OUTRA"))
        client.post(f"{PREFIX}/incidents", json=_body(employee_id="FUNC-A", evaluation_id="E2-A", rule_id="R-OUTRA"))
        got_emp = emp.receive_json()
        got_sup = sup.receive_json()
        assert got_emp["employee_id"] == "FUNC-A"          # o de B nunca chegou ao funcionário A
        assert got_sup["employee_id"] == "FUNC-B"          # o de A nunca chegou ao supervisor do PIER


def test_ws_rejects_missing_or_bad_token(world):
    client, _, _ = world
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"{PREFIX}/ws/incidents") as ws:
            ws.receive_json()
