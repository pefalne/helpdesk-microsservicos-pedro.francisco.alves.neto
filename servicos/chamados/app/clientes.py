"""Chamadas HTTP para os serviços de Usuários e Inventário.

- Tempo limite (timeout) em toda chamada: um serviço lento não trava o Chamados.
- O token do usuário é repassado (Authorization), junto com o X-Request-ID.
- Disjuntor (circuit breaker): depois de algumas falhas seguidas, para de tentar por
  alguns segundos e responde 503 na hora, sem esperar o timeout de novo.
"""
import logging
import os
import time
from threading import Lock

import httpx

from helpdesk_comum.autenticacao import NAO_AUTENTICADO
from helpdesk_comum.config import TIMEOUT_SEGUNDOS
from helpdesk_comum.erros import NaoEncontrado, ServicoIndisponivel
from helpdesk_comum.seguranca_http import id_da_requisicao
from helpdesk_comum.tokens import UsuarioDoToken

log = logging.getLogger("helpdesk.clientes")


class Disjuntor:
    def __init__(self, falhas_para_abrir: int = 3, segundos_aberto: float = 10):
        self.falhas_para_abrir = falhas_para_abrir
        self.segundos_aberto = segundos_aberto
        self.falhas = 0
        self.aberto_ate = 0.0
        self._trava = Lock()

    def permite(self) -> bool:
        with self._trava:
            return time.monotonic() >= self.aberto_ate

    def sucesso(self) -> None:
        with self._trava:
            self.falhas = 0

    def falha(self) -> None:
        with self._trava:
            self.falhas += 1
            if self.falhas >= self.falhas_para_abrir:
                self.aberto_ate = time.monotonic() + self.segundos_aberto
                self.falhas = 0

    @property
    def estado(self) -> str:
        return "fechado" if self.permite() else "aberto"


class ClienteServico:
    def __init__(self, nome: str, url_base: str, transporte: httpx.BaseTransport | None = None):
        self.nome = nome
        self.disjuntor = Disjuntor()
        self.http = httpx.Client(base_url=url_base, timeout=TIMEOUT_SEGUNDOS, transport=transporte)

    def obter(self, caminho: str, usuario: UsuarioDoToken) -> dict:
        fora = ServicoIndisponivel(f"O serviço de {self.nome} está fora do ar. Tente de novo em instantes.")
        if not self.disjuntor.permite():
            raise fora
        try:
            r = self.http.get(caminho, headers={"Authorization": f"Bearer {usuario.token}",
                                                "X-Request-ID": id_da_requisicao.get()})
        except httpx.HTTPError as erro:
            log.warning("%s indisponível: %s", self.nome, erro.__class__.__name__)
            self.disjuntor.falha()
            raise fora from erro
        if r.status_code >= 500:
            self.disjuntor.falha()
            raise fora
        self.disjuntor.sucesso()
        if r.status_code == 404:
            raise NaoEncontrado(r.json().get("detail", "Não encontrado."))
        if r.status_code == 401:
            raise NAO_AUTENTICADO
        if r.status_code != 200:
            raise fora
        return r.json()


usuarios = ClienteServico("usuários", os.getenv("URL_USUARIOS", "http://usuarios:8000"))
inventario = ClienteServico("inventário", os.getenv("URL_INVENTARIO", "http://inventario:8000"))


def obter_ativo(ativo_id: int, usuario: UsuarioDoToken) -> dict:
    return inventario.obter(f"/ativos/{ativo_id}", usuario)


def obter_usuario(usuario_id: int, usuario: UsuarioDoToken) -> dict:
    return usuarios.obter(f"/usuarios/{usuario_id}", usuario)
