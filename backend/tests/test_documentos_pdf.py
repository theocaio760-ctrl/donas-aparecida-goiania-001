# Documentos admin page: PDF vs image documents (frente_pdf/verso_pdf flags + file endpoint content-type)
import os, io, base64, uuid
import pytest, requests
from datetime import datetime, timezone
from pymongo import MongoClient
from PIL import Image

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL').rstrip('/')
CPF = '11144477735'
PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
       b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")


def _jpeg():
    b = io.BytesIO(); Image.new('RGB', (40, 40), (200, 30, 30)).save(b, 'JPEG'); return b.getvalue()


@pytest.fixture(scope='module')
def setup():
    env = dict(l.strip().split('=', 1) for l in open('/app/backend/.env') if '=' in l)
    cli = MongoClient(env['MONGO_URL'].strip('"'))
    col = cli[env['DB_NAME'].strip('"')].cadastros
    assert col.find_one({'cpf': CPF}) is None, 'cpf already exists, refusing'
    _id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    col.insert_one({'_id': _id, 'cpf': CPF, 'nome': 'TESTE PDF', 'created_at': now, 'last_at': now,
                    'form_data': {'doc_tipo': 'RG',
                                  'doc_frente': 'data:application/pdf;base64,' + base64.b64encode(PDF).decode(),
                                  'doc_verso': base64.b64encode(_jpeg()).decode()}})
    tok = requests.post(f'{BASE_URL}/api/admin/auth/login', json={'username': 'donas', 'password': 'Seinao10@@'}).json()
    token = tok.get('token') or tok.get('access_token')
    yield token
    col.delete_one({'_id': _id})


def test_list_flags(setup):
    r = requests.get(f'{BASE_URL}/api/admin/documentos', headers={'Authorization': f'Bearer {setup}'})
    assert r.status_code == 200
    item = next(i for i in r.json()['items'] if i['cpf'] == CPF)
    assert item.get('frente_pdf') is True, f'frente_pdf missing/false: {item}'
    assert item.get('verso_pdf') is False


def test_frente_pdf(setup):
    r = requests.get(f'{BASE_URL}/api/admin/documentos/{CPF}/frente', params={'token': setup})
    assert r.status_code == 200
    assert r.headers['content-type'].startswith('application/pdf')
    assert r.content == PDF


def test_verso_jpeg(setup):
    r = requests.get(f'{BASE_URL}/api/admin/documentos/{CPF}/verso', params={'token': setup})
    assert r.status_code == 200
    assert r.headers['content-type'].startswith('image/jpeg')
    assert r.content[:3] == b'\xff\xd8\xff'


def test_zip(setup):
    import zipfile
    r = requests.post(f'{BASE_URL}/api/admin/documentos/download-zip', json={'cpfs': [CPF]},
                      headers={'Authorization': f'Bearer {setup}'})
    assert r.status_code == 200
    names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
    assert any(n.endswith('frente.pdf') for n in names) and any(n.endswith('verso.jpg') for n in names), names
