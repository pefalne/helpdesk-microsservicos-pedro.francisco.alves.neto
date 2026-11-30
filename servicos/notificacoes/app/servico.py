"""Grava os avisos a partir dos eventos. No mundo real, aqui seria enviado um e-mail ou SMS."""
import json
import logging
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modelos import Notificacao

TIPOS = {"ChamadoAberto", "ChamadoAtribuido", "ChamadoResolvido"}
log = logging.getLogger("helpdesk.notificacoes")


def processar(db: Session, mensagem: str | bytes) -> Notificacao | None:
    """Recebe um evento (JSON) e grava o aviso. Ignora eventos inválidos ou repetidos."""
    try:
        e = json.loads(mensagem)
        if e["tipo"] not in TIPOS:
            raise ValueError(e["tipo"])
        aviso = Notificacao(evento_id=str(e["id"])[:36], tipo=e["tipo"], destinatario_id=int(e["destinatario_id"]),
                            chamado_id=e.get("chamado_id"), mensagem=str(e["mensagem"])[:300],
                            criada_em=datetime.fromisoformat(e["ocorrido_em"]))
    except (ValueError, KeyError, TypeError) as erro:
        log.warning("Evento inválido ignorado: %s", erro)
        return None
    db.add(aviso)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        log.info("Evento %s já processado; ignorado.", aviso.evento_id)
        return None
    log.info("%s -> usuário %s", aviso.tipo, aviso.destinatario_id)
    return aviso


def listar(db: Session, destinatario_id: int) -> list[Notificacao]:
    return list(db.scalars(select(Notificacao).where(Notificacao.destinatario_id == destinatario_id).order_by(Notificacao.id)))
