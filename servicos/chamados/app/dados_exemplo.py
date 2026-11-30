"""Chamados de exemplo (só para aula). Usa os ids fixos dos dados de exemplo de Usuários e Inventário."""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modelos import Chamado
from app.servico import calcular_prazo

ANA, BRUNO, CARLA = 2, 3, 4


def carregar(db: Session) -> None:
    if db.scalar(select(Chamado.id).limit(1)):
        return
    agora = datetime.now()
    for titulo, descricao, prioridade, solicitante, ativo, tecnico, status in [
        ("Computador não liga", "Apertei o botão e nada acontece.", "alta", ANA, 1, CARLA, "em_atendimento"),
        ("Impressora atolando papel", "Atola a cada 3 folhas.", "media", BRUNO, 2, None, "aberto"),
        ("Acesso ao sistema de RH", "Preciso de acesso para a nova estagiária.", "baixa", BRUNO, None, None, "aberto"),
    ]:
        db.add(Chamado(titulo=titulo, descricao=descricao, prioridade=prioridade, solicitante_id=solicitante,
                       ativo_id=ativo, tecnico_id=tecnico, status=status, criado_em=agora,
                       prazo_sla=calcular_prazo(prioridade, agora)))
    db.commit()
