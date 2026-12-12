"""Аутентификация: регистрация, вход, выход, профиль (модуль D03).

Пароли хранятся только в виде хэшей (werkzeug, `User.set_password`).
Сессия: Flask signed cookie (SECRET_KEY); в сессии — только `user_id`.
"""
from flask import (Blueprint, g, jsonify, redirect, render_template, request,
                   session, url_for)

from backend import db
from backend.decorators import login_required
from backend.models import Role, User
from backend.utils import wants_json

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')


# --------------------------------------------------------------------------- #
#  Вспомогательные функции                                                     #
# --------------------------------------------------------------------------- #
def _payload() -> dict:
    """Универсально читает JSON-тело или form-data."""
    data = request.get_json(silent=True)
    if isinstance(data, dict):
        return data
    return request.form.to_dict()


def _validate_registration(username: str, email: str, password: str) -> dict:
    """Возвращает dict ошибок (пусто — валидно)."""
    errors = {}
    if len(username) < 3:
        errors['username'] = 'Логин должен быть не короче 3 символов'
    elif User.query.filter_by(username=username).first():
        errors['username'] = 'Такой логин уже занят'

    if '@' not in email or '.' not in email.split('@', 1)[-1]:
        errors['email'] = 'Некорректный email'
    elif User.query.filter_by(email=email).first():
        errors['email'] = 'Этот email уже используется'

    if len(password) < 6:
        errors['password'] = 'Пароль должен быть не короче 6 символов'
    return errors


# --------------------------------------------------------------------------- #
#  Регистрация                                                                 #
# --------------------------------------------------------------------------- #
@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    """GET — HTML-форма; POST — создание пользователя.

    Публичная регистрация всегда создаёт WORKER. Назначать роль ADMIN/MANAGER
    может только администратор через `/admin/users`.
    """
    if request.method == 'GET':
        if g.user:
            return redirect(url_for('index'))
        return render_template('auth/register.html')

    data = _payload()
    username = (data.get('username') or '').strip()
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''

    errors = _validate_registration(username, email, password)
    if errors:
        return jsonify({'error': 'Validation failed', 'errors': errors}), 400

    user = User(username=username, email=email, role=Role.WORKER)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()

    if wants_json():
        return jsonify({'message': 'Пользователь зарегистрирован',
                        'user': user.to_dict()}), 201
    return redirect(url_for('auth.login'))


# --------------------------------------------------------------------------- #
#  Вход / выход                                                                #
# --------------------------------------------------------------------------- #
@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """GET — HTML-форма; POST — проверка пароля и установка сессии."""
    if request.method == 'GET':
        if g.user:
            return redirect(url_for('index'))
        return render_template('auth/login.html')

    data = _payload()
    username = (data.get('username') or '').strip()
    password = data.get('password') or ''

    if not username or not password:
        return jsonify({'error': 'Поля username и password обязательны'}), 400

    user = User.query.filter_by(username=username).first()
    if not user or not user.check_password(password):
        # Не раскрываем, что именно неверно (защита от user enumeration).
        return jsonify({'error': 'Неверный логин или пароль'}), 401

    # Пересоздаём сессию — защита от session fixation.
    session.clear()
    session['user_id'] = user.id
    session.permanent = True

    next_url = request.args.get('next') or data.get('next') or '/'
    return jsonify({
        'message': 'Вы вошли в систему',
        'user': user.to_dict(),
        'redirect': next_url,
    }), 200


@auth_bp.route('/logout', methods=['GET', 'POST'])
def logout():
    """Очищает сессию. GET — удобно для кнопки в браузере."""
    session.clear()
    if wants_json():
        return jsonify({'message': 'Вы вышли из системы'}), 200
    return redirect(url_for('index'))


# --------------------------------------------------------------------------- #
#  Текущий пользователь                                                        #
# --------------------------------------------------------------------------- #
@auth_bp.route('/me', methods=['GET'])
@login_required
def me():
    """Профиль текущего пользователя. Защищён @login_required."""
    return jsonify({'user': g.user.to_dict()}), 200