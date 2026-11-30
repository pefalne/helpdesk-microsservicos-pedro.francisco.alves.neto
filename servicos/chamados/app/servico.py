"""Regras do serviço de Chamados.

No monólito, este arquivo chamava funções dos módulos de usuários, inventário e
notificações. Agora:
- usuários e inventário são consultados pela rede (app.clientes), com timeout;
- notificações viraram eventos (app.eventos), gravados na caixa de saída.

Permissões:
- solicitante: abre chamados e só vê, comenta e fecha os próprios;
- técnico e admin: veem todos, atribuem e mudam o status.
"""
from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app import clientes, eventos, repositorio
from app.esquemas import ChamadoCriar, ComentarioCriar
from app.modelos import Chamado, Comentario
from helpdesk_comum.erros import NaoEncontrado, RegraDeNegocio, SemPermissao
from helpdesk_comum.tokens import UsuarioDoToken

HORAS_SLA = {"critica": 4, "alta": 8, "media": 24, "baixa": 72}

TRANSICOES = {
    "aberto": {"em_atendimento"},
    "em_atendimento": {"resolvido"},
    "resolvido": {"fechado", "em_atendimento"},  # reabrir se o problema voltar
    "fechado": set(),
}

EQUIPE = ("tecnico", "admin")


def eh_equipe(usuario: UsuarioDoToken) -> bool:
    return usuario.perfil in EQUIPE


def calcular_prazo(prioridade: str, inicio: datetime) -> datetime:
    return inicio + timedelta(hours=HORAS_SLA[prioridade])


def abrir(db: Session, dados: ChamadoCriar, usuario: UsuarioDoToken) -> Chamado:
    if dados.ativo_id is not None:
        clientes.obter_ativo(dados.ativo_id, usuario)                # chamada HTTP ao Inventário

    agora = datetime.now()
    chamado = Chamado(**dados.model_dump(), solicitante_id=usuario.id, status="aberto", criado_em=agora,
                      prazo_sla=calcular_prazo(dados.prioridade, agora))
    db.add(chamado)
    db.flush()  # gera o id, ainda na mesma transação
    eventos.registrar(db, "ChamadoAberto", usuario.id, chamado.id,
                      f"Seu chamado #{chamado.id} foi aberto. Prazo: {chamado.prazo_sla:%d/%m %H:%M}.")
    db.commit()
    db.refresh(chamado)
    return chamado


def obter(db: Session, chamado_id: int, usuario: UsuarioDoToken) -> Chamado:
    chamado = repositorio.buscar_por_id(db, chamado_id)
    # Para quem não pode ver, responde "não encontrado": não revela que o chamado existe
    if chamado is None or not (eh_equipe(usuario) or chamado.solicitante_id == usuario.id):
        raise NaoEncontrado(f"Chamado {chamado_id} não encontrado.")
    return chamado


def listar(db: Session, usuario: UsuarioDoToken, status: str | None = None, tecnico_id: int | None = None) -> list[Chamado]:
    solicitante_id = None if eh_equipe(usuario) else usuario.id
    return repositorio.listar(db, status, tecnico_id, solicitante_id)


def atribuir(db: Session, chamado_id: int, tecnico_id: int, usuario: UsuarioDoToken) -> Chamado:
    if not eh_equipe(usuario):
        raise SemPermissao("Só técnicos e administradores atribuem chamados.")
    chamado = obter(db, chamado_id, usuario)
    if chamado.status in ("resolvido", "fechado"):
        raise RegraDeNegocio("Não é possível atribuir um chamado resolvido ou fechado.")
    tecnico = clientes.obter_usuario(tecnico_id, usuario)              # chamada HTTP ao Usuários
    if tecnico.get("perfil") != "tecnico":
        raise RegraDeNegocio(f"Usuário {tecnico_id} não é técnico.")
    chamado.tecnico_id = tecnico_id
    if chamado.status == "aberto":
        chamado.status = "em_atendimento"
    eventos.registrar(db, "ChamadoAtribuido", tecnico_id, chamado.id, f"O chamado #{chamado.id} foi atribuído a você.")
    return repositorio.salvar(db, chamado)


def mudar_status(db: Session, chamado_id: int, novo_status: str, usuario: UsuarioDoToken) -> Chamado:
    chamado = obter(db, chamado_id, usuario)
    pode_solicitante = chamado.status == "resolvido" and novo_status in ("fechado", "em_atendimento")
    if not (eh_equipe(usuario) or pode_solicitante):
        raise SemPermissao("Você não pode mudar o status deste chamado.")
    if novo_status not in TRANSICOES[chamado.status]:
        raise RegraDeNegocio(f"Não é possível ir de '{chamado.status}' para '{novo_status}'.")
    if novo_status == "em_atendimento" and chamado.tecnico_id is None:
        raise RegraDeNegocio("Atribua um técnico antes de iniciar o atendimento.")
    chamado.status = novo_status
    if novo_status == "resolvido":
        eventos.registrar(db, "ChamadoResolvido", chamado.solicitante_id, chamado.id,
                          f"Seu chamado #{chamado.id} foi resolvido. Confirme se está tudo certo.")
    return repositorio.salvar(db, chamado)


def comentar(db: Session, chamado_id: int, dados: ComentarioCriar, usuario: UsuarioDoToken) -> Comentario:
    chamado = obter(db, chamado_id, usuario)
    if chamado.status == "fechado":
        raise RegraDeNegocio("Chamados fechados não recebem comentários.")
    return repositorio.salvar_comentario(db, Comentario(
        chamado_id=chamado.id, autor_id=usuario.id, texto=dados.texto, criado_em=datetime.now()
    ))


def painel(db: Session, usuario: UsuarioDoToken) -> dict:
    chamados = listar(db, usuario)
    agora = datetime.now()
    atrasados = sum(1 for c in chamados if c.status in ("aberto", "em_atendimento") and c.prazo_sla < agora)
    return {"total": len(chamados), "por_status": dict(Counter(c.status for c in chamados)), "atrasados": atrasados}
