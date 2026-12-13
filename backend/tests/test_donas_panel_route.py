import os
import requests
import pytest

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL').rstrip('/')


# ---------- Admin auth: new credentials ----------
def test_login_new_credentials_success():
    r = requests.post(f"{BASE_URL}/api/admin/auth/login", json={
        "username": "donas", "password": "Seinao10@@"
    })
    assert r.status_code == 200, r.text
    data = r.json()
    assert "token" in data and isinstance(data["token"], str) and len(data["token"]) > 0
    assert data["user"]["username"] == "donas"


def test_login_new_token_me():
    r = requests.post(f"{BASE_URL}/api/admin/auth/login", json={
        "username": "donas", "password": "Seinao10@@"
    })
    token = r.json()["token"]
    me = requests.get(f"{BASE_URL}/api/admin/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200, me.text
    assert me.json()["username"] == "donas"


# ---------- Old credentials must fail ----------
def test_login_old_credentials_fail():
    r = requests.post(f"{BASE_URL}/api/admin/auth/login", json={
        "username": "farpa", "password": "Ads102030"
    })
    assert r.status_code == 401, r.text


def test_login_wrong_password_fail():
    r = requests.post(f"{BASE_URL}/api/admin/auth/login", json={
        "username": "donas", "password": "wrongpass"
    })
    assert r.status_code == 401, r.text


# ---------- Static panel routes (served by frontend craco) ----------
def test_donaspainel_loads():
    r = requests.get(f"{BASE_URL}/donaspainel", allow_redirects=True)
    assert r.status_code == 200, f"{r.status_code}"
    assert "<div id=\"root\"" in r.text or "root" in r.text


def test_donaspainel_documentos_loads():
    r = requests.get(f"{BASE_URL}/donaspainel/documentos", allow_redirects=True)
    assert r.status_code == 200
    # Back link should point to new route, not old
    assert "/farpapainel" not in r.text


def test_legacy_farpapainel_redirects():
    r = requests.get(f"{BASE_URL}/farpapainel", allow_redirects=False)
    assert r.status_code == 302, r.status_code
    assert "/donaspainel" in r.headers.get("location", "")


# ---------- Public pages unaffected ----------
@pytest.mark.parametrize("path", ["/inicio.html", "/termos.html"])
def test_public_pages_ok(path):
    r = requests.get(f"{BASE_URL}{path}")
    assert r.status_code == 200, f"{path} -> {r.status_code}"
