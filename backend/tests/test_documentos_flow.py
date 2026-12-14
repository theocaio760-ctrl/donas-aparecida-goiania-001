# Tests for the candidate ID-document upload flow (track/documents) and
# admin Documentos endpoints: listar_documentos, get_documento_arquivo, download-zip.
import os
import io
import base64
import zipfile
import pytest
import requests
from PIL import Image
from pymongo import MongoClient

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL').rstrip('/')
TEST_CPF = '52998224725'
ADMIN_USER = os.environ.get('ADMIN_USERNAME', 'donas')
ADMIN_PASS = os.environ.get('ADMIN_PASSWORD', 'Seinao10@@')

# Mongo direct access for verification + cleanup (localhost per backend/.env)
MONGO_URL = 'mongodb://localhost:27017'
DB_NAME = 'pm_ma_26'


def _make_jpeg_b64(w=1800, h=1350, quality=85):
    img = Image.new('RGB', (w, h))
    # fill with pseudo-noise to make it non-trivial size
    px = img.load()
    import random
    for y in range(0, h, 4):
        for x in range(0, w, 4):
            c = (random.randint(0, 255), random.randint(0, 255), random.randint(0, 255))
            for dy in range(4):
                for dx in range(4):
                    if x + dx < w and y + dy < h:
                        px[x + dx, y + dy] = c
    buf = io.BytesIO()
    img.save(buf, format='JPEG', quality=quality)
    return base64.b64encode(buf.getvalue()).decode()


def _make_pdf_b64():
    # minimal valid PDF
    pdf = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
           b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
           b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 100 100]>>endobj\n"
           b"xref\n0 4\n0000000000 65535 f \n"
           b"trailer<</Root 1 0 R/Size 4>>\nstartxref\n0\n%%EOF")
    return base64.b64encode(pdf).decode()


@pytest.fixture(scope='module')
def admin_token():
    r = requests.post(f"{BASE_URL}/api/admin/auth/login",
                      json={'username': ADMIN_USER, 'password': ADMIN_PASS})
    assert r.status_code == 200, f"admin login failed: {r.status_code} {r.text}"
    return r.json()['token']


@pytest.fixture(scope='module')
def mongo_db():
    client = MongoClient(MONGO_URL)
    yield client[DB_NAME]
    client.close()


@pytest.fixture(scope='module', autouse=True)
def cleanup(mongo_db):
    yield
    # Only remove the test cpf records we created. Never touch 00398092265.
    assert TEST_CPF != '00398092265'
    for coll in ['cadastros', 'inscricoes', 'registrations', 'events']:
        try:
            mongo_db[coll].delete_many({'cpf': TEST_CPF})
        except Exception:
            pass


class TestDocumentsFlow:
    def test_track_documents_images(self, mongo_db):
        frente = _make_jpeg_b64()
        verso = _make_jpeg_b64()
        # sanity: these are reasonable sizes (<2MB)
        assert len(base64.b64decode(frente)) < 2 * 1024 * 1024
        body = {'cpf': TEST_CPF, 'doc_tipo': 'RG', 'doc_frente': frente, 'doc_verso': verso}
        r = requests.post(f"{BASE_URL}/api/track/documents", json=body)
        assert r.status_code == 200, r.text
        assert r.json().get('ok') is True

        # Verify persisted in mongo
        doc = mongo_db.cadastros.find_one({'cpf': TEST_CPF})
        assert doc is not None
        fd = doc.get('form_data') or {}
        assert fd.get('doc_frente'), 'doc_frente empty'
        assert fd.get('doc_verso'), 'doc_verso empty'
        assert fd.get('doc_tipo') == 'RG'
        # valid JPEG?
        raw = base64.b64decode(fd['doc_frente'])
        assert raw[:2] == b'\xff\xd8', 'not a JPEG'

    def test_listar_documentos(self, admin_token):
        r = requests.get(f"{BASE_URL}/api/admin/documentos",
                         headers={'Authorization': f'Bearer {admin_token}'},
                         params={'q': TEST_CPF})
        assert r.status_code == 200, r.text
        data = r.json()
        items = data if isinstance(data, list) else data.get('items') or data.get('documentos') or []
        found = [i for i in items if str(i.get('cpf', '')).replace('.', '').replace('-', '') == TEST_CPF]
        assert found, f"test cpf not found in documentos list: {data}"
        it = found[0]
        assert it.get('has_frente') is True
        assert it.get('has_verso') is True

    def test_get_documento_arquivo_frente(self, admin_token):
        r = requests.get(f"{BASE_URL}/api/admin/documentos/{TEST_CPF}/frente",
                         params={'token': admin_token})
        assert r.status_code == 200, r.text
        assert r.headers.get('content-type', '').startswith('image/')
        assert r.content[:2] == b'\xff\xd8'

    def test_download_zip_images(self, admin_token):
        r = requests.post(f"{BASE_URL}/api/admin/documentos/download-zip",
                          headers={'Authorization': f'Bearer {admin_token}'},
                          json={'cpfs': [TEST_CPF]})
        assert r.status_code == 200, r.text
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        names = zf.namelist()
        assert any(n.endswith('frente.jpg') for n in names), names
        assert any(n.endswith('verso.jpg') for n in names), names


class TestPdfFront:
    def test_pdf_front(self, admin_token, mongo_db):
        pdf_data_url = 'data:application/pdf;base64,' + _make_pdf_b64()
        verso = _make_jpeg_b64()
        body = {'cpf': TEST_CPF, 'doc_tipo': 'RG', 'doc_frente': pdf_data_url, 'doc_verso': verso}
        r = requests.post(f"{BASE_URL}/api/track/documents", json=body)
        assert r.status_code == 200, r.text

        # content-type should be application/pdf
        r2 = requests.get(f"{BASE_URL}/api/admin/documentos/{TEST_CPF}/frente",
                          params={'token': admin_token})
        assert r2.status_code == 200, r2.text
        assert r2.headers.get('content-type', '').startswith('application/pdf'), r2.headers.get('content-type')

        # zip should name it frente.pdf and verso.jpg
        r3 = requests.post(f"{BASE_URL}/api/admin/documentos/download-zip",
                           headers={'Authorization': f'Bearer {admin_token}'},
                           json={'cpfs': [TEST_CPF]})
        assert r3.status_code == 200, r3.text
        names = zipfile.ZipFile(io.BytesIO(r3.content)).namelist()
        assert any(n.endswith('frente.pdf') for n in names), names
        assert any(n.endswith('verso.jpg') for n in names), names


class TestTrackValidation:
    def test_no_cpf(self):
        r = requests.post(f"{BASE_URL}/api/track/documents", json={'doc_frente': 'abc'})
        assert r.status_code == 200
        assert r.json().get('ok') is False

    def test_no_docs(self):
        # doc_tipo defaults to 'RG' server-side, so a cpf-only call still upserts
        # doc_tipo. This mirrors the original "empty documents call" behaviour.
        r = requests.post(f"{BASE_URL}/api/track/documents", json={'cpf': TEST_CPF})
        assert r.status_code == 200
        assert r.json().get('ok') is True
