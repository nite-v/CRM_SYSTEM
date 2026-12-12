"""Общие фикстуры для тестов (модуль D03)."""
import pytest

from backend import create_app, db
from backend.models import Role, User


@pytest.fixture
def app():
    app = create_app('testing')
    with app.app_context():
        db.create_all()
        _seed_users()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def _seed_users():
    """Создаёт по одному пользователю каждой роли."""
    users = [
        ('admin',    'admin@test.local',   'admin123',   Role.ADMIN),
        ('manager',  'manager@test.local', 'manager123', Role.MANAGER),
        ('worker',   'worker@test.local',  'worker123',  Role.WORKER),
    ]
    for username, email, password, role in users:
        u = User(username=username, email=email, role=role)
        u.set_password(password)
        db.session.add(u)
    db.session.commit()


def login(client, username, password):
    """Хелпер: логин через /auth/login (ставит cookie в test-client)."""
    return client.post('/auth/login',
                       json={'username': username, 'password': password})