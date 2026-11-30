"""Lê os eventos da fila do Redis em segundo plano."""
import logging
import os
import threading
import time

from app import servico

FILA = "helpdesk:eventos"
log = logging.getLogger("helpdesk.consumidor")


def iniciar(fabrica_de_sessao) -> threading.Event | None:
    url = os.getenv("REDIS_URL")
    if not url:
        return None
    import redis
    fila = redis.Redis.from_url(url, socket_timeout=5, socket_connect_timeout=2)
    parar = threading.Event()

    def laco():
        while not parar.is_set():
            try:
                item = fila.brpop([FILA], timeout=2)
                if item:
                    with fabrica_de_sessao() as db:
                        servico.processar(db, item[1])
            except Exception as erro:
                log.warning("Fila indisponível (%s); tentando de novo.", erro.__class__.__name__)
                time.sleep(2)

    threading.Thread(target=laco, name="consumidor-eventos", daemon=True).start()
    return parar
