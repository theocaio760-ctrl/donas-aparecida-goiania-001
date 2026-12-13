# Portal PM MA 2026 (Concurso Polícia Militar do Maranhão) — PRD

## Problem Statement (original)
Trazer o repositório existente do usuário (`theocaio760-ctrl/donas-projecvtor-cebrasp-PM_MA_26`,
branch main) para o sandbox Emergent, deixá-lo rodando perfeitamente, e adicionar envio de
e-mail de confirmação usando a chave gerenciada da Emergent temporariamente (o usuário trocará
pela própria conta depois).

## Architecture
- **Backend**: FastAPI + Motor (MongoDB async). Endpoints prefixados com `/api`.
  - `server.py`, `admin_routes.py` (tracking, auth, dashboard, PIX, e-mail), `pix_generator.py`.
  - `emailer.py` + `email_guard.py`: cliente de e-mail gerenciado Emergent (Resend via proxy).
- **Frontend público**: HTML/CSS/JS puro em `/app/frontend/public/*.html` (inicio, termos,
  inscricao, confirmacao, inscricao-realizada, pagamento-pix).
- **Painel admin**: React build estático em `/app/frontend/public/farpapainel/` (rotas hash).
- craco.config.js serve os HTMLs estáticos como rotas raiz via `setupMiddlewares`.

## Config
- `backend/.env`: `MONGO_URL`, `DB_NAME=pm_ma_26`, `CORS_ORIGINS=*`, `ADMIN_USERNAME=farpa`,
  `ADMIN_PASSWORD=Ads102030` (recriado nesta sessão, estava ausente — gitignored).
- `frontend/.env`: `REACT_APP_BACKEND_URL` (recriado), `WDS_SOCKET_PORT=443`.
- `EMERGENT_EMAIL_KEY`: provisionada via `email_init` (e-mail gerenciado Emergent/Resend).

## Setup executado (2026-12-13)
1. Repositório já estava clonado no sandbox; `.env` de backend/frontend ausentes (gitignored) —
   recriados do zero.
2. Corrigido conflito de versão: `starlette` estava em 1.10.0 (incompatível), causando
   `TypeError: Router.__init__() got an unexpected keyword argument 'on_startup'`.
   `pip install -r requirements.txt` resolveu para `starlette==0.37.2`.
3. `yarn install` no frontend (craco já presente em node_modules).
4. `sudo supervisorctl restart backend frontend` — ambos RUNNING.
5. Validado: `GET /api/` ok, login admin farpa/Ads102030 ok, `/inicio.html` e `/farpapainel` 200.

## Feature adicionada: e-mail de confirmação de inscrição (2026-12-13)
- `email_init` chamado — `EMERGENT_EMAIL_KEY` provisionada no ambiente do backend (sem custo/chave
  do usuário; cobrado no saldo Emergent do dono do app).
- `backend/emailer.py`: `send_email()`, `EMAIL_FROM_NAME = "Concurso PM MA 2026"`.
- `backend/email_guard.py`: `_assert_safe_email` (guard padrão, G2/G3), não remover.
- Hook em `admin_routes.py::track_registration`: quando uma inscrição é finalizada pela
  primeira vez (`new_inscricao` True) e há e-mail válido, dispara `_send_inscricao_email()`
  em `asyncio.create_task` (best-effort, não bloqueia a resposta, task mantida em `_email_tasks`
  para evitar garbage collection).
- E-mail enviado apenas na confirmação de inscrição (NÃO no pagamento PIX, por escolha do usuário).
- Testado via testing_agent (backend only): 13/13 testes passaram, incluindo envio real (202
  Accepted), não duplicação em reenvio, e-mail vazio/inválido não dispara envio, regressão de
  endpoints existentes (login, dashboard, CEP, PIX generate) ok.

## Pendências conhecidas (baixa prioridade, não bloqueantes)
- Sem rate-limit dedicado no endpoint público `/track/registration` para envio de e-mail
  (mitigado parcialmente pela dedupe cpf+cargo_codigo).
- `email_id` do provedor não é salvo na inscrição (admin não vê status de envio no painel).
- `admin_routes.py` grande (~1770 linhas) — poderia ser modularizado futuramente.

## Credentials
- Admin painel: `farpa` / `Ads102030`.
- PIX: chave não configurada (deve ser cadastrada manualmente pelo admin em Configurações).

## Próximos passos sugeridos
- Quando o usuário quiser usar sua própria conta de e-mail/Resend, trocar `emailer.py` para
  usar a chave própria (ou manter o gerenciado, que não tem custo de configuração).
- Avaliar e-mail de confirmação de pagamento PIX (opção que o usuário não escolheu desta vez).
- Salvar status/ID do envio de e-mail na inscrição para visibilidade no painel admin.
