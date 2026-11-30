#!/usr/bin/env bash
# Testa o sistema inteiro pelo gateway (precisa do `docker compose up` rodando).
# Uso: ./scripts/teste-ponta-a-ponta.sh [http://localhost:8000]
set -euo pipefail
API="${1:-http://localhost:8000}"
SENHA="${SENHA_EXEMPLO:-Helpdesk2026}"
campo() { python3 -c "import json,sys; print(json.load(sys.stdin)$1)"; }
ok() { echo "  ✔ $1"; }
falha() { echo "  ✘ $1"; exit 1; }
login() { curl -sf -X POST "$API/auth/login" -H 'Content-Type: application/json' -d "{\"email\":\"$1\",\"senha\":\"$SENHA\"}" | campo "['access_token']"; }
codigo() { curl -s -o /dev/null -w '%{http_code}' "$@"; }

echo "Saúde dos serviços:"; curl -sf "$API/saude"; echo

echo "Segurança:"
[ "$(codigo "$API/chamados")" = 401 ] && ok "sem token → 401" || falha "sem token"
[ "$(codigo -H 'Authorization: Bearer falso' "$API/ativos")" = 401 ] && ok "token falso → 401" || falha "token falso"

CARLA=$(login carla@empresa.com); ANA=$(login ana@empresa.com); BRUNO=$(login bruno@empresa.com)
ok "login da Carla (técnica), da Ana e do Bruno (solicitantes)"
H() { echo "Authorization: Bearer $1"; }

echo "Fluxo completo:"
CID=$(curl -sf -X POST "$API/chamados" -H "$(H "$ANA")" -H 'Content-Type: application/json' \
  -d '{"titulo":"Monitor piscando","descricao":"A tela apaga sozinha","prioridade":"alta","ativo_id":1}' | campo "['id']")
ok "Ana abriu o chamado #$CID (equipamento conferido no Inventário)"
curl -sf -X PATCH "$API/chamados/$CID/atribuir" -H "$(H "$CARLA")" -H 'Content-Type: application/json' -d '{"tecnico_id":4}' >/dev/null
ok "Carla atribuiu a si mesma (técnica conferida no Usuários)"
curl -sf -X POST "$API/chamados/$CID/comentarios" -H "$(H "$CARLA")" -H 'Content-Type: application/json' -d '{"texto":"Trocando o cabo."}' >/dev/null
ok "Carla comentou"
curl -sf -X PATCH "$API/chamados/$CID/status" -H "$(H "$CARLA")" -H 'Content-Type: application/json' -d '{"status":"resolvido"}' >/dev/null
ok "Carla resolveu"
STATUS=$(curl -sf -X PATCH "$API/chamados/$CID/status" -H "$(H "$ANA")" -H 'Content-Type: application/json' -d '{"status":"fechado"}' | campo "['status']")
[ "$STATUS" = fechado ] && ok "Ana confirmou e fechou" || falha "fechar"

echo "Permissões:"
[ "$(codigo -H "$(H "$BRUNO")" "$API/chamados/$CID")" = 404 ] && ok "Bruno não vê o chamado da Ana (404)" || falha "Bruno viu o chamado da Ana"
[ "$(codigo -X POST -H "$(H "$ANA")" -H 'Content-Type: application/json' -d '{"patrimonio":"PAT-9","tipo":"outro","descricao":"X","setor":"TI"}' "$API/ativos")" = 403 ] \
  && ok "Ana não cadastra equipamento (403)" || falha "Ana cadastrou equipamento"

echo "Eventos (Chamados → fila → Notificações):"
for _ in $(seq 1 15); do
  TIPOS=$(curl -sf -H "$(H "$ANA")" "$API/notificacoes" | python3 -c "import json,sys; print(' '.join(n['tipo'] for n in json.load(sys.stdin)))")
  [[ "$TIPOS" == *ChamadoResolvido* ]] && break; sleep 1
done
[[ "$TIPOS" == *ChamadoAberto*ChamadoResolvido* ]] && ok "Ana recebeu: $TIPOS" || falha "notificações da Ana: '$TIPOS'"
echo "Tudo certo."
