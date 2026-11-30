"""Equipamentos de exemplo (só para aula). Os ids 1 a 3 são usados pelos chamados de exemplo."""
from sqlalchemy.orm import Session

from app import servico
from app.esquemas import AtivoCriar


def carregar(db: Session) -> None:
    if servico.listar(db):
        return
    for patrimonio, tipo, descricao, setor in [
        ("PAT-0001", "computador", "Desktop Dell OptiPlex", "Financeiro"),
        ("PAT-0002", "impressora", "Impressora HP LaserJet", "RH"),
        ("PAT-0003", "notebook", "Notebook Lenovo ThinkPad", "TI"),
    ]:
        servico.criar(db, AtivoCriar(patrimonio=patrimonio, tipo=tipo, descricao=descricao, setor=setor))
