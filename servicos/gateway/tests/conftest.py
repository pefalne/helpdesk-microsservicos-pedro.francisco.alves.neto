import httpx
import pytest
from fastapi.testclient import TestClient

from app import main
from helpdesk_comum import tokens


class ServicosFalsos:
    """Faz o papel dos serviços: registra cada requisição recebida e responde em JSON."""

    def __init__(self):
        self.recebidas: list[httpx.Request] = []
        self.fora: set[str] = set()

    def __call__(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if host in self.fora:
            raise httpx.ConnectError("fora do ar", request=request)
        self.recebidas.append(request)
        if request.url.path == "/saude":
            return httpx.Response(200, json={"status": "ok", "servico": host})
        return httpx.Response(200, json={"servico": host, "caminho": request.url.path},
                              headers={"Content-Encoding": "identity", "Connection": "keep-alive"})


@pytest.fixture
def falsos(monkeypatch):
    f = ServicosFalsos()
    monkeypatch.setattr(main, "novo_cliente", lambda: httpx.AsyncClient(transport=httpx.MockTransport(f)))
    return f


@pytest.fixture
def cliente(falsos):
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def token():
    return {"Authorization": f"Bearer {tokens.criar(4, 'tecnico')[0]}"}
