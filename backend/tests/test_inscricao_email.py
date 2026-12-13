# Regression: inscription confirmation email (Emergent managed email) + core endpoints
import os
import random
import time
import asyncio
import pytest
import requests
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

load_dotenv('/app/frontend/.env')
load_dotenv('/app/backend/.env')
BASE_URL = os.environ.get('REACT_APP_BACKEND_URL').rstrip('/')
LOG = '/var/log/supervisor/backend.err.log'
SEND_LINE = 'POST https://integrations.emergentagent.com/api/v1/email/send "HTTP/1.1 202 Accepted"'
TEST_CPF = '999' + ''.join(random.choice('0123456789') for _ in range(8))
TEST_CPF_NOEMAIL = '998' + ''.join(random.choice('0123456789') for _ in range(8))
TEST_CPF_BAD = '997' + ''.join(random.choice('0123456789') for _ in range(8))
CPFS = [TEST_CPF, TEST_CPF_NOEMAIL, TEST_CPF_BAD]


def _log_count():
    try:
        with open(LOG, errors='ignore') as f:
            return f.read().count(SEND_LINE)
    except FileNotFoundError:
        return -1


def _payload(cpf, email, cargo='TEST01'):
    return {'page': 'inscricao.html', 'user_agent': 'pytest', 'extra': {
        'finalized': True, 'email': email, 'nome': 'TEST_Candidato Email', 'cpf': cpf,
        'cargo_codigo': cargo, 'cargo_titulo': 'TEST_Soldado PM', 'protocolo': f'TEST{cpf}',
        'taxa': 'R$ 120,00', 'concurso': 'TEST_PM MA 2026'}}


def _db_call(coro_fn):
    async def run():
        db = AsyncIOMotorClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
        return await coro_fn(db)
    return asyncio.run(run())


@pytest.fixture(scope='module')
def token():
    r = requests.post(f'{BASE_URL}/api/admin/auth/login', json={'username': 'farpa', 'password': 'Ads102030'})
    assert r.status_code == 200, r.text
    return r.json().get('token') or r.json().get('access_token')


@pytest.fixture(scope='module', autouse=True)
def cleanup():
    yield
    async def c(db):
        for cpf in CPFS:
            await db.inscricoes.delete_many({'cpf': cpf})
            await db.cadastros.delete_many({'cpf': cpf})
            await db.registrations.delete_many({'cpf': cpf})
            await db.events.delete_many({'meta.cpf': cpf})
    _db_call(c)


class TestCore:
    def test_health(self):
        r = requests.get(f'{BASE_URL}/api/')
        assert r.status_code == 200
        assert r.json() == {'message': 'Painel Administrativo API'}

    def test_login(self, token):
        assert isinstance(token, str) and len(token) > 20

    def test_login_bad(self):
        r = requests.post(f'{BASE_URL}/api/admin/auth/login', json={'username': 'farpa', 'password': 'x'})
        assert r.status_code in (400, 401, 403)

    def test_inicio_html(self):
        r = requests.get(f'{BASE_URL}/inicio.html')
        assert r.status_code == 200
        t = r.text.lower()
        assert 'cebraspe' in t or 'pm' in t

    def test_farpapainel(self):
        r = requests.get(f'{BASE_URL}/farpapainel')
        assert r.status_code == 200

    def test_kpis(self, token):
        r = requests.get(f'{BASE_URL}/api/admin/dashboard/kpis', headers={'Authorization': f'Bearer {token}'})
        assert r.status_code == 200
        assert isinstance(r.json(), dict)

    def test_kpis_unauth(self):
        r = requests.get(f'{BASE_URL}/api/admin/dashboard/kpis')
        assert r.status_code in (401, 403)

    def test_cep(self):
        r = requests.get(f'{BASE_URL}/api/cep/65010000')
        assert r.status_code == 200, r.text

    def test_pix_generate(self):
        r = requests.post(f'{BASE_URL}/api/pix/generate', json={'valor': 120.0, 'txid': 'TEST123'})
        assert r.status_code in (200, 400), r.text
        if r.status_code == 200:
            assert r.json()['pix_code'].startswith('000201')


class TestEmail:
    def test_new_inscricao_sends_email(self):
        before = _log_count()
        r = requests.post(f'{BASE_URL}/api/track/registration', json=_payload(TEST_CPF, 'delivered@resend.dev'))
        assert r.status_code == 200 and r.json() == {'ok': True}
        doc = _db_call(lambda db: db.inscricoes.find_one({'cpf': TEST_CPF}, {'_id': 0}))
        assert doc and doc['email'] == 'delivered@resend.dev' and doc['cargo_titulo'] == 'TEST_Soldado PM'
        for _ in range(20):
            time.sleep(1)
            if _log_count() > before:
                break
        assert _log_count() == before + 1, 'email send 202 line not found in log'

    def test_duplicate_inscricao_no_email(self):
        before = _log_count()
        r = requests.post(f'{BASE_URL}/api/track/registration', json=_payload(TEST_CPF, 'delivered@resend.dev'))
        assert r.status_code == 200
        time.sleep(6)
        assert _log_count() == before
        n = _db_call(lambda db: db.inscricoes.count_documents({'cpf': TEST_CPF}))
        assert n == 1

    def test_empty_email_no_send(self):
        before = _log_count()
        r = requests.post(f'{BASE_URL}/api/track/registration', json=_payload(TEST_CPF_NOEMAIL, ''))
        assert r.status_code == 200 and r.json() == {'ok': True}
        time.sleep(5)
        assert _log_count() == before

    def test_invalid_email_no_send(self):
        before = _log_count()
        r = requests.post(f'{BASE_URL}/api/track/registration', json=_payload(TEST_CPF_BAD, 'not-an-email'))
        assert r.status_code == 200 and r.json() == {'ok': True}
        time.sleep(5)
        assert _log_count() == before
