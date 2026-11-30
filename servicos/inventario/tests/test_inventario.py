import jwt

from helpdesk_comum import config

ATIVO = {"patrimonio": "PAT-1", "tipo": "impressora", "descricao": "HP", "setor": "RH"}


def test_tecnico_cadastra_ativo_e_filtra_por_setor(cliente, contas):
    cliente.post("/ativos", headers=contas["carla"], json=ATIVO)
    cliente.post("/ativos", headers=contas["admin"], json={**ATIVO, "patrimonio": "PAT-2", "setor": "TI"})
    assert len(cliente.get("/ativos", params={"setor": "RH"}, headers=contas["ana"]).json()) == 1


def test_obter_ativo(cliente, contas):
    aid = cliente.post("/ativos", headers=contas["carla"], json=ATIVO).json()["id"]
    assert cliente.get(f"/ativos/{aid}", headers=contas["ana"]).json()["patrimonio"] == "PAT-1"


def test_ativo_inexistente(cliente, contas):
    assert cliente.get("/ativos/999", headers=contas["ana"]).status_code == 404


def test_patrimonio_repetido(cliente, contas):
    cliente.post("/ativos", headers=contas["carla"], json=ATIVO)
    assert cliente.post("/ativos", headers=contas["carla"], json=ATIVO).status_code == 422


# ---------- segurança ----------

def test_rotas_exigem_login(cliente):
    assert cliente.get("/ativos").status_code == 401
    assert cliente.get("/ativos/1").status_code == 401
    assert cliente.post("/ativos", json=ATIVO).status_code == 401


def test_solicitante_nao_cadastra_ativo(cliente, contas):
    assert cliente.post("/ativos", headers=contas["ana"], json=ATIVO).status_code == 403


def test_token_de_outro_segredo(cliente):
    falso = jwt.encode({"sub": "1", "perfil": "admin", "iss": config.JWT_EMISSOR, "iat": 1, "exp": 9999999999},
                       "segredo-de-outra-pessoa-com-mais-de-32-caracteres", algorithm="HS256")
    assert cliente.get("/ativos", headers={"Authorization": f"Bearer {falso}"}).status_code == 401


def test_patrimonio_com_caracteres_invalidos(cliente, contas):
    assert cliente.post("/ativos", headers=contas["carla"], json={**ATIVO, "patrimonio": "<script>"}).status_code == 422


def test_campo_extra_recusado(cliente, contas):
    assert cliente.post("/ativos", headers=contas["carla"], json={**ATIVO, "id": 5}).status_code == 422
