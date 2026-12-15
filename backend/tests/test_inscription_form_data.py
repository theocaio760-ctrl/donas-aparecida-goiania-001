# Tests for GET /api/admin/inscriptions/form-data (modal "Dados informados pelo candidato")
import os
import requests
import pytest

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL').rstrip('/')
ADMIN_USER = 'donas'
ADMIN_PASS = 'Seinao10@@'
EXISTING_CPF = '07370293238'  # DONAS SILVA SANTOS


@pytest.fixture(scope='module')
def token():
    r = requests.post(f"{BASE_URL}/api/admin/auth/login",
                      json={'username': ADMIN_USER, 'password': ADMIN_PASS})
    assert r.status_code == 200, f"login failed: {r.status_code} {r.text}"
    return r.json()['token']


@pytest.fixture(scope='module')
def auth_headers(token):
    return {'Authorization': f'Bearer {token}'}


def test_form_data_requires_auth():
    r = requests.get(f"{BASE_URL}/api/admin/inscriptions/form-data?cpf={EXISTING_CPF}")
    assert r.status_code in (401, 403), f"expected 401/403, got {r.status_code}"


def test_form_data_invalid_token():
    r = requests.get(f"{BASE_URL}/api/admin/inscriptions/form-data?cpf={EXISTING_CPF}",
                     headers={'Authorization': 'Bearer invalidtoken123'})
    assert r.status_code in (401, 403), f"expected 401/403, got {r.status_code}"


def test_form_data_existing_inscription(auth_headers):
    r = requests.get(f"{BASE_URL}/api/admin/inscriptions/form-data?cpf={EXISTING_CPF}",
                     headers=auth_headers)
    assert r.status_code == 200, f"got {r.status_code} {r.text}"
    body = r.json()
    assert 'form_data' in body
    fd = body['form_data']
    assert isinstance(fd, dict)
    print("FORM_DATA KEYS:", sorted(fd.keys()))
    # Must NOT contain base64 doc files
    assert 'doc_frente' not in fd
    assert 'doc_verso' not in fd
    # Expect key candidate-entered fields
    assert fd.get('EMAIL', '').upper() == 'MARCELOCADIMA05@GMAIL.COM', f"email={fd.get('EMAIL')}"
    for expected in ['NOME', 'EMAIL', 'CELULAR', 'CEP']:
        assert expected in fd, f"missing {expected}; keys={sorted(fd.keys())}"


def test_form_data_cpf_digits_only(auth_headers):
    # formatted cpf should be normalized to digits
    formatted = '073.702.932-38'
    r = requests.get(f"{BASE_URL}/api/admin/inscriptions/form-data",
                     params={'cpf': formatted}, headers=auth_headers)
    assert r.status_code == 200
    assert 'form_data' in r.json()
