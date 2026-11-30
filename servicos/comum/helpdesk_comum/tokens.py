"""Criação e validação dos tokens JWT.

Só o serviço de Usuários cria tokens (no login). Todos os serviços conferem
a assinatura com o mesmo segredo, sem precisar consultar ninguém.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt

from helpdesk_comum.config import JWT_ALGORITMO, JWT_EMISSOR, JWT_SEGREDO, TOKEN_MINUTOS

PERFIS = ("solicitante", "tecnico", "admin")


class TokenInvalido(Exception):
    pass


@dataclass(frozen=True)
class UsuarioDoToken:
    """Quem está logado, segundo o token. O token original é guardado para ser repassado."""
    id: int
    perfil: str
    token: str = ""


def criar(usuario_id: int, perfil: str) -> tuple[str, datetime]:
    agora = datetime.now(timezone.utc)
    expira = agora + timedelta(minutes=TOKEN_MINUTOS)
    dados = {"sub": str(usuario_id), "perfil": perfil, "iat": agora, "exp": expira, "iss": JWT_EMISSOR}
    return jwt.encode(dados, JWT_SEGREDO, algorithm=JWT_ALGORITMO), expira


def ler(token: str) -> UsuarioDoToken:
    """Devolve o usuário do token, ou lança TokenInvalido."""
    try:
        dados = jwt.decode(
            token, JWT_SEGREDO, algorithms=[JWT_ALGORITMO], issuer=JWT_EMISSOR,
            options={"require": ["exp", "iat", "sub", "iss"]},
        )
        perfil = dados.get("perfil")
        if perfil not in PERFIS:
            raise TokenInvalido()
        return UsuarioDoToken(id=int(dados["sub"]), perfil=perfil, token=token)
    except (jwt.PyJWTError, ValueError) as erro:
        raise TokenInvalido() from erro
