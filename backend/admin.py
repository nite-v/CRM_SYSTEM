"""Админские маршруты — только ADMIN (RBAC). Слой данных — repositories (D05 M3).

Все endpoints защищены `@admin_required`: WORKER и MANAGER получат 403.
Прямых запросов к моделям/SQLAlchemy здесь нет — только вызовы репозитория.
"""
from flask import Blueprint, g, jsonify, request

from backend.decorators import admin_required
from backend.models import Role
from backend.repositories import (CommentRepository, ProjectRepository,
                                  TaskRepository, UserRepository)

admin_bp = Blueprint('admin', __name__, url_prefix='/admin')


def _parse_role(raw: str):
    """Принимает 'admin', 'ADMIN', 'manager', 'Manager' и т.п."""
    if not raw:
        return None
    value = raw.strip().lower()
    for role in Role:
        if role.value == value or role.name.lower() == value:
            return role
    return None


@admin_bp.route('/users', methods=['GET'])
@admin_required
def list_users():
    users = UserRepository.list_all()
    return jsonify({'count': len(users),
                    'users': [u.to_dict() for u in users]}), 200


@admin_bp.route('/users', methods=['POST'])
@admin_required
def create_user():
    data = request.get_json(silent=True) or request.form.to_dict()
    username = (data.get('username') or '').strip()
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''
    role = _parse_role(data.get('role') or 'worker')

    errors = {}
    if len(username) < 3:
        errors['username'] = 'Минимум 3 символа'
    elif UserRepository.get_by_username(username):
        errors['username'] = 'Логин уже занят'
    if '@' not in email:
        errors['email'] = 'Некорректный email'
    elif UserRepository.get_by_email(email):
        errors['email'] = 'Email уже занят'
    if len(password) < 6:
        errors['password'] = 'Минимум 6 символов'
    if role is None:
        errors['role'] = "Допустимые роли: admin, manager, worker"
    if errors:
        return jsonify({'error': 'Validation failed', 'errors': errors}), 400

    user = UserRepository.create(username=username, email=email,
                                 password=password, role=role)
    return jsonify({'message': 'Пользователь создан',
                    'user': user.to_dict()}), 201


@admin_bp.route('/users/<int:user_id>', methods=['GET'])
@admin_required
def get_user(user_id):
    user = UserRepository.get_by_id(user_id)
    if user is None:
        return jsonify({'error': 'Пользователь не найден'}), 404
    return jsonify({'user': user.to_dict()}), 200


@admin_bp.route('/users/<int:user_id>/role', methods=['PATCH'])
@admin_required
def change_role(user_id):
    user = UserRepository.get_by_id(user_id)
    if user is None:
        return jsonify({'error': 'Пользователь не найден'}), 404

    data = request.get_json(silent=True) or request.form.to_dict()
    role = _parse_role(data.get('role'))
    if role is None:
        return jsonify({'error': 'Недопустимая роль',
                        'allowed': [r.value for r in Role]}), 400

    user = UserRepository.update_role(user, role)
    return jsonify({'message': 'Роль обновлена', 'user': user.to_dict()}), 200


@admin_bp.route('/users/<int:user_id>', methods=['DELETE'])
@admin_required
def delete_user(user_id):
    user = UserRepository.get_by_id(user_id)
    if user is None:
        return jsonify({'error': 'Пользователь не найден'}), 404
    if user.id == g.user.id:
        return jsonify({'error': 'Нельзя удалить собственный аккаунт'}), 400

    UserRepository.delete(user)
    return jsonify({'message': 'Пользователь удалён', 'id': user_id}), 200


@admin_bp.route('/stats', methods=['GET'])
@admin_required
def stats():
    return jsonify({
        'users': UserRepository.count(),
        'projects': ProjectRepository.count(),
        'tasks': TaskRepository.count(),
        'comments': CommentRepository.count(),
    }), 200
