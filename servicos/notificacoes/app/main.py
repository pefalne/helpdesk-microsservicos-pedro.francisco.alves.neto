"""Serviço de Notificações."""
from contextlib import asynccontextmanager

from fastapi import Depends
from sqlalchemy.orm import Session

from app import consumidor, servico
from app.database import Base, SessionLocal, engine, get_db
from app.esquemas import NotificacaoSaida
from helpdesk_comum.aplicacao import criar_app
from helpdesk_comum.autenticacao import usuario_do_token
from helpdesk_comum.tokens import UsuarioDoToken


@asynccontextmanager
async def ciclo_de_vida(app):
    Base.metadata.create_all(engine)
    parar = consumidor.iniciar(SessionLocal)
    yield
    if parar:
        parar.set()


app = criar_app("notificacoes", "HelpDesk · Serviço de Notificações", ciclo_de_vida)


@app.get("/notificacoes", response_model=list[NotificacaoSaida], tags=["Notificações"])
def minhas_notificacoes(usuario: UsuarioDoToken = Depends(usuario_do_token), db: Session = Depends(get_db)):
    """Cada usuário vê só as próprias notificações."""
    return servico.listar(db, usuario.id)
