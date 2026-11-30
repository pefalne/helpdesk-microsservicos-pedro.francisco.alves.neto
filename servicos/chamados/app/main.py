"""Serviço de Chamados."""
import os
from contextlib import asynccontextmanager

from app import clientes, dados_exemplo, eventos
from app.database import Base, SessionLocal, engine
from app.rotas import router
from helpdesk_comum.aplicacao import criar_app


@asynccontextmanager
async def ciclo_de_vida(app):
    Base.metadata.create_all(engine)
    if os.getenv("DADOS_EXEMPLO", "1") == "1":
        with SessionLocal() as db:
            dados_exemplo.carregar(db)
    parar = eventos.iniciar_despachante(SessionLocal)
    yield
    if parar:
        parar.set()


def saude_extra():
    """Mostra o estado dos disjuntores e quantos eventos esperam para ir à fila."""
    with SessionLocal() as db:
        pendentes = eventos.pendentes(db)
    return {"disjuntores": {"usuarios": clientes.usuarios.disjuntor.estado,
                            "inventario": clientes.inventario.disjuntor.estado},
            "eventos_pendentes": pendentes}


app = criar_app("chamados", "HelpDesk · Serviço de Chamados", ciclo_de_vida, saude_extra)
app.include_router(router)
