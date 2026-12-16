"""Тесты API задач: создание (POST), RBAC и фоновые уведомления (D05 M4).

Покрывают: защиту маршрута токеном, RBAC (worker не создаёт задачи),
валидацию, успешное создание с уведомлением и уведомление о смене статуса.
"""
import logging

from backend import db
from backend.models import Project, User
from backend.notifications import _get_logger
from tests.conftest import auth_header, login


class _Cap(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record.getMessage())


def _seed_project(app):
    """Создаёт проект (manager) и возвращает (project_id, worker_id)."""
    with app.app_context():
        manager = User.query.filter_by(username='manager').first()
        worker = User.query.filter_by(username='worker').first()
        proj = Project(name='Site', created_by=manager.id)
        db.session.add(proj)
        db.session.commit()
        return proj.id, worker.id


def _login(client, username, password):
    return login(client, username, password).get_json()['access_token']


def test_create_task_requires_auth(client):
    r = client.post('/api/tasks', json={'title': 'X'})
    assert r.status_code == 401


def test_create_task_forbidden_for_worker(app, client):
    _seed_project(app)
    tok = _login(client, 'worker', 'worker123')
    r = client.post('/api/tasks', headers=auth_header(tok), json={
        'title': 'Новая фича', 'project_id': 1, 'assigned_to': 1})
    assert r.status_code == 403
    assert r.get_json()['code'] == 'forbidden'


def test_create_task_validation(app, client):
    tok = _login(client, 'manager', 'manager123')
    r = client.post('/api/tasks', headers=auth_header(tok), json={
        'title': 'x', 'project_id': 999, 'assigned_to': 999})
    assert r.status_code == 400
    errs = r.get_json()['errors']
    assert {'title', 'project_id', 'assigned_to'} <= set(errs)


def test_create_task_success_and_notification(app, client):
    pid, wid = _seed_project(app)
    tok = _login(client, 'manager', 'manager123')
    logger = _get_logger(app)
    cap = _Cap()
    logger.addHandler(cap)
    try:
        r = client.post('/api/tasks', headers=auth_header(tok), json={
            'title': 'Реализовать экспорт', 'priority': 'high',
            'project_id': pid, 'assigned_to': wid, 'deadline': '2026-12-20'})
    finally:
        logger.removeHandler(cap)
    assert r.status_code == 201
    body = r.get_json()
    assert body['task']['title'] == 'Реализовать экспорт'
    assert body['task']['status'] == 'todo'
    assert body['task']['priority'] == 'high'
    # TESTING: уведомление пишется синхронно — уже в логе.
    assert any('task_created' in m and 'Реализовать экспорт' in m
               for m in cap.records)


def test_update_task_status_triggers_notification(app, client):
    pid, wid = _seed_project(app)
    tok_m = _login(client, 'manager', 'manager123')
    task_id = client.post('/api/tasks', headers=auth_header(tok_m), json={
        'title': 'Багфикс', 'priority': 'medium',
        'project_id': pid, 'assigned_to': wid}).get_json()['task']['id']
    # worker двигает карточку todo → in_progress
    tok_w = _login(client, 'worker', 'worker123')
    logger = _get_logger(app)
    cap = _Cap()
    logger.addHandler(cap)
    try:
        r = client.put('/api/tasks/%d' % task_id, headers=auth_header(tok_w),
                       json={'status': 'in_progress'})
    finally:
        logger.removeHandler(cap)
    assert r.status_code == 200
    assert any('task_status_changed' in m and 'todo' in m
               and 'in_progress' in m for m in cap.records)


def test_update_task_same_status_no_notification(app, client):
    pid, wid = _seed_project(app)
    tok_m = _login(client, 'manager', 'manager123')
    task_id = client.post('/api/tasks', headers=auth_header(tok_m), json={
        'title': 'Без изменений', 'project_id': pid,
        'assigned_to': wid}).get_json()['task']['id']
    tok_w = _login(client, 'worker', 'worker123')
    logger = _get_logger(app)
    cap = _Cap()
    logger.addHandler(cap)
    try:
        client.put('/api/tasks/%d' % task_id, headers=auth_header(tok_w),
                   json={'status': 'todo'})  # тот же статус — уведомления нет
    finally:
        logger.removeHandler(cap)
    assert not any('task_status_changed' in m for m in cap.records)


# --- Справочники для формы создания задачи (D05 M4) ------------------------
def test_list_projects_requires_auth(client):
    r = client.get('/api/projects')
    assert r.status_code == 401


def test_list_projects_forbidden_for_worker(app, client):
    _seed_project(app)
    tok = _login(client, 'worker', 'worker123')
    r = client.get('/api/projects', headers=auth_header(tok))
    assert r.status_code == 403
    assert r.get_json()['code'] == 'forbidden'


def test_list_projects_manager_sees_own(app, client):
    _seed_project(app)  # проект 'Site', созданный manager
    tok = _login(client, 'manager', 'manager123')
    r = client.get('/api/projects', headers=auth_header(tok))
    assert r.status_code == 200
    body = r.get_json()
    assert body['count'] >= 1
    assert any(p['name'] == 'Site' for p in body['projects'])


def test_list_projects_admin_sees_all(app, client):
    _seed_project(app)
    tok = _login(client, 'admin', 'admin123')
    r = client.get('/api/projects', headers=auth_header(tok))
    assert r.status_code == 200
    assert any(p['name'] == 'Site' for p in r.get_json()['projects'])


def test_list_workers_requires_auth(client):
    r = client.get('/api/workers')
    assert r.status_code == 401


def test_list_workers_forbidden_for_worker(app, client):
    tok = _login(client, 'worker', 'worker123')
    r = client.get('/api/workers', headers=auth_header(tok))
    assert r.status_code == 403
    assert r.get_json()['code'] == 'forbidden'


def test_list_workers_returns_only_workers(app, client):
    tok = _login(client, 'manager', 'manager123')
    r = client.get('/api/workers', headers=auth_header(tok))
    assert r.status_code == 200
    usernames = [w['username'] for w in r.get_json()['workers']]
    assert 'worker' in usernames
    assert 'manager' not in usernames
    assert 'admin' not in usernames
