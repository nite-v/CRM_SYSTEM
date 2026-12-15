"""API задач для Канбан-доски (модуль D05 M2 → M3).

Эндпоинты:
    GET  /api/tasks          — список задач, видимых текущему пользователю
    PUT  /api/tasks/<id>     — обновить статус задачи (drag-and-drop)

Аутентификация — JWT (D05 M3). Слой данных вынесен в `repositories/`.
"""
from flask import Blueprint, g, jsonify, request

from backend.decorators import login_required
from backend.models import TaskStatus
from backend.repositories import TaskRepository

tasks_bp = Blueprint('tasks', __name__, url_prefix='/api')


_STATUS_BY_VALUE = {s.value: s for s in TaskStatus}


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


@tasks_bp.route('/tasks/<int:task_id>', methods=['PUT', 'PATCH'])
@login_required
def update_task(task_id):
    """Обновление статуса задачи при перемещении карточки.

    Разрешено исполнителю (assigned_to), автору (created_by) или админу.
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

    task = TaskRepository.update_status(task, status)
    return jsonify({'message': 'Статус обновлён', 'task': task.to_dict()}), 200
