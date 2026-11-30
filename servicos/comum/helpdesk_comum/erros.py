"""Erros de negócio e a resposta HTTP de cada um."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError


class NaoEncontrado(Exception):
    """O recurso pedido não existe (ou o usuário não pode vê-lo)."""


class RegraDeNegocio(Exception):
    """A operação viola uma regra do sistema."""


class SemPermissao(Exception):
    """O usuário está logado, mas não pode fazer esta operação."""


class ServicoIndisponivel(Exception):
    """Outro serviço necessário está fora do ar ou demorou demais."""


def registrar_tratadores(app: FastAPI) -> None:
    def resposta(codigo: int):
        return lambda request, erro: JSONResponse(status_code=codigo, content={"detail": str(erro)})

    app.add_exception_handler(NaoEncontrado, resposta(404))
    app.add_exception_handler(RegraDeNegocio, resposta(422))
    app.add_exception_handler(SemPermissao, resposta(403))
    app.add_exception_handler(ServicoIndisponivel, resposta(503))
    # Não expõe detalhes do banco na resposta
    app.add_exception_handler(IntegrityError, lambda r, e: JSONResponse(
        status_code=409, content={"detail": "O registro conflita com outro já existente."}))
