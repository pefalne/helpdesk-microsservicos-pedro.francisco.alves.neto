"""Limite de tentativas de login.

No monólito o controle ficava na memória do processo. Aqui ele fica no Redis
(quando REDIS_URL está definido): assim o bloqueio vale mesmo com várias
cópias do serviço de Usuários rodando. Sem Redis (testes), usa a memória.
"""
import logging
import os
import time
from collections import defaultdict
from threading import Lock

MAX_FALHAS = int(os.getenv("LOGIN_MAX_FALHAS", "5"))
JANELA_SEGUNDOS = int(os.getenv("LOGIN_JANELA_SEGUNDOS", "300"))
log = logging.getLogger("helpdesk.limite")


class LimiteEmMemoria:
    def __init__(self):
        self._falhas: dict[str, list[float]] = defaultdict(list)
        self._trava = Lock()

    def _recentes(self, chave: str) -> list[float]:
        agora = time.monotonic()
        self._falhas[chave] = [t for t in self._falhas[chave] if agora - t < JANELA_SEGUNDOS]
        return self._falhas[chave]

    def bloqueado(self, chave: str) -> bool:
        with self._trava:
            return len(self._recentes(chave)) >= MAX_FALHAS

    def registrar_falha(self, chave: str) -> None:
        with self._trava:
            self._recentes(chave).append(time.monotonic())

    def limpar(self, chave: str) -> None:
        with self._trava:
            self._falhas.pop(chave, None)

    def limpar_tudo(self) -> None:
        with self._trava:
            self._falhas.clear()


class LimiteNoRedis:
    """Conta as falhas numa chave com validade. Se o Redis cair, usa a memória."""

    def __init__(self, url: str):
        import redis
        self._redis = redis.Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5)
        self._reserva = LimiteEmMemoria()

    def _k(self, chave: str) -> str:
        return f"helpdesk:login:{chave}"

    def bloqueado(self, chave: str) -> bool:
        try:
            return int(self._redis.get(self._k(chave)) or 0) >= MAX_FALHAS
        except Exception:
            log.warning("Redis fora do ar: limite de login na memória.")
            return self._reserva.bloqueado(chave)

    def registrar_falha(self, chave: str) -> None:
        try:
            with self._redis.pipeline() as p:
                p.incr(self._k(chave)).expire(self._k(chave), JANELA_SEGUNDOS, nx=True).execute()
        except Exception:
            self._reserva.registrar_falha(chave)

    def limpar(self, chave: str) -> None:
        try:
            self._redis.delete(self._k(chave))
        except Exception:
            self._reserva.limpar(chave)

    def limpar_tudo(self) -> None:
        self._reserva.limpar_tudo()


limite = LimiteNoRedis(os.environ["REDIS_URL"]) if os.getenv("REDIS_URL") else LimiteEmMemoria()
