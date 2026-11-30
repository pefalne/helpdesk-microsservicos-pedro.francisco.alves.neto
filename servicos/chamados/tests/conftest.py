"""Os serviços de Usuários e Inventário são simulados com httpx.MockTransport:
o teste confere que o Chamados chama a rota certa, repassando o token."""
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import clientes
from app.database import Base, get_db
from app.main import app
from helpdesk_comum import tokens

USUARIOS = {1: "admin", 2: "solicitante", 3: "solicitante", 4: "tecnico"}
ATIVOS = {1: "PAT-1"}


def _servico_falso(pedidos):
    def responder(request: httpx.Request):
        pedidos.append(request)
        if not request.headers.get("authorization", "").startswith("Bearer "):
            return httpx.Response(401, json={"detail": "Faça login para continuar."})
        partes = request.url.path.strip("/").split("/")
        uid = int(partes[1])
        if partes[0] == "usuarios" and uid in USUARIOS:
            return httpx.Response(200, json={"id": uid, "nome": "X", "perfil": USUARIOS[uid]})
        if partes[0] == "ativos" and uid in ATIVOS:
            return httpx.Response(200, json={"id": uid, "patrimonio": ATIVOS[uid]})
        return httpx.Response(404, json={"detail": f"{partes[0]} {uid} não encontrado."})
    return httpx.MockTransport(responder)


@pytest.fixture
def pedidos(monkeypatch):
    lista = []
    monkeypatch.setattr(clientes, "usuarios", clientes.ClienteServico("usuários", "http://usuarios", _servico_falso(lista)))
    monkeypatch.setattr(clientes, "inventario", clientes.ClienteServico("inventário", "http://inventario", _servico_falso(lista)))
    return lista


@pytest.fixture
def sessao(monkeypatch, pedidos):
    monkeypatch.setenv("DADOS_EXEMPLO", "0")
    monkeypatch.delenv("REDIS_URL", raising=False)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    Sessao = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def db_de_teste():
        db = Sessao()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = db_de_teste
    monkeypatch.setattr("app.main.SessionLocal", Sessao)
    yield Sessao
    app.dependency_overrides.clear()


@pytest.fixture
def cliente(sessao):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def contas():
    def conta(uid):
        return {"headers": {"Authorization": f"Bearer {tokens.criar(uid, USUARIOS[uid])[0]}"}, "id": uid}
    return {"admin": conta(1), "ana": conta(2), "bia": conta(3), "carla": conta(4)}


@pytest.fixture
def ativo():
    return {"id": 1}
