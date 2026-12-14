# Single payment reminder feature: POST /api/admin/inscriptions/send-reminder (protocolo+cpf)
import os, sys, pytest, requests
from dotenv import load_dotenv

sys.path.insert(0, '/app/backend')
load_dotenv('/app/backend/.env')
load_dotenv('/app/frontend/.env')

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL').rstrip('/')
from pymongo import MongoClient
mdb = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]

CPF = '52998224725'
PROTOCOLO = '2026777001'
EMAIL = 'delivered@resend.dev'
NOME = 'TESTE LEMBRETE'
ADMIN_USER = 'donas'
ADMIN_PASS = 'Seinao10@@'


def _cleanup():
    for c in ('inscricoes', 'cadastros', 'registrations', 'reminder_logs'):
        mdb[c].delete_many({'cpf': CPF})


@pytest.fixture(scope='module')
def token():
    r = requests.post(f"{BASE_URL}/api/admin/auth/login", json={'username': ADMIN_USER, 'password': ADMIN_PASS})
    assert r.status_code == 200, f"login failed: {r.status_code} {r.text}"
    tok = r.json().get('token') or r.json().get('access_token')
    assert tok
    return tok


@pytest.fixture(scope='module', autouse=True)
def create_registration(token):
    # cleanup any leftover test data for this cpf, then create the test registration
    _cleanup()
    # cadastro step
    r1 = requests.post(f"{BASE_URL}/api/track/registration", json={
        'page': 'cadastro', 'extra': {'nome': NOME, 'cpf': CPF, 'email': EMAIL}})
    assert r1.status_code == 200, r1.text
    # finalized step (this triggers 1 confirmation email - real send #1)
    r2 = requests.post(f"{BASE_URL}/api/track/registration", json={
        'page': 'inscricao', 'extra': {
            'nome': NOME, 'cpf': CPF, 'email': EMAIL,
            'cargo_codigo': '01', 'cargo_titulo': 'Cargo 1: Agente de Policia',
            'taxa': 'R$ 250,00', 'protocolo': PROTOCOLO,
            'finalized': True, 'stage': 'inscricao_finalizada'}})
    assert r2.status_code == 200, r2.text
    # verify persistence
    doc = mdb.inscricoes.find_one({'cpf': CPF, 'protocolo': PROTOCOLO, 'finalized': True})
    assert doc is not None, 'finalized inscription not persisted'
    assert doc['email'] == EMAIL
    yield
    _cleanup()


def _hdr(token):
    return {'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}


class TestSingleReminder:
    def test_no_token_unauthorized(self):
        r = requests.post(f"{BASE_URL}/api/admin/inscriptions/send-reminder",
                          json={'protocolo': PROTOCOLO, 'cpf': CPF})
        assert r.status_code in (401, 403), f"expected 401/403 got {r.status_code}"

    def test_wrong_protocolo_404(self, token):
        r = requests.post(f"{BASE_URL}/api/admin/inscriptions/send-reminder",
                          headers=_hdr(token), json={'protocolo': '0000000000', 'cpf': CPF})
        assert r.status_code == 404, f"expected 404 got {r.status_code} {r.text}"

    def test_paid_status_409(self, token):
        # set pix_status to 'pago' then restore
        orig = mdb.inscricoes.find_one({'cpf': CPF, 'protocolo': PROTOCOLO})
        orig_status = orig.get('pix_status')
        mdb.inscricoes.update_one({'cpf': CPF, 'protocolo': PROTOCOLO}, {'$set': {'pix_status': 'pago'}})
        try:
            r = requests.post(f"{BASE_URL}/api/admin/inscriptions/send-reminder",
                              headers=_hdr(token), json={'protocolo': PROTOCOLO, 'cpf': CPF})
            assert r.status_code == 409, f"expected 409 got {r.status_code} {r.text}"
        finally:
            mdb.inscricoes.update_one({'cpf': CPF, 'protocolo': PROTOCOLO},
                                      {'$set': {'pix_status': orig_status}})

    def test_valid_send_200_and_single_log(self, token):
        # ensure no prior reminder logs for this cpf
        mdb.reminder_logs.delete_many({'cpf': CPF})
        r = requests.post(f"{BASE_URL}/api/admin/inscriptions/send-reminder",
                          headers=_hdr(token), json={'protocolo': PROTOCOLO, 'cpf': CPF})
        assert r.status_code == 200, f"expected 200 got {r.status_code} {r.text}"
        data = r.json()
        assert data.get('ok') is True
        assert data.get('email') == EMAIL
        # exactly one reminder log for this cpf
        logs = list(mdb.reminder_logs.find({'cpf': CPF}))
        assert len(logs) == 1, f"expected 1 reminder log, got {len(logs)}"
        assert logs[0].get('status') == 'sent', f"log status: {logs[0].get('status')} err={logs[0].get('error')}"
        assert logs[0].get('email') == EMAIL
