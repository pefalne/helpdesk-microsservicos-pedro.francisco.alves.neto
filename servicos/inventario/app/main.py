"""Serviço de Inventário: cadastro e consulta de equipamentos."""
import os
from contextlib import asynccontextmanager

from app import dados_exemplo
from app.database import Base, SessionLocal, engine
from app.rotas import router
from helpdesk_comum.aplicacao import criar_app


@asynccontextmanager
async def ciclo_de_vida(app):
    Base.metadata.create_all(engine)
    if os.getenv("DADOS_EXEMPLO", "1") == "1":
        with SessionLocal() as db:
            dados_exemplo.carregar(db)
    yield


app = criar_app("inventario", "HelpDesk · Serviço de Inventário", ciclo_de_vida)
app.include_router(router)
