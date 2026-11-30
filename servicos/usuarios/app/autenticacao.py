"""Neste serviço, além do token, confere no próprio banco se o usuário ainda está ativo."""
from fastapi import Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.modelos import Usuario
from helpdesk_comum.autenticacao import NAO_AUTENTICADO, exigir_perfil, usuario_do_token
from helpdesk_comum.tokens import UsuarioDoToken


def usuario_atual(quem: UsuarioDoToken = Depends(usuario_do_token), db: Session = Depends(get_db)) -> Usuario:
    usuario = db.get(Usuario, quem.id)
    if usuario is None or not usuario.ativo:
        raise NAO_AUTENTICADO
    return usuario


def exigir(*perfis: str):
    return exigir_perfil(*perfis, base=usuario_atual)
