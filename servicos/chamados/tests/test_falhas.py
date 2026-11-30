"""O que acontece quando Usuários, Inventário ou a fila estão fora do ar."""
import time

import httpx
import pytest

from app import clientes, eventos


@pytest.fixture
def inventario_fora(monkeypatch):
    """Um endereço onde ninguém escuta: a conexão falha na hora."""
    fora = clientes.ClienteServico("inventário", "http://127.0.0.1:9")
    monkeypatch.setattr(clientes, "inventario", fora)
    return fora


def test_inventario_fora_responde_503(cliente, contas, inventario_fora):
    r = cliente.post("/chamados", headers=contas["ana"]["headers"],
                     json={"titulo": "PC quebrado", "descricao": "Não liga", "prioridade": "alta", "ativo_id": 1})
    assert r.status_code == 503
    assert "inventário está fora do ar" in r.json()["detail"]


def test_inventario_fora_nao_impede_o_resto(cliente, contas, inventario_fora):
    h = contas["ana"]["headers"]
    sem_ativo = cliente.post("/chamados", headers=h, json={"titulo": "Senha", "descricao": "Esqueci", "prioridade": "baixa"})
    assert sem_ativo.status_code == 201
    assert cliente.get("/chamados", headers=h).status_code == 200
    assert cliente.get("/chamados/painel", headers=h).status_code == 200


def test_servico_lento_estoura_o_timeout(cliente, contas, monkeypatch):
    def lento(request):
        raise httpx.ReadTimeout("demorou", request=request)
    monkeypatch.setattr(clientes, "inventario", clientes.ClienteServico("inventário", "http://x", httpx.MockTransport(lento)))
    r = cliente.post("/chamados", headers=contas["ana"]["headers"],
                     json={"titulo": "PC quebrado", "descricao": "Não liga", "prioridade": "alta", "ativo_id": 1})
    assert r.status_code == 503


def test_usuarios_fora_na_atribuicao(cliente, contas, monkeypatch):
    cid = cliente.post("/chamados", headers=contas["ana"]["headers"],
                       json={"titulo": "PC quebrado", "descricao": "Não liga", "prioridade": "alta"}).json()["id"]
    monkeypatch.setattr(clientes, "usuarios", clientes.ClienteServico("usuários", "http://127.0.0.1:9"))
    r = cliente.patch(f"/chamados/{cid}/atribuir", headers=contas["carla"]["headers"], json={"tecnico_id": 4})
    assert r.status_code == 503 and "usuários" in r.json()["detail"]


def test_disjuntor_abre_depois_de_falhas_seguidas():
    d = clientes.Disjuntor(falhas_para_abrir=3, segundos_aberto=0.2)
    for _ in range(3):
        assert d.permite()
        d.falha()
    assert not d.permite() and d.estado == "aberto"
    time.sleep(0.25)
    assert d.permite()


def test_disjuntor_aberto_responde_sem_esperar(cliente, contas, inventario_fora):
    inventario_fora.disjuntor.aberto_ate = time.monotonic() + 60
    inicio = time.perf_counter()
    r = cliente.post("/chamados", headers=contas["ana"]["headers"],
                     json={"titulo": "PC quebrado", "descricao": "Não liga", "prioridade": "alta", "ativo_id": 1})
    assert r.status_code == 503 and time.perf_counter() - inicio < 0.5


def test_fila_fora_nao_perde_eventos(cliente, contas, sessao):
    cliente.post("/chamados", headers=contas["ana"]["headers"],
                 json={"titulo": "PC quebrado", "descricao": "Não liga", "prioridade": "alta"})

    def fila_fora(_):
        raise ConnectionError("redis caiu")

    with sessao() as db:
        assert eventos.despachar(db, fila_fora) == 0
        assert eventos.pendentes(db) == 1
    recebidos = []
    with sessao() as db:
        assert eventos.despachar(db, recebidos.append) == 1
        assert eventos.pendentes(db) == 0
    assert '"ChamadoAberto"' in recebidos[0]


def test_saude_mostra_disjuntores_e_eventos(cliente):
    r = cliente.get("/saude").json()
    assert r["servico"] == "chamados" and r["disjuntores"]["inventario"] in ("fechado", "aberto")
    assert "eventos_pendentes" in r
