"""API Gateway do HelpDesk.

- Único contêiner com porta publicada (8000). A tela é servida daqui, então
  continua usando o mesmo endereço do monólito.
- Encaminha cada prefixo de rota para o serviço dono dele.
- Confere o token antes de encaminhar (defesa em profundidade: os serviços conferem de novo).
- Se um serviço estiver fora do ar, responde 503 com mensagem clara em vez de travar.
"""
import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response

from helpdesk_comum import tokens
from helpdesk_comum.erros import registrar_tratadores
from helpdesk_comum.seguranca_http import CabecalhosDeSeguranca, id_da_requisicao

WEB = Path(__file__).parent / "web"
TIMEOUT = float(os.getenv("TIMEOUT_SEGUNDOS", "5"))

SERVICOS = {
    "usuarios": os.getenv("URL_USUARIOS", "http://usuarios:8000"),
    "inventario": os.getenv("URL_INVENTARIO", "http://inventario:8000"),
    "chamados": os.getenv("URL_CHAMADOS", "http://chamados:8000"),
    "notificacoes": os.getenv("URL_NOTIFICACOES", "http://notificacoes:8000"),
}
NOMES = {"usuarios": "usuários", "inventario": "inventário", "chamados": "chamados", "notificacoes": "notificações"}

# Prefixo da rota -> serviço dono
ROTAS = {"/auth": "usuarios", "/usuarios": "usuarios", "/ativos": "inventario",
         "/chamados": "chamados", "/notificacoes": "notificacoes"}

# Rotas que não pedem login
PUBLICAS = {("POST", "/auth/login")}

# Cabeçalhos que não passam de um lado para o outro
HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
              "transfer-encoding", "upgrade", "content-length", "content-encoding", "host"}
REPASSAR = ("authorization", "content-type", "accept")

cliente: httpx.AsyncClient | None = None


def novo_cliente() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=httpx.Timeout(TIMEOUT, connect=2.0))


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    global cliente
    cliente = novo_cliente()
    yield
    await cliente.aclose()


app = FastAPI(title="HelpDesk · API Gateway", version="3.0.0", lifespan=ciclo_de_vida,
              docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CabecalhosDeSeguranca, servico="gateway")
registrar_tratadores(app)


def servico_da_rota(caminho: str) -> str | None:
    for prefixo, servico in ROTAS.items():
        if caminho == prefixo or caminho.startswith(prefixo + "/"):
            return servico
    return None


def nao_autenticado() -> JSONResponse:
    return JSONResponse(status_code=401, content={"detail": "Faça login para continuar."},
                        headers={"WWW-Authenticate": "Bearer"})


@app.get("/saude", tags=["Saúde"])
async def saude():
    """Mostra quais serviços estão no ar. Sempre responde 200: o gateway em si está no ar."""
    async def checar(url: str) -> bool:
        try:
            r = await cliente.get(url + "/saude", timeout=1.0)
            return r.status_code == 200
        except httpx.HTTPError:
            return False

    resultados = await asyncio.gather(*(checar(url) for url in SERVICOS.values()))
    servicos = {nome: ("no ar" if ok else "fora do ar") for nome, ok in zip(SERVICOS, resultados)}
    return {"status": "ok" if all(resultados) else "degradado", "servicos": servicos}


@app.get("/", include_in_schema=False)
def tela_inicial():
    return FileResponse(WEB / "index.html")


@app.get("/app.js", include_in_schema=False)
def script():
    return FileResponse(WEB / "app.js", media_type="text/javascript")


@app.get("/estilo.css", include_in_schema=False)
def estilo():
    return FileResponse(WEB / "estilo.css", media_type="text/css")


@app.api_route("/{caminho:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
async def encaminhar(caminho: str, request: Request):
    rota = "/" + caminho
    servico = servico_da_rota(rota)
    if servico is None:
        return JSONResponse(status_code=404, content={"detail": "Rota não encontrada."})

    # Defesa em profundidade: token conferido aqui e de novo no serviço
    if (request.method, rota) not in PUBLICAS:
        cab = request.headers.get("authorization", "")
        esquema, _, credencial = cab.partition(" ")
        if esquema.lower() != "bearer" or not credencial:
            return nao_autenticado()
        try:
            tokens.ler(credencial)
        except tokens.TokenInvalido:
            return nao_autenticado()

    cabecalhos = {k: v for k, v in request.headers.items() if k.lower() in REPASSAR}
    cabecalhos["X-Request-ID"] = id_da_requisicao.get()
    anterior = request.headers.get("x-forwarded-for")
    ip = request.client.host if request.client else "-"
    cabecalhos["X-Forwarded-For"] = f"{anterior}, {ip}" if anterior else ip

    try:
        resposta = await cliente.request(
            request.method, SERVICOS[servico] + rota, params=request.query_params,
            content=await request.body(), headers=cabecalhos,
        )
    except httpx.HTTPError:
        return JSONResponse(status_code=503, content={
            "detail": f"O serviço de {NOMES[servico]} está fora do ar. Tente de novo em instantes."})

    saida = {k: v for k, v in resposta.headers.items() if k.lower() not in HOP_BY_HOP}
    return Response(content=resposta.content, status_code=resposta.status_code, headers=saida)
