"""Proteções aplicadas a todas as respostas HTTP, em todos os serviços.

Também cuida do identificador da requisição (X-Request-ID): o gateway cria um,
cada serviço o repassa adiante e o registra no log. Assim dá para seguir uma
mesma ação da tela por todos os serviços.
"""
import logging
import time
import uuid
from contextvars import ContextVar

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from helpdesk_comum.config import TAMANHO_MAXIMO_REQUISICAO

id_da_requisicao: ContextVar[str] = ContextVar("id_da_requisicao", default="-")
log = logging.getLogger("helpdesk.http")

CSP_TELA = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)
CSP_DOCS = (
    "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' data: https://fastapi.tiangolo.com; "
    "frame-ancestors 'none'; base-uri 'none'"
)


class CabecalhosDeSeguranca(BaseHTTPMiddleware):
    def __init__(self, app, servico: str = "helpdesk"):
        super().__init__(app)
        self.servico = servico

    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("x-request-id", "")[:64] or uuid.uuid4().hex[:16]
        id_da_requisicao.set(rid)
        inicio = time.perf_counter()

        tamanho = request.headers.get("content-length")
        if tamanho and (not tamanho.isdigit() or int(tamanho) > TAMANHO_MAXIMO_REQUISICAO):
            resposta = JSONResponse(status_code=413, content={"detail": "Requisição grande demais."})
        else:
            resposta = await call_next(request)

        documentacao = request.url.path.endswith(("/docs", "/redoc", "/openapi.json"))
        resposta.headers["Content-Security-Policy"] = CSP_DOCS if documentacao else CSP_TELA
        resposta.headers["X-Content-Type-Options"] = "nosniff"
        resposta.headers["X-Frame-Options"] = "DENY"
        resposta.headers["Referrer-Policy"] = "no-referrer"
        resposta.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        resposta.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        resposta.headers["X-Request-ID"] = rid
        if request.headers.get("authorization"):
            resposta.headers["Cache-Control"] = "no-store"
        if request.url.path != "/saude":
            log.info("%s %s %s -> %s (%.0f ms) rid=%s", self.servico, request.method, request.url.path,
                     resposta.status_code, (time.perf_counter() - inicio) * 1000, rid)
        return resposta
