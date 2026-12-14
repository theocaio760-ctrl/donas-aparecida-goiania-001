# Local de prova (localidade) bug: track_registration persistence + legacy _with_localidade fallback + reminder HTML
import os, sys, asyncio, pytest, requests
from dotenv import load_dotenv

sys.path.insert(0, '/app/backend')
load_dotenv('/app/backend/.env')
load_dotenv('/app/frontend/.env')
BASE_URL = os.environ.get('REACT_APP_BACKEND_URL').rstrip('/')
CPF = '52998224725'

from pymongo import MongoClient
mdb = MongoClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]


def _cleanup():
    for c in ('inscricoes', 'cadastros', 'registrations'):
        mdb[c].delete_many({'cpf': CPF})


@pytest.fixture(scope='module', autouse=True)
def cleanup():
    _cleanup()
    yield
    _cleanup()


def _post(extra):
    r = requests.post(f'{BASE_URL}/api/track/registration',
                      json={'page': '/confirmacao.html', 'user_agent': 'pytest', 'extra': extra}, timeout=30)
    assert r.status_code == 200, r.text
    assert r.json().get('ok') is True


def test_track_stores_localidade_from_form_data():
    _post({'nome': 'TEST_Localidade', 'cpf': CPF, 'stage': 'cadastro',
           'form_data': {'NOME': 'TEST_Localidade', 'MUNICIPIO_PROVA': 'Recife / PE', 'UF_PROVA': 'PE'}})
    cad = mdb.cadastros.find_one({'cpf': CPF})
    assert cad and cad['form_data']['MUNICIPIO_PROVA'] == 'Recife / PE'
    _post({'nome': 'TEST_Localidade', 'cpf': CPF, 'email': 'delivered@resend.dev', 'cargo_codigo': '01',
           'cargo_titulo': 'Cargo 1: Agente de Policia', 'taxa': 'R$ 250,00', 'protocolo': '2026555001',
           'finalized': True, 'form_data': {'MUNICIPIO_PROVA': 'Recife / PE'}})
    insc = mdb.inscricoes.find_one({'cpf': CPF})
    assert insc is not None
    assert insc['localidade'] == 'Recife / PE'
    assert insc['valor'] == 250.0


def test_explicit_localidade_wins():
    _post({'nome': 'TEST_Localidade', 'cpf': CPF, 'email': 'delivered@resend.dev', 'cargo_codigo': '01',
           'finalized': True, 'localidade': 'Caruaru / PE', 'form_data': {'MUNICIPIO_PROVA': 'Recife / PE'}})
    assert mdb.inscricoes.find_one({'cpf': CPF})['localidade'] == 'Caruaru / PE'
    assert mdb.inscricoes.count_documents({'cpf': CPF}) == 1


def test_legacy_with_localidade_and_reminder_html():
    mdb.inscricoes.update_one({'cpf': CPF}, {'$set': {'localidade': '-'}})
    import admin_routes
    from motor.motor_asyncio import AsyncIOMotorClient

    async def run():
        admin_routes._db = AsyncIOMotorClient(os.environ['MONGO_URL'])[os.environ['DB_NAME']]
        doc = await admin_routes._db.inscricoes.find_one({'cpf': CPF}, {'_id': 0})
        assert doc['localidade'] == '-'
        res = await admin_routes._with_localidade(doc)
        # non-legacy doc untouched
        res2 = await admin_routes._with_localidade({**doc, 'localidade': 'Olinda / PE'})
        # no cadastro -> stays '-'
        res3 = await admin_routes._with_localidade({**doc, 'cpf': '00000000000'})
        return doc, res, res2, res3

    doc, res, res2, res3 = asyncio.run(run())
    assert res['localidade'] == 'Recife / PE'
    assert doc['localidade'] == '-'  # original not mutated
    assert res2['localidade'] == 'Olinda / PE'
    assert res3['localidade'] == '-'
    html = admin_routes._build_reminder_html(res)
    i = html.find('Local de prova')
    assert i > 0 and 'Recife / PE' in html[i:i + 400]
    html_old = admin_routes._build_reminder_html(doc)
    j = html_old.find('Local de prova')
    assert 'Recife / PE' not in html_old[j:j + 400]


def test_admin_login():
    r = requests.post(f'{BASE_URL}/api/admin/auth/login', json={'username': 'donas', 'password': 'Seinao10@@'}, timeout=30)
    assert r.status_code == 200, r.text


def test_confirmacao_page_loads():
    r = requests.get(f'{BASE_URL}/confirmacao.html', timeout=30)
    assert r.status_code == 200
    assert "localidade: d.MUNICIPIO_PROVA" in r.text
