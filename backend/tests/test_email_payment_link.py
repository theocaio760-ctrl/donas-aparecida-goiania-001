"""Tests for neutral email templates + public inscricao endpoint + pre-filled PIX payment flow.

Covers the feature: remove 3rd-party logo/heavy blue bar from emails, add 'Pagar Inscrição'
button in the reminder email, and public endpoint to pre-populate /pagamento-pix via ?t=<id>.
"""
import os
import re
import sys
import uuid
import asyncio
import importlib

import pytest
import requests

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _BACKEND_DIR)

# Load the real backend .env so APP_URL / MONGO_URL / DB_NAME match the running server
from dotenv import load_dotenv  # noqa: E402
load_dotenv(os.path.join(_BACKEND_DIR, '.env'))
# REACT_APP_BACKEND_URL lives in frontend/.env
load_dotenv(os.path.join(os.path.dirname(_BACKEND_DIR), 'frontend', '.env'))

BASE_URL = os.environ['REACT_APP_BACKEND_URL'].rstrip('/')

import admin_routes  # noqa: E402
from email_guard import _assert_safe_email  # noqa: E402
from emailer import EMAIL_FROM_NAME  # noqa: E402

APP_URL = (os.environ.get('APP_URL') or '').strip().rstrip('/')

# Wire up a mongo db so helper functions (insert_event) used inside email senders work in-process
from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402
_test_client = AsyncIOMotorClient(os.environ['MONGO_URL'])
admin_routes.set_db(_test_client[os.environ['DB_NAME']])


# ---------------- Email template: reminder ----------------
SAMPLE_INSC = {
    'id': 'test-token-1234',
    'nome': 'TEST_FULANO DA SILVA',
    'cpf': '39053344705',
    'email': 'delivered@resend.dev',
    'concurso': 'Concurso PC PE 2026',
    'edital': '001/2026',
    'cargo_titulo': 'Agente de Polícia',
    'cargo_codigo': '101',
    'valor': 180.50,
    'taxa': 'R$ 180,50',
    'protocolo': 'PROT-TEST-1',
    'localidade': 'Recife/PE',
}


class TestReminderEmailTemplate:
    def test_reminder_has_payment_button_absolute_https(self):
        html = admin_routes._build_reminder_html(SAMPLE_INSC)
        assert 'Pagar Inscrição' in html
        expected = f"{APP_URL}/pagamento-pix?t={SAMPLE_INSC['id']}"
        assert expected in html, f"Expected payment URL {expected} in reminder html"
        assert 'data-testid="email-link-pagar"' in html

    def test_reminder_status_pending(self):
        html = admin_routes._build_reminder_html(SAMPLE_INSC)
        assert 'Pagamento pendente' in html

    def test_reminder_has_all_sections(self):
        html = admin_routes._build_reminder_html(SAMPLE_INSC)
        for section in ('Detalhes da inscrição', 'Detalhes da vaga', 'Detalhes do concurso'):
            assert section in html, f"Missing section: {section}"
        # value + masked cpf + cargo appear
        assert 'R$ 180,50' in html
        assert 'Agente de Polícia' in html
        assert 'PROT-TEST-1' in html

    def test_reminder_no_third_party_image_or_logo(self):
        html = admin_routes._build_reminder_html(SAMPLE_INSC)
        assert '<img' not in html.lower(), "Reminder email must not contain any image/logo"
        assert 'cebraspe' not in html.lower()
        assert 'sebraspi' not in html.lower()

    def test_reminder_passes_safety_guard(self):
        html = admin_routes._build_reminder_html(SAMPLE_INSC)
        # must not raise
        _assert_safe_email(f'Lembrete - {EMAIL_FROM_NAME}', html)

    def test_reminder_header_is_neutral_brand_text(self):
        html = admin_routes._build_reminder_html(SAMPLE_INSC)
        assert EMAIL_FROM_NAME in html


