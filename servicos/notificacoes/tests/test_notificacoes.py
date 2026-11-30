import json

from app import servico
from tests.conftest import cabecalho


def evento(**extra):
    return json.dumps({"id": "e1", "tipo": "ChamadoAberto", "destinatario_id": 2, "chamado_id": 7,
                       "mensagem": "Seu chamado #7 foi aberto.", "ocorrido_em": "2026-11-30T10:00:00", **extra})


def test_evento_vira_notificacao(sessao, cliente):
    with sessao() as db:
        assert servico.processar(db, evento()) is not None
    [aviso] = cliente.get("/notificacoes", headers=cabecalho(2)).json()
    assert aviso["tipo"] == "ChamadoAberto" and aviso["destinatario_id"] == 2


def test_evento_repetido_nao_duplica(sessao, cliente):
    with sessao() as db:
        servico.processar(db, evento())
        assert servico.processar(db, evento()) is None
    assert len(cliente.get("/notificacoes", headers=cabecalho(2)).json()) == 1


def test_evento_invalido_e_ignorado(sessao):
    with sessao() as db:
        assert servico.processar(db, "isso não é json") is None
        assert servico.processar(db, evento(tipo="ApagarTudo")) is None
        assert servico.processar(db, json.dumps({"id": "x"})) is None


def test_cada_um_ve_so_as_proprias(sessao, cliente):
    with sessao() as db:
        servico.processar(db, evento())
        servico.processar(db, evento(id="e2", destinatario_id=4, tipo="ChamadoAtribuido"))
    assert [a["tipo"] for a in cliente.get("/notificacoes", headers=cabecalho(4, "tecnico")).json()] == ["ChamadoAtribuido"]
    assert cliente.get("/notificacoes", headers=cabecalho(3)).json() == []


def test_exige_login(cliente):
    assert cliente.get("/notificacoes").status_code == 401
    assert cliente.get("/notificacoes", headers={"Authorization": "Bearer abc"}).status_code == 401
