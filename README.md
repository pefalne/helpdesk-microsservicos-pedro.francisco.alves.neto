# HelpDesk TI · versão em microsserviços

## 🎥 Vídeo de apresentação

[![Vídeo de apresentação](https://img.youtube.com/vi/54C8-XWdx6I/hqdefault.jpg)](https://youtu.be/54C8-XWdx6I)

▶️ **Assista:** https://youtu.be/54C8-XWdx6I


> 🎥 **Vídeo de demonstração:** _(link será adicionado aqui)_
>
> Aluno: **Pedro Francisco Alves Neto** 01864946 4 "B" · Arquitetura de Software · Prof. Filipe Cavalcante

O HelpDesk TI era um **monólito** (uma aplicação, um banco, uma implantação). Nesta versão ele foi dividido em
**cinco serviços independentes**, cada um com o **seu próprio banco**, conversando pela rede, atrás de um
**API Gateway**. A tela e todas as regras (SLA, transições de status e permissões por perfil) continuam iguais.

O enunciado está em [DESAFIO.md](DESAFIO.md), e o monólito original foi guardado em [`monolito/`](monolito/) para comparação.

## Arquitetura

```mermaid
flowchart TB
    Tela[Tela do HelpDesk<br/>navegador] -->|"porta 8000 (única exposta)"| GW

    subgraph Docker[Rede interna do Docker]
        GW[API Gateway<br/>confere o token, roteia, mostra a saúde]
        GW -->|/auth, /usuarios| SU[Serviço de Usuários<br/>login e emissão do token]
        GW -->|/ativos| SI[Serviço de Inventário]
        GW -->|/chamados| SC[Serviço de Chamados]
        GW -->|/notificacoes| SN[Serviço de Notificações]

        SC -->|"HTTP GET /usuarios/{id}<br/>timeout + disjuntor"| SU
        SC -->|"HTTP GET /ativos/{id}<br/>timeout + disjuntor"| SI

        SC -. "ChamadoAberto, ChamadoAtribuido,<br/>ChamadoResolvido (outbox)" .-> Fila[[Fila de eventos<br/>Redis]]
        Fila -. consome .-> SN
        SU -. limite de login .-> Fila

        SU --> BU[(PostgreSQL<br/>usuarios)]
        SI --> BI[(PostgreSQL<br/>inventario)]
        SC --> BC[(PostgreSQL<br/>chamados)]
        SN --> BN[(PostgreSQL<br/>notificacoes)]
    end
```

| Serviço | Pasta | Rotas | Banco | Depende de |
|---|---|---|---|---|
| **Gateway** | [`servicos/gateway`](servicos/gateway) | tudo (porta 8000) + a tela | nenhum | todos (só encaminha) |
| **Usuários** | [`servicos/usuarios`](servicos/usuarios) | `/auth/*`, `/usuarios/*` | `db-usuarios` | Redis (opcional) |
| **Inventário** | [`servicos/inventario`](servicos/inventario) | `/ativos/*` | `db-inventario` | ninguém |
| **Chamados** | [`servicos/chamados`](servicos/chamados) | `/chamados/*` | `db-chamados` | Usuários e Inventário (HTTP), fila (eventos) |
| **Notificações** | [`servicos/notificacoes`](servicos/notificacoes) | `/notificacoes` | `db-notificacoes` | fila (eventos) |
| Comum | [`servicos/comum`](servicos/comum) | biblioteca, não é serviço | nenhum | nenhum |

Cada pasta de serviço tem o seu `Dockerfile`, `requirements.txt` e `tests/`, e sobe sozinha
(por exemplo, `docker compose up --build inventario`).

## Como rodar

Precisa só do Docker:

```bash
docker compose up --build
```

Abra **http://localhost:8000** e entre com uma das contas abaixo (senha `Helpdesk2026`).

| E-mail | Perfil |
|---|---|
| `admin@empresa.com` | Administrador |
| `carla@empresa.com` / `diego@empresa.com` | Técnicos |
| `ana@empresa.com` / `bruno@empresa.com` | Solicitantes |

Não é preciso criar `.env`: na primeira subida, o contêiner `segredos` gera o segredo do JWT e as senhas dos bancos.
Para definir os seus, copie `.env.example` para `.env` (o `JWT_SEGREDO` do `.env` tem prioridade).

### Comandos úteis (os mesmos do vídeo)

```bash
docker compose ps                         # todos os contêineres e a saúde de cada um
curl localhost:8000/saude                 # o gateway mostra quais serviços estão no ar
curl -i localhost:8000/chamados           # sem token → 401
./scripts/teste-ponta-a-ponta.sh          # fluxo completo pelo gateway, com permissões e eventos
docker compose stop inventario            # derruba o Inventário…
curl localhost:8000/saude                 # …"degradado", inventario "fora do ar"
docker compose start inventario           # …e volta
docker volume ls | grep banco             # um volume de banco por serviço
docker compose logs -f chamados           # logs com o X-Request-ID de cada requisição
```

### Testes

Cada serviço tem os próprios testes (incluindo os de segurança) e roda separado:

```bash
cd servicos/chamados
pip install -r requirements-dev.txt
pytest -q
```

| Serviço | Testes | Destaques |
|---|---:|---|
| Usuários | 22 | login, bloqueio após 5 senhas erradas, token falso/vencido/`alg:none`, usuário desativado, hash scrypt |
| Inventário | 9 | permissões por perfil, token de outro segredo, validação do patrimônio |
| Chamados | 30 | SLA, transições, **Inventário fora → 503**, **timeout**, **disjuntor**, **fila fora não perde evento**, repasse do token |
| Notificações | 5 | evento vira aviso, evento repetido não duplica, evento inválido é ignorado, cada um vê só o seu |
| Gateway | 21 | roteamento, 401 antes de encaminhar, 503 com serviço fora, saúde degradada, CSP da tela |

No GitHub Actions ([`testes.yml`](.github/workflows/testes.yml)) cada serviço roda num job próprio, com `pip-audit`.
Depois um job sobe **tudo** com `docker compose up --build`, roda o teste ponta a ponta e confere que só o gateway publica porta.

## Decisões que tomei

**1. Um banco PostgreSQL por serviço, cada um numa rede só dele.**
Além de separar os bancos, cada banco fica numa rede Docker `internal` compartilhada **apenas** com o seu serviço.
O Chamados não consegue nem enxergar o banco de Usuários: a regra "nenhum serviço lê o banco do outro" é garantida pela rede, não só pela disciplina.
As chaves estrangeiras entre serviços (`solicitante_id`, `tecnico_id`, `ativo_id`) viraram números simples, conferidos pela rede no momento de abrir ou atribuir.

**2. Chamadas HTTP com timeout e disjuntor (circuit breaker).**
O Chamados chama `GET /usuarios/{id}` e `GET /ativos/{id}` com tempo limite (`TIMEOUT_SEGUNDOS`, padrão 2 s), repassando o token do usuário e o `X-Request-ID`.
Se o serviço não responde, a resposta é **503 com mensagem clara**. Depois de 3 falhas seguidas o disjuntor "abre" por 10 s, e o Chamados responde 503 **na hora**, sem esperar o timeout de novo nem sobrecarregar quem está caído.
O estado dos disjuntores aparece em `GET /saude` do Chamados.

**3. Eventos com caixa de saída (outbox) para não perder notificação.**
O evento é gravado na tabela `eventos_pendentes` **na mesma transação** do chamado. Uma thread envia os pendentes para a fila (Redis) a cada segundo.
Se o Redis ou o serviço de Notificações caírem, os chamados continuam sendo abertos e os avisos chegam quando tudo voltar.
O Notificações guarda o `id` do evento como único, então um evento entregue duas vezes não vira aviso duplicado.

**4. Token conferido em todo serviço, e também no gateway.**
O login fica só no serviço de Usuários, que assina o JWT. Todos os serviços conferem a assinatura com o mesmo segredo, sem consultar ninguém.
O gateway confere antes de encaminhar (defesa em profundidade) e os serviços conferem de novo.
O Usuários ainda checa no próprio banco se a conta continua ativa.

**5. Segredos gerados, nunca escritos.**
O contêiner `segredos` gera o segredo do JWT e as senhas dos 4 bancos num volume próprio, que os serviços montam só para leitura.
O Postgres lê a senha por `POSTGRES_PASSWORD_FILE`. Não há senha no código nem no `docker-compose.yml`, e mesmo assim tudo sobe sem nenhum passo manual.

**6. Biblioteca comum pequena, sem regra de negócio.**
`servicos/comum` tem só o que precisa ser **igual** em todos: leitura do token, cabeçalhos de segurança, formato dos erros e `/saude`.
Cada imagem instala uma cópia dela. Nenhum serviço importa código de outro serviço.

**7. Limite de tentativas de login no Redis.**
No monólito o limite ficava na memória do processo (o próprio SECURITY.md avisava o problema). Agora fica no Redis e vale mesmo com várias cópias do serviço de Usuários.
Se o Redis cair, o serviço volta a contar na memória em vez de liberar tudo.

**8. Rastreamento de ponta a ponta.**
O gateway cria um `X-Request-ID`, que é repassado ao Chamados e dele ao Inventário/Usuários. Ele aparece no log de cada serviço e na resposta, então dá para seguir um clique da tela por todos os contêineres.

**9. A tela mostra a saúde do sistema.**
O cabeçalho da tela tem um selo para cada serviço (verde no ar, vermelho fora), vindo de `GET /saude` do gateway. Quando o Inventário cai, a pessoa vê na hora o que está fora.

## O que mudou em relação ao monólito

| | Monólito | Microsserviços |
|---|---|---|
| Implantação | uma só | cada serviço é publicado e escalado sozinho |
| Banco | um, com chaves estrangeiras entre módulos | quatro, isolados por rede; integridade conferida pela rede |
| Falha | se cai, cai tudo | se o Inventário cai, login, lista e painel continuam |
| Notificação | chamada de função na mesma transação | evento assíncrono; Notificações pode cair sem afetar os chamados |
| Chamada entre módulos | função, nanossegundos | HTTP, milissegundos, pode falhar (por isso timeout e disjuntor) |
| Consistência | imediata | eventual nas notificações (chegam ~1 s depois) |
| Depuração | um log | vários logs, ligados pelo `X-Request-ID` |
| Operação | 1 contêiner | 11 contêineres, com mais memória e mais coisa para monitorar |

**Ficou melhor:** isolamento de falhas, times independentes, deploy por serviço, segurança em camadas (rede, gateway e serviço).
**Ficou mais difícil:** existe a rede no meio (latência, timeout, falha parcial), os dados estão espalhados e o ambiente é mais pesado para rodar e depurar.

## Segurança

Tudo o que o monólito protegia continua protegido. Veja [SECURITY.md](SECURITY.md) para a lista completa e o que mudou.

## Estrutura

```
servicos/
├── comum/          # biblioteca: token, segurança HTTP, erros, /saude
├── gateway/        # porta 8000, roteamento, tela (app/web)
├── usuarios/       # login, JWT, usuários, limite de tentativas
├── inventario/     # equipamentos
├── chamados/       # regras, SLA, clientes HTTP (timeout + disjuntor), outbox de eventos
└── notificacoes/   # consumidor da fila e avisos
scripts/teste-ponta-a-ponta.sh
docker-compose.yml  # 5 serviços + 4 bancos + fila + gerador de segredos
monolito/           # versão original, para comparação
```
