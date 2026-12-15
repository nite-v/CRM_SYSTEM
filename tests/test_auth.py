"""Тесты JWT-аутентификации, защиты маршрутов и RBAC (модуль D05 M3)."""
import pytest


# --------------------------------------------------------------------------- #
#  Вход / выдача токена                                                        #
# --------------------------------------------------------------------------- #
def test_login_returns_jwt_token(client):
    """Успешный вход: сервер выдаёт access/refresh JWT и ставит httpOnly-cookie."""
    resp = client.post('/auth/login',
                       json={'username': 'admin', 'password': 'admin123'})
    assert resp.status_code == 200
    body = resp.get_json()
    assert body['user']['username'] == 'admin'
    assert body['user']['role'] == 'admin'
    assert body['access_token']
    assert body['refresh_token']
    assert body['token_type'] == 'Bearer'
    # access-cookie ставится для навигации по серверным страницам.
    set_cookie = resp.headers.get('Set-Cookie', '')
    assert 'access_token=' in set_cookie
    assert 'HttpOnly' in set_cookie
    # Сессионной cookie больше нет — сессии упразднены (D05 M3).
    assert 'session=' not in set_cookie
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


# --------------------------------------------------------------------------- #
#  Защита маршрутов токеном                                                    #
# --------------------------------------------------------------------------- #
def test_protected_route_without_token_returns_401(client):
    """Запрос без токена → 401 (требуется Authorization: Bearer)."""
    resp = client.get('/auth/me')
    assert resp.status_code == 401
    assert resp.get_json()['code'] == 'unauthorized'


def test_protected_route_with_bearer_header(client):
    """Запрос с валидным Bearer-токеном → 200."""
    from tests.conftest import login, auth_header
    token = login(client, 'worker', 'worker123').get_json()['access_token']
    resp = client.get('/auth/me', headers=auth_header(token))
    assert resp.status_code == 200
    assert resp.get_json()['user']['username'] == 'worker'


def test_protected_route_with_invalid_token_returns_401(client):
    resp = client.get('/auth/me', headers={'Authorization': 'Bearer not.a.jwt'})
    assert resp.status_code == 401


def test_protected_route_with_wrong_token_type_returns_401(client):
    """Refresh-токен не годится как access — защита по полю type."""
    from tests.conftest import login, auth_header
    refresh = login(client, 'worker', 'worker123').get_json()['refresh_token']
    resp = client.get('/auth/me', headers=auth_header(refresh))
    assert resp.status_code == 401


def test_logout_clears_cookies(client):
    from tests.conftest import login
    login(client, 'worker', 'worker123')
    assert client.get('/auth/me').status_code == 200
    client.post('/auth/logout')
    assert client.get('/auth/me').status_code == 401


# --------------------------------------------------------------------------- #
#  Обновление токена                                                           #
# --------------------------------------------------------------------------- #
def test_refresh_issues_new_access_token(client):
    """POST /auth/refresh по refresh-cookie выдаёт новый рабочий access-токен."""
    from tests.conftest import login, auth_header
    login(client, 'worker', 'worker123')  # ставит refresh-cookie в test-client
    resp = client.post('/auth/refresh')
    assert resp.status_code == 200
    new_token = resp.get_json()['access_token']
    assert new_token
    # Новый токен работает как Bearer.
    assert client.get('/auth/me', headers=auth_header(new_token)).status_code == 200


def test_refresh_without_cookie_returns_401(client):
    resp = client.post('/auth/refresh')
    assert resp.status_code == 401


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


def test_admin_stats_returns_counts(client):
    """/admin/stats считает сущности через репозитории (D05 M3)."""
    from tests.conftest import login
    login(client, 'admin', 'admin123')
    resp = client.get('/admin/stats')
    assert resp.status_code == 200
    data = resp.get_json()
    # В тестовом сиде: 3 пользователя, 0 задач/проектов/комментариев.
    assert data == {'users': 3, 'projects': 0, 'tasks': 0, 'comments': 0}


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