# ---------------- Email template: confirmation (capture via send_email patch) ----------------
class TestConfirmationEmailTemplate:
    def _capture_html(self):
        captured = {}

        async def fake_send_email(*, to, subject, html, idempotency_key=None):
            captured['to'] = to
            captured['subject'] = subject
            captured['html'] = html
            return 'fake-id'

        orig = admin_routes.send_email
        orig_ev = admin_routes.insert_event

        async def noop_event(*a, **k):
            return None

        admin_routes.send_email = fake_send_email
        admin_routes.insert_event = noop_event
        try:
            asyncio.get_event_loop().run_until_complete(
                admin_routes._send_inscricao_email(SAMPLE_INSC)
            )
        finally:
            admin_routes.send_email = orig
            admin_routes.insert_event = orig_ev
        return captured

    def test_confirmation_status_pending_and_no_payment_button(self):
        cap = self._capture_html()
        html = cap.get('html', '')
        assert html, "No confirmation email captured"
        assert 'Pendente de pagamento' in html
        assert 'Pagar Inscrição' not in html, "Confirmation email must NOT have payment button"

    def test_confirmation_has_protocol_value_cpf_local(self):
        html = self._capture_html().get('html', '')
        assert 'PROT-TEST-1' in html
        assert 'R$ 180,50' in html
        assert 'Recife/PE' in html
        # masked cpf
        assert '390.533.***-05' in html

    def test_confirmation_no_third_party_image(self):
        html = self._capture_html().get('html', '')
        assert '<img' not in html.lower()
        assert 'cebraspe' not in html.lower()

    def test_confirmation_passes_safety_guard(self):
        html = self._capture_html().get('html', '')
        _assert_safe_email(f'Inscrição confirmada - {EMAIL_FROM_NAME}', html)


# ---------------- Public endpoint ----------------
class TestPublicInscricaoEndpoint:
    def test_token_not_found_returns_404(self):
        r = requests.get(f"{BASE_URL}/api/public/inscricao/{uuid.uuid4()}")
        assert r.status_code == 404

    def test_existing_token_returns_fields(self, created_inscricao):
        token, cpf, valor, taxa = created_inscricao
        r = requests.get(f"{BASE_URL}/api/public/inscricao/{token}")
        assert r.status_code == 200, r.text
        data = r.json()
        for key in ('nome', 'cpf', 'protocolo', 'cargo_titulo', 'cargo_codigo', 'valor', 'taxa'):
            assert key in data, f"Missing key {key} in public response"
        # valor is the REAL value passed, not hardcoded 250
        assert float(data['valor']) == valor, f"Expected real valor {valor}, got {data['valor']}"
        assert data['taxa'] == taxa
        assert data['valor'] != 250.0


# ---------------- End-to-end: create inscricao -> public endpoint real value ----------------
@pytest.fixture(scope="module")
def created_inscricao():
    """Create a TEST inscricao via the public tracking endpoint; return (id, cpf, valor, taxa).
    Cleans up via direct mongo delete at teardown."""
    cpf = '39053344705'  # valid test CPF
    valor = 180.50
    taxa = 'R$ 180,50'
    payload = {
        "page": "/confirmacao",
        "user_agent": "pytest",
        "extra": {
            "nome": "TEST_FULANO PUBLICO",
            "cpf": cpf,
            "email": "delivered@resend.dev",
            "finalized": True,
            "concurso": "Concurso PC PE 2026",
            "edital": "001/2026",
            "cargo_titulo": "Escrivão de Polícia",
            "cargo_codigo": "202",
            "valor": valor,
            "taxa": taxa,
            "protocolo": "PROT-E2E-TEST",
            "localidade": "Recife/PE",
        },
    }
    r = requests.post(f"{BASE_URL}/api/track/registration", json=payload)
    assert r.status_code == 200, r.text

    # fetch generated id directly from mongo
    from motor.motor_asyncio import AsyncIOMotorClient

    async def _get_id():
        c = AsyncIOMotorClient(os.environ['MONGO_URL'])
        db = c[os.environ['DB_NAME']]
        doc = await db.inscricoes.find_one({'cpf': cpf, 'cargo_codigo': '202'})
        c.close()
        return doc['id'] if doc else None

    token = asyncio.get_event_loop().run_until_complete(_get_id())
    assert token, "Inscricao was not created in mongo"

    yield (token, cpf, valor, taxa)

    # teardown: delete only what we created
    async def _cleanup():
        c = AsyncIOMotorClient(os.environ['MONGO_URL'])
        db = c[os.environ['DB_NAME']]
        await db.inscricoes.delete_many({'cpf': cpf, 'cargo_codigo': '202'})
        await db.cadastros.delete_many({'cpf': cpf})
        await db.registrations.delete_many({'cpf': cpf})
        c.close()

    asyncio.get_event_loop().run_until_complete(_cleanup())


class TestEndToEndRealValue:
    def test_created_inscricao_public_value_correct(self, created_inscricao):
        token, cpf, valor, taxa = created_inscricao
        r = requests.get(f"{BASE_URL}/api/public/inscricao/{token}")
        assert r.status_code == 200
        data = r.json()
        assert float(data['valor']) == 180.50
        assert data['taxa'] == 'R$ 180,50'
        assert data['cargo_titulo'] == 'Escrivão de Polícia'
