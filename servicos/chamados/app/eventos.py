"""Envio dos eventos da caixa de saída (outbox) para a fila do Redis.

Uma thread olha a tabela eventos_pendentes a cada segundo e publica o que ainda
não foi enviado. Se o Redis ou o serviço de Notificações caírem, os chamados
continuam sendo abertos; os eventos esperam e são enviados quando voltar.
"""
import json
import logging
import os
import threading
import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modelos import EventoPendente

FILA = "helpdesk:eventos"
log = logging.getLogger("helpdesk.eventos")


def registrar(db: Session, tipo: str, destinatario_id: int, chamado_id: int, mensagem: str) -> None:
    """Adiciona o evento na sessão. Ele é gravado no mesmo commit do chamado."""
    evento_id = str(uuid.uuid4())
    agora = datetime.now()
    dados = {"id": evento_id, "tipo": tipo, "destinatario_id": destinatario_id, "chamado_id": chamado_id,
             "mensagem": mensagem, "ocorrido_em": agora.isoformat()}
    db.add(EventoPendente(id=evento_id, tipo=tipo, dados=json.dumps(dados), criado_em=agora, enviado=False))


def despachar(db: Session, publicar) -> int:
    """Publica os eventos pendentes, em ordem. Para no primeiro erro (tenta de novo depois)."""
    enviados = 0
    pendentes = db.scalars(select(EventoPendente).where(EventoPendente.enviado.is_(False))
                           .order_by(EventoPendente.criado_em).limit(100))
    for evento in pendentes:
        try:
            publicar(evento.dados)
        except Exception as erro:
            log.warning("Fila indisponível (%s); %s fica para depois.", erro.__class__.__name__, evento.tipo)
            break
        evento.enviado = True
        db.commit()
        enviados += 1
    return enviados


def pendentes(db: Session) -> int:
    return len(list(db.scalars(select(EventoPendente.id).where(EventoPendente.enviado.is_(False)))))


def iniciar_despachante(fabrica_de_sessao) -> threading.Event | None:
    url = os.getenv("REDIS_URL")
    if not url:
        return None
    import redis
    fila = redis.Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1)
    parar = threading.Event()

    def laco():
        while not parar.wait(1):
            try:
                with fabrica_de_sessao() as db:
                    if n := despachar(db, lambda dados: fila.lpush(FILA, dados)):
                        log.info("%d evento(s) enviados para a fila.", n)
            except Exception:
                log.exception("Erro no despachante de eventos")

    threading.Thread(target=laco, name="despachante-eventos", daemon=True).start()
    return parar
