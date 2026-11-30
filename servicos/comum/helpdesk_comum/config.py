"""Configurações comuns, lidas das variáveis de ambiente."""
import logging
import os
import secrets
from pathlib import Path
from urllib.parse import quote

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
log = logging.getLogger("helpdesk")


def _ler_arquivo(variavel: str) -> str:
    caminho = os.getenv(variavel)
    if caminho and Path(caminho).is_file():
        return Path(caminho).read_text().strip()
    return ""


def _carregar_segredo() -> str:
    """O segredo vem do .env (JWT_SEGREDO). Se não houver, vem do arquivo gerado
    pelo contêiner `segredos` (JWT_SEGREDO_ARQUIVO). Nunca fica no código."""
    segredo = os.getenv("JWT_SEGREDO") or ""
    if len(segredo) >= 32:
        return segredo
    if segredo:
        log.warning("JWT_SEGREDO tem menos de 32 caracteres; ignorado.")
    segredo = _ler_arquivo("JWT_SEGREDO_ARQUIVO")
    if len(segredo) >= 32:
        return segredo
    log.warning("Sem JWT_SEGREDO: usando um segredo aleatório (só serve para testes).")
    return secrets.token_urlsafe(48)


JWT_SEGREDO = _carregar_segredo()
JWT_ALGORITMO = "HS256"
JWT_EMISSOR = "helpdesk-ti"
TOKEN_MINUTOS = int(os.getenv("TOKEN_MINUTOS", "60"))

TAMANHO_MAXIMO_REQUISICAO = 64 * 1024
DOCS_ATIVA = os.getenv("DOCS", "1") == "1"

# Tempo máximo de espera quando um serviço chama outro
TIMEOUT_SEGUNDOS = float(os.getenv("TIMEOUT_SEGUNDOS", "2"))


def url_do_banco(nome: str) -> str:
    """Endereço do banco do serviço.

    - DATABASE_URL, se definido;
    - PostgreSQL, se DB_HOST estiver definido (senha lida de DB_SENHA_ARQUIVO);
    - senão, um SQLite local (útil para testes e para rodar sem Docker).
    """
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    host = os.getenv("DB_HOST")
    if host:
        senha = quote(_ler_arquivo("DB_SENHA_ARQUIVO") or os.getenv("DB_SENHA", ""), safe="")
        return f"postgresql+psycopg://{nome}:{senha}@{host}:5432/{nome}"
    return f"sqlite:///./{nome}.db"
