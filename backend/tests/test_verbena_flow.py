"""
Backend tests for Aparecida de Goiania concurso (Instituto Verbena/UFG).
Covers: favicon static assets, track/access, track/registration,
admin auth login + dashboard KPIs, pix/generate.
"""
import os
import re
import time
import requests

def _load_base_url():
    url = os.environ.get('REACT_APP_BACKEND_URL')
    if url:
        return url.rstrip('/')
    # fallback: read from frontend/.env
    env_path = '/app/frontend/.env'
    with open(env_path) as f:
        for line in f:
            if line.startswith('REACT_APP_BACKEND_URL='):
                return line.split('=', 1)[1].strip().rstrip('/')
    raise RuntimeError("REACT_APP_BACKEND_URL not found")

BASE_URL = _load_base_url()
ADMIN_USER = "donas"
ADMIN_PASS = "Seinao10@@"

# Unique test identifiers
TS = str(int(time.time()))
TEST_CPF = "52998224725"  # valid test CPF
TEST_NOME = f"TEST_Candidato {TS}"
TEST_EMAIL = "delivered@resend.dev"


# ---------------- Favicon static assets ----------------
class TestFavicon:
    def test_favicon_verbena_ico(self):
        r = requests.get(f"{BASE_URL}/favicon-verbena.ico")
        assert r.status_code == 200, f"favicon-verbena.ico status {r.status_code}"
        ct = r.headers.get('content-type', '')
        assert 'icon' in ct or 'image' in ct or 'octet-stream' in ct, f"unexpected content-type {ct}"
        assert len(r.content) > 1000, "favicon too small"

    def test_favicon_ico(self):
        r = requests.get(f"{BASE_URL}/favicon.ico")
        assert r.status_code == 200, f"favicon.ico status {r.status_code}"
        assert len(r.content) > 1000, "favicon too small"

    def test_both_favicons_identical(self):
        a = requests.get(f"{BASE_URL}/favicon-verbena.ico").content
        b = requests.get(f"{BASE_URL}/favicon.ico").content
        assert a == b, "favicon.ico and favicon-verbena.ico differ"


# ---------------- Static pages have correct favicon link ----------------
class TestPagesFavicon:
    PAGES = [
        "/", "/inicio.html", "/termos", "/inscricao.html",
        "/dados-inscricao.html", "/confirmacao", "/inscricao-realizada",
        "/pagamento-pix", "/minhas-inscricoes",
    ]

    def test_pages_reference_verbena_favicon(self):
        failures = []
        for p in self.PAGES:
            r = requests.get(f"{BASE_URL}{p}")
            if r.status_code != 200:
                failures.append(f"{p} -> HTTP {r.status_code}")
                continue
            if 'favicon-verbena.ico' not in r.text:
                failures.append(f"{p} -> no favicon-verbena.ico link")
        assert not failures, f"Favicon issues: {failures}"

    def test_no_forbidden_visible_text(self):
        # Check visible body text doesn't mention Pernambuco / Cebraspe in headings/title
        r = requests.get(f"{BASE_URL}/inicio.html")
        text = r.text.lower()
        assert 'aparecida de goi' in text, "home missing Aparecida de Goiania reference"
        # title/headings should not advertise old concurso
        assert 'polícia civil de pernambuco' not in text
        assert 'pc pe' not in text


# ---------------- track/access ----------------
class TestTrackAccess:
    def test_track_access_increments(self):
        # KPIs before
        token = _admin_token()
        if not token:
            import pytest
            pytest.skip("admin login failed")
        before = requests.get(f"{BASE_URL}/api/admin/dashboard/kpis",
                              headers={"Authorization": f"Bearer {token}"}).json()
        acessos_before = before.get('acessos', 0)

        # unique visitor so it is counted
        r = requests.post(f"{BASE_URL}/api/track/access", json={
            "page": "/",
            "user_agent": "pytest-agent",
            "extra": {"visitor_id": f"TEST_{TS}"}
        })
        assert r.status_code == 200, f"track/access status {r.status_code}"
        assert r.json().get('ok') is True

        time.sleep(1)
        after = requests.get(f"{BASE_URL}/api/admin/dashboard/kpis",
                             headers={"Authorization": f"Bearer {token}"}).json()
        acessos_after = after.get('acessos', 0)
        assert acessos_after >= acessos_before + 1, \
            f"acessos not incremented: before={acessos_before} after={acessos_after}"


