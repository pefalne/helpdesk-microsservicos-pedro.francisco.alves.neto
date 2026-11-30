import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from helpdesk_comum import tokens


@pytest.fixture
def cliente(monkeypatch):
    monkeypatch.setenv("DADOS_EXEMPLO", "0")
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
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
def contas():
    """O Inventário não tem banco de usuários: basta um token válido, assinado com o segredo comum."""
    def cab(uid, perfil):
        return {"Authorization": f"Bearer {tokens.criar(uid, perfil)[0]}"}
    return {"ana": cab(2, "solicitante"), "carla": cab(4, "tecnico"), "admin": cab(1, "admin")}
