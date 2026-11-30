"""Monta uma aplicação FastAPI já com segurança, erros e rota de saúde."""
from fastapi import FastAPI

from helpdesk_comum.config import DOCS_ATIVA
from helpdesk_comum.erros import registrar_tratadores
from helpdesk_comum.seguranca_http import CabecalhosDeSeguranca


def criar_app(servico: str, titulo: str, lifespan=None, saude_extra=None) -> FastAPI:
    app = FastAPI(
        title=titulo, version="3.0.0", lifespan=lifespan,
        docs_url="/docs" if DOCS_ATIVA else None, redoc_url=None,
        openapi_url="/openapi.json" if DOCS_ATIVA else None,
    )
    app.add_middleware(CabecalhosDeSeguranca, servico=servico)
    registrar_tratadores(app)

    @app.get("/saude", tags=["Saúde"])
    def saude():
        resposta = {"status": "ok", "servico": servico}
        if saude_extra:
            resposta.update(saude_extra())
        return resposta

    return app
