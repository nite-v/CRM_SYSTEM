"""API задач для Канбан-доски (модуль D05 M2 → M4).

Эндпоинты:
    GET   /api/tasks          — список задач, видимых текущему пользователю
    POST  /api/tasks          — создать задачу (manager/admin) + фоновое уведомление
    PUT   /api/tasks/<id>     — обновить статус задачи (drag-and-drop) + уведомление

Аутентификация — JWT (D05 M3). Слой данных вынесен в `repositories/`.
Фоновые уведомления о событиях задачи — `backend.notifications` (D05 M4):
ответ клиенту возвращается мгновенно, уведомление пишется в лог в фоне.
"""
from datetime import datetime

from flask import Blueprint, current_app, g, jsonify, request

from backend.decorators import login_required, manager_required
from backend.models import TaskPriority, TaskStatus
from backend.notifications import notify
from backend.repositories import ProjectRepository, TaskRepository, UserRepository

tasks_bp = Blueprint('tasks', __name__, url_prefix='/api')


_STATUS_BY_VALUE = {s.value: s for s in TaskStatus}
_PRIO_BY_VALUE = {p.value: p for p in TaskPriority}


def _parse_status(raw):
    """Принимает 'todo' / 'in_progress' / 'done' (или enum-имя)."""
    if not raw:
        return None
    value = str(raw).strip().lower()
    if value in _STATUS_BY_VALUE:
        return _STATUS_BY_VALUE[value]
    for s in TaskStatus:
        if s.name.lower() == value:
            return s
    return None


def _parse_priority(raw):
    """Принимает 'low' / 'medium' / 'high' (или enum-имя)."""
    if not raw:
        return TaskPriority.MEDIUM
    value = str(raw).strip().lower()
    if value in _PRIO_BY_VALUE:
        return _PRIO_BY_VALUE[value]
    for p in TaskPriority:
        if p.name.lower() == value:
            return p
    return None


def _parse_deadline(raw):
    """ISO-дата ('YYYY-MM-DD' или 'YYYY-MM-DDTHH:MM'); None при пустоте."""
    if not raw:
        return None
    try:
        return datetime.fromisoformat(str(raw).strip())
    except ValueError:
        return None


@tasks_bp.route('/tasks', methods=['GET'])
@login_required
def list_tasks():
    """Задачи, видимые текущему пользователю.

    Admin видит все; Manager — созданные им; Worker — назначенные ему.
    """
    user = g.user
    if user.role.value == 'admin':
        tasks = TaskRepository.list_all()
    elif user.role.value == 'manager':
        tasks = TaskRepository.list_created_by(user.id)
    else:  # worker
        tasks = TaskRepository.list_assigned_to(user.id)
    return jsonify({'count': len(tasks),
                    'tasks': [t.to_dict() for t in tasks]}), 200


@tasks_bp.route('/tasks', methods=['POST'])
@manager_required
def create_task():
    """Создание задачи (manager/admin). Назначает исполнителю, ставит в Todo.

    После коммита планирует фоновое уведомление о создании — ответ клиенту
    возвращается мгновенно, уведомление пишется в лог в рабочем потоке (M4).
    """
    data = request.get_json(silent=True) or request.form.to_dict()
    title = (data.get('title') or '').strip()
    description = (data.get('description') or '').strip() or None
    priority = _parse_priority(data.get('priority'))
    project_id = data.get('project_id')
    assigned_to = data.get('assigned_to')
    deadline = _parse_deadline(data.get('deadline'))

    errors = {}
    if len(title) < 3:
        errors['title'] = 'Минимум 3 символа'
    if priority is None:
        errors['priority'] = 'Допустимо: low, medium, high'
    if not project_id or ProjectRepository.get_by_id(project_id) is None:
        errors['project_id'] = 'Проект не найден'
    if not assigned_to or UserRepository.get_by_id(assigned_to) is None:
        errors['assigned_to'] = 'Исполнитель не найден'
    if deadline is None and data.get('deadline'):
        errors['deadline'] = 'Формат: YYYY-MM-DD'
    if errors:
        return jsonify({'error': 'Validation failed', 'errors': errors}), 400

    task = TaskRepository.create(
        title=title, description=description,
        status=TaskStatus.TODO, priority=priority,
        project_id=project_id, assigned_to=assigned_to,
        created_by=g.user.id, deadline=deadline,
    )

    # Фоновое уведомление (не блокирует ответ). В notify строка сообщения
    # формируется из примитивов в потоке запроса — SQLAlchemy-объекты в
    # рабочем потоке не трогаются (иначе DetachedInstanceError).
    notify(current_app._get_current_object(), 'task_created',
           task_id=task.id, title=task.title, actor_name=g.user.username)

    return jsonify({'message': 'Задача создана', 'task': task.to_dict()}), 201


@tasks_bp.route('/tasks/<int:task_id>', methods=['PUT', 'PATCH'])
@login_required
def update_task(task_id):
    """Обновление статуса задачи при перемещении карточки.

    Разрешено исполнителю (assigned_to), автору (created_by) или админу.
    При смене статуса планирует фоновое уведомление (M4).
    """
    task = TaskRepository.get_by_id(task_id)
    if task is None:
        return jsonify({'error': 'Задача не найдена'}), 404

    user = g.user
    if user.role.value != 'admin' and user.id not in (task.assigned_to, task.created_by):
        return jsonify({'error': 'Forbidden', 'code': 'forbidden',
                        'message': 'Вы не можете менять статус этой задачи'}), 403

    data = request.get_json(silent=True) or request.form.to_dict()
    status = _parse_status(data.get('status'))
    if status is None:
        return jsonify({'error': 'Недопустимый статус',
                        'allowed': [s.value for s in TaskStatus]}), 400

    old_status = task.status
    task = TaskRepository.update_status(task, status)

    if old_status != status:
        notify(current_app._get_current_object(), 'task_status_changed',
               task_id=task.id, title=task.title, actor_name=user.username,
               old_status=old_status.value, new_status=status.value)

    return jsonify({'message': 'Статус обновлён', 'task': task.to_dict()}), 200


# --- Справочники для формы создания задачи (D05 M4) -------------------------
@tasks_bp.route('/projects', methods=['GET'])
@manager_required
def list_projects():
    """Проекты для формы создания задачи: manager — свои, admin — все."""
    if g.user.role.value == 'admin':
        projects = ProjectRepository.list_all()
    else:
        projects = ProjectRepository.list_created_by(g.user.id)
    return jsonify({'count': len(projects),
                    'projects': [{'id': p.id, 'name': p.name} for p in projects]}), 200


@tasks_bp.route('/workers', methods=['GET'])
@manager_required
def list_workers():
    """Список исполнителей (role=worker) для формы создания задачи."""
    workers = UserRepository.list_workers()
    return jsonify({'count': len(workers),
                    'workers': [{'id': w.id, 'username': w.username}
                                for w in workers]}), 200
