"""Тесты аутентификации и RBAC (модуль D03)."""
import pytest


# --------------------------------------------------------------------------- #
#  Login / logout / me                                                         #
# --------------------------------------------------------------------------- #
def test_login_success_returns_session_cookie(client):
    """Успешный вход: сервер отдаёт Set-Cookie (та самая «Crumbl Cookie»)."""
    resp = client.post('/auth/login',
                       json={'username': 'admin', 'password': 'admin123'})
    assert resp.status_code == 200
    body = resp.get_json()
    assert body['user']['username'] == 'admin'
    assert body['user']['role'] == 'admin'
    # Ключевое: сервер выставил cookie сессии.
    set_cookie = resp.headers.get('Set-Cookie', '')
    assert 'session=' in set_cookie
    assert 'HttpOnly' in set_cookie
    # Хэш пароля не утекает.
    assert 'password_hash' not in body['user']


def test_login_without_password_fails(client):
    """Попытка войти без пароля → 400."""
    resp = client.post('/auth/login', json={'username': 'admin'})
    assert resp.status_code == 400
    assert 'password' in resp.get_json()['error']


def test_login_wrong_password_fails(client):
    resp = client.post('/auth/login',
                       json={'username': 'admin', 'password': 'wrong'})
    assert resp.status_code == 401


def test_me_requires_login(client):
    """Неавторизованный доступ к /auth/me → 401."""
    resp = client.get('/auth/me')
    assert resp.status_code == 401
    assert resp.get_json()['code'] == 'unauthorized'


def test_me_returns_current_user(client):
    from tests.conftest import login
    login(client, 'worker', 'worker123')
    resp = client.get('/auth/me')
    assert resp.status_code == 200
    assert resp.get_json()['user']['username'] == 'worker'


def test_logout_clears_session(client):
    from tests.conftest import login
    login(client, 'worker', 'worker123')
    assert client.get('/auth/me').status_code == 200
    client.post('/auth/logout')
    assert client.get('/auth/me').status_code == 401


# --------------------------------------------------------------------------- #
#  Регистрация                                                                 #
# --------------------------------------------------------------------------- #
def test_register_creates_worker(client):
    resp = client.post('/auth/register', json={
        'username': 'newbie', 'email': 'newbie@test.local', 'password': 'secret123',
    })
    assert resp.status_code == 201
    assert resp.get_json()['user']['role'] == 'worker'


def test_register_validation(client):
    resp = client.post('/auth/register',
                       json={'username': 'x', 'email': 'bad', 'password': '1'})
    assert resp.status_code == 400
    errors = resp.get_json()['errors']
    assert {'username', 'email', 'password'} <= set(errors)


def test_register_duplicate_username(client):
    resp = client.post('/auth/register', json={
        'username': 'admin', 'email': 'other@test.local', 'password': 'secret123',
    })
    assert resp.status_code == 400
    assert 'username' in resp.get_json()['errors']


# --------------------------------------------------------------------------- #
#  RBAC: админские маршруты                                                    #
# --------------------------------------------------------------------------- #
def test_admin_route_requires_auth(client):
    resp = client.get('/admin/users')
    assert resp.status_code == 401


def test_admin_route_forbidden_for_worker(client):
    from tests.conftest import login
    login(client, 'worker', 'worker123')
    resp = client.get('/admin/users')
    assert resp.status_code == 403
    assert resp.get_json()['code'] == 'forbidden'
    assert resp.get_json()['your_role'] == 'worker'


def test_admin_route_forbidden_for_manager(client):
    from tests.conftest import login
    login(client, 'manager', 'manager123')
    resp = client.get('/admin/users')
    assert resp.status_code == 403


def test_admin_route_allowed_for_admin(client):
    from tests.conftest import login
    login(client, 'admin', 'admin123')
    resp = client.get('/admin/users')
    assert resp.status_code == 200
    data = resp.get_json()
    assert data['count'] == 3


def test_admin_can_promote_user(client):
    from tests.conftest import login
    login(client, 'admin', 'admin123')
    # worker_id = 3 в сиде
    resp = client.patch('/admin/users/3/role', json={'role': 'manager'})
    assert resp.status_code == 200
    assert resp.get_json()['user']['role'] == 'manager'


def test_admin_cannot_delete_self(client):
    from tests.conftest import login
    login(client, 'admin', 'admin123')
    resp = client.delete('/admin/users/1')
    assert resp.status_code == 400