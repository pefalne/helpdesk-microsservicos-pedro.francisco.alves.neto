import httpx
import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.mark.parametrize("rota,servico", [
    ("/auth/eu", "usuarios"), ("/usuarios", "usuarios"), ("/usuarios/3", "usuarios"),
    ("/ativos", "inventario"), ("/ativos/1", "inventario"),
    ("/chamados", "chamados"), ("/chamados/painel", "chamados"), ("/notificacoes", "notificacoes"),
])
def test_encaminha_para_o_servico_certo(cliente, falsos, token, rota, servico):
    r = cliente.get(rota, headers=token)
    assert r.status_code == 200
    assert r.json() == {"servico": servico, "caminho": rota}


def test_repassa_token_query_corpo_e_rastreio(cliente, falsos, token):
    cliente.patch("/chamados/7/status?x=1", headers={**token, "X-Request-ID": "abc123"}, json={"status": "resolvido"})
    req = falsos.recebidas[-1]
    assert req.method == "PATCH" and req.url.path == "/chamados/7/status" and req.url.params["x"] == "1"
    assert req.headers["authorization"] == token["Authorization"]
    assert req.headers["x-request-id"] == "abc123"
    assert req.headers["x-forwarded-for"]
    assert b"resolvido" in req.content


def test_nao_repassa_cabecalhos_hop_by_hop(cliente, token):
    r = cliente.get("/chamados", headers=token)
    assert "content-encoding" not in r.headers


def test_login_passa_sem_token(cliente, falsos):
    r = cliente.post("/auth/login", json={"email": "a@x.com", "senha": "x"})
    assert r.status_code == 200 and falsos.recebidas[-1].url.path == "/auth/login"


def test_sem_token_o_gateway_responde_401(cliente, falsos):
    for rota in ("/chamados", "/usuarios", "/ativos", "/notificacoes", "/auth/eu"):
        assert cliente.get(rota).status_code == 401, rota
    assert falsos.recebidas == []  # nem chegou aos serviços


def test_token_invalido_o_gateway_responde_401(cliente, falsos):
    r = cliente.get("/chamados", headers={"Authorization": "Bearer abc.def.ghi"})
    assert r.status_code == 401 and falsos.recebidas == []


def test_servico_fora_do_ar_responde_503(cliente, falsos, token):
    falsos.fora.add("inventario")
    r = cliente.get("/ativos", headers=token)
    assert r.status_code == 503
    assert r.json()["detail"] == "O serviço de inventário está fora do ar. Tente de novo em instantes."
    assert cliente.get("/chamados", headers=token).status_code == 200  # o resto continua


def test_servico_inexistente_de_verdade_responde_503(monkeypatch, token):
    """Sem simulação: aponta para uma porta onde não há ninguém."""
    monkeypatch.setitem(main.SERVICOS, "chamados", "http://127.0.0.1:9")
    with TestClient(main.app) as c:
        assert c.get("/chamados", headers=token).status_code == 503


def test_saude_mostra_cada_servico(cliente, falsos):
    assert cliente.get("/saude").json() == {"status": "ok", "servicos": {
        "usuarios": "no ar", "inventario": "no ar", "chamados": "no ar", "notificacoes": "no ar"}}
    falsos.fora.add("inventario")
    r = cliente.get("/saude")
    assert r.status_code == 200
    assert r.json()["status"] == "degradado" and r.json()["servicos"]["inventario"] == "fora do ar"


def test_tela_servida_com_csp(cliente):
    r = cliente.get("/")
    assert r.status_code == 200 and "HelpDesk TI" in r.text
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-frame-options"] == "DENY"
    assert cliente.get("/app.js").headers["content-type"].startswith("text/javascript")
    assert cliente.get("/estilo.css").headers["content-type"].startswith("text/css")


def test_tela_escapa_o_html():
    from pathlib import Path
    js = (Path(__file__).parent.parent / "app" / "web" / "app.js").read_text()
    assert "const esc =" in js and "onclick" not in js


def test_rota_desconhecida_404(cliente, token):
    assert cliente.get("/qualquer", headers=token).status_code == 404
    assert cliente.get("/chamadosx", headers=token).status_code == 404


def test_requisicao_grande_demais(cliente, token):
    corpo = '{"titulo": "' + "x" * 70000 + '"}'
    r = cliente.post("/chamados", headers={**token, "Content-Type": "application/json"}, content=corpo)
    assert r.status_code == 413


def test_sem_documentacao_publica(cliente):
    assert cliente.get("/docs").status_code == 404
