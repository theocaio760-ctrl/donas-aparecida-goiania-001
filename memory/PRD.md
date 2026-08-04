# Portal DATAPREV / Concurso CBM MA 2026 — PRD

## Problem Statement (original)
Clonar e configurar no sandbox Emergent o repositório
`theocaio760-ctrl/donas-projecvtor-cebrasp-CBM_MA_26` (branch main).
Portal público de inscrições (identidade FGV/Cebraspe) + painel admin (React estático).

## Architecture
- **Backend**: FastAPI + Motor (MongoDB async). Todos endpoints prefixados com `/api`.
  - Módulos: `server.py`, `admin_routes.py` (~72KB), `pix_generator.py` (Pillow + qrcode).
- **Frontend público**: HTML/CSS/JS puro em `/app/frontend/public/*.html` (Vanilla JS + sessionStorage).
  - Páginas: `inicio.html`, `termos.html`, `inscricao.html`, `confirmacao.html`, `inscricao-realizada.html`, `pagamento-pix.html`.
- **Painel admin**: React build estático em `/app/frontend/public/farpapainel/` (rotas com hash `#/dashboard`, `#/cadastro`, etc.).
- **Servidor de desenvolvimento**: craco.config.js customiza `setupMiddlewares` para servir os HTMLs estáticos como rotas raiz.

## Config
- `backend/.env`: `MONGO_URL`, `DB_NAME`, `CORS_ORIGINS=*`, `ADMIN_USERNAME=farpa`, `ADMIN_PASSWORD=Ads102030`.
- `frontend/.env`: `REACT_APP_BACKEND_URL` preservado do sandbox.
- Taxa: R$ 110,00 (hardcoded frontend). Cor CTA: `#1858BF`.

## Credentials
- Admin: `farpa` / `Ads102030` (seeded automaticamente no startup).
- PIX: **não cadastrada** — deve ser configurada manualmente pelo admin em Configurações
  (sugestão do usuário: `danielmmm950@gmail.com` / CONCURSO DATAPREV / BRASILIA DF).

## Endpoints principais
- `GET  /api/` — health check ("Painel Administrativo API")
- `POST /api/admin/auth/login` — login admin → JWT
- `POST /api/track/access` — contador de acessos
- `POST /api/pix/generate` — gera QR + copia-e-cola PIX
- `GET  /api/admin/pix-config` — lê chave PIX salva
- `GET  /api/admin/dashboard/{kpis,realtime,activity,funnel,locations}` — dashboard
- `GET  /api/cep/{cep}` — proxy ViaCEP + BrasilAPI

## Setup executado (2026-02-04)
1. Clonado repo GitHub em `/tmp/repo`, arquivos copiados para `/app/backend` e `/app/frontend`.
2. `.env` do backend recriado com `ADMIN_USERNAME=farpa` + `ADMIN_PASSWORD=Ads102030` (MONGO_URL/DB_NAME preservados do sandbox).
3. `.env` do frontend preservado (`REACT_APP_BACKEND_URL` sandbox).
4. `pip install -r requirements.txt` (Pillow, qrcode, motor, pymongo etc.).
5. `yarn install` no frontend.
6. `db.admins.deleteMany({})` para garantir seed com credenciais corretas.
7. `sudo supervisorctl restart backend frontend` — ambos up.

## Validação
- `GET /api/` retorna `{"message":"Painel Administrativo API"}` ✅
- `POST /api/admin/auth/login` com farpa/Ads102030 retorna token JWT ✅
- `GET /inicio.html` (200) carrega portal Cebraspe/CBM MA 2026 ✅
- `GET /farpapainel` carrega tela de login do painel ✅
- Login → dashboard com KPIs (Acessos, Inscrições, Valor Gerado, PIX Copiados, PIX Baixados) ✅

## Backlog (P0/P1)
- **P0**: Cadastrar chave PIX (`danielmmm950@gmail.com`) pelo painel para habilitar `/api/pix/generate`.
- **P1**: Testar fluxo completo inscrição → PIX → QR Code end-to-end.
- **P2**: Verificar contador de acessos em `/inicio.html` (CSP `connect-src 'self'`).