# ---------------- admin auth ----------------
class TestAdminAuth:
    def test_login_success(self):
        r = requests.post(f"{BASE_URL}/api/admin/auth/login",
                          json={"username": ADMIN_USER, "password": ADMIN_PASS})
        assert r.status_code == 200, f"login status {r.status_code}: {r.text}"
        data = r.json()
        assert isinstance(data.get('token'), str) and len(data['token']) > 0
        assert data['user']['username'] == ADMIN_USER

    def test_login_invalid(self):
        r = requests.post(f"{BASE_URL}/api/admin/auth/login",
                          json={"username": ADMIN_USER, "password": "wrongpass"})
        assert r.status_code == 401

    def test_kpis_requires_auth(self):
        r = requests.get(f"{BASE_URL}/api/admin/dashboard/kpis")
        assert r.status_code in (401, 403), f"expected auth error got {r.status_code}"


# ---------------- track/registration (finalized) + persistence ----------------
class TestRegistration:
    def test_registration_finalized_persists(self):
        token = _admin_token()
        if not token:
            import pytest
            pytest.skip("admin login failed")
        payload = {
            "page": "/confirmacao",
            "user_agent": "pytest-agent",
            "extra": {
                "nome": TEST_NOME,
                "cpf": TEST_CPF,
                "email": TEST_EMAIL,
                "stage": "inscricao_finalizada",
                "concurso": "Concurso Aparecida de Goiania 2026",
                "cargo": "Agente Educativo",
                "cargo_codigo": "01",
                "valor": 130.00,
            }
        }
        r = requests.post(f"{BASE_URL}/api/track/registration", json=payload)
        assert r.status_code == 200, f"registration status {r.status_code}: {r.text}"
        time.sleep(1)
        # verify appears in admin inscriptions list with correct cargo & valor
        hdr = {"Authorization": f"Bearer {token}"}
        lr = requests.get(f"{BASE_URL}/api/admin/inscriptions?q={TEST_CPF}", headers=hdr)
        assert lr.status_code == 200, f"inscriptions list returned {lr.status_code}"
        body = lr.json()
        items = body.get('items') if isinstance(body, dict) else body
        mine = [it for it in (items or []) if TEST_CPF in str(it.get('cpf', ''))]
        assert mine, "test inscricao not found in admin inscriptions list"
        insc = mine[0]
        assert float(insc.get('valor')) == 130.00, f"valor mismatch: {insc.get('valor')}"

        # cleanup: delete the test inscricao we created
        insc_id = insc.get('id')
        if insc_id:
            dr = requests.delete(f"{BASE_URL}/api/admin/inscriptions/{insc_id}", headers=hdr)
            assert dr.status_code in (200, 204, 404)


# ---------------- pix/generate ----------------
class TestPixGenerate:
    def test_generate_pix_130(self):
        r = requests.post(f"{BASE_URL}/api/pix/generate", json={
            "valor": 130.00,
            "txid": f"TEST{TS[-6:]}",
            "info": "Inscricao Agente Educativo",
            "cpf": TEST_CPF,
            "cargo_codigo": "01",
        })
        if r.status_code == 400 and 'Chave PIX' in r.text:
            import pytest
            pytest.skip("PIX key NOT configured in settings collection (environment config issue)")
        assert r.status_code == 200, f"pix/generate status {r.status_code}: {r.text}"
        data = r.json()
        assert data.get('pix_code'), "missing pix_code"
        assert data.get('qr_png_base64'), "missing qr_png_base64"
        assert data.get('key'), "missing pix key (not configured?)"
        assert float(data.get('valor')) == 130.00

    def test_generate_pix_150(self):
        r = requests.post(f"{BASE_URL}/api/pix/generate", json={
            "valor": 150.00,
            "txid": f"TEST{TS[-6:]}B",
            "info": "Inscricao PE-I",
            "cpf": TEST_CPF,
            "cargo_codigo": "03",
        })
        if r.status_code == 400 and 'Chave PIX' in r.text:
            import pytest
            pytest.skip("PIX key NOT configured in settings collection (environment config issue)")
        assert r.status_code == 200
        assert float(r.json().get('valor')) == 150.00


def _admin_token():
    r = requests.post(f"{BASE_URL}/api/admin/auth/login",
                      json={"username": ADMIN_USER, "password": ADMIN_PASS})
    if r.status_code == 200:
        return r.json().get('token')
    return None
